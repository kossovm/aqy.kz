import asyncio
import hashlib
import hmac
import ipaddress
import os
import secrets
from datetime import timedelta

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException, Request, Response

from .config import settings
from .db import pool

COOKIE = "__Host-aqy" if settings.secure_cookie else "aqy"
SESSION_DAYS = 30
# scrypt берёт 32 МБ на вызов, поэтому не больше двух одновременно.
_slots = asyncio.Semaphore(2)

CSP = "; ".join([
    "default-src 'none'", "script-src 'self'", "style-src 'self'", "font-src 'self'",
    "img-src 'self' data: blob:", "connect-src 'self'", "form-action 'self'",
    "base-uri 'none'", "frame-ancestors 'none'", "manifest-src 'self'",
])
HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)


async def derive(password: str, salt: bytes) -> bytes:
    async with _slots:
        return await asyncio.to_thread(_scrypt, password, salt)


def make_hash(password: str) -> str:
    # Разделитель «:», а не «$»: docker compose подставляет переменные вместо $.
    salt = os.urandom(16)
    return f"scrypt:{salt.hex()}:{_scrypt(password, salt).hex()}"


async def check_password(password: str) -> bool:
    try:
        scheme, salt, digest = settings.password_hash.split(":")
        salt, digest = bytes.fromhex(salt), bytes.fromhex(digest)
    except ValueError:
        return False
    if scheme != "scrypt" or len(digest) != 32:
        return False
    return hmac.compare_digest(await derive(password[:1000], salt), digest)


async def seal(body: bytes, password: str) -> tuple[bytes, bytes]:
    salt, nonce = os.urandom(16), os.urandom(12)
    return nonce + AESGCM(await derive(password, salt)).encrypt(nonce, body, None), salt


async def unseal(body: bytes, salt: bytes, password: str) -> bytes | None:
    try:
        return AESGCM(await derive(password[:1000], salt)).decrypt(body[:12], body[12:], None)
    except InvalidTag:
        return None


def client_ip(request: Request) -> str:
    if settings.trust_proxy and (chain := request.headers.get("x-forwarded-for")):
        return chain.split(",")[-1].strip()
    return request.client.host if request.client else "?"


def client_key(request: Request) -> str:
    """Адрес посетителя для счётчиков. IPv6 режем до /64: иначе перебор идёт с новых адресов."""
    ip = client_ip(request)
    try:
        addr = ipaddress.ip_address(ip)
        if addr.version == 6:
            return str(ipaddress.ip_network((addr, 64), strict=False))
    except ValueError:
        pass
    return ip


def same_origin(request: Request) -> bool:
    origin = request.headers.get("origin")
    if origin:
        return origin == settings.origin
    return request.headers.get("sec-fetch-site") in ("same-origin", "none")


def _token_hash(token: str) -> bytes:
    # Хеш пароля внутри: после смены пароля все старые входы перестают действовать.
    return hmac.new(settings.password_hash.encode(), token.encode(), hashlib.sha256).digest()


async def start_session(response: Response) -> None:
    token = secrets.token_urlsafe(32)
    async with pool.connection() as c:
        await c.execute("DELETE FROM sessions WHERE expires_at < now()")
        await c.execute("INSERT INTO sessions (token_hash, expires_at) VALUES (%s, now() + %s)",
                        (_token_hash(token), timedelta(days=SESSION_DAYS)))
    response.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, path="/", httponly=True,
                        secure=settings.secure_cookie, samesite="lax")


async def end_session(request: Request, response: Response) -> None:
    if token := request.cookies.get(COOKIE):
        async with pool.connection() as c:
            await c.execute("DELETE FROM sessions WHERE token_hash = %s", (_token_hash(token),))
    response.delete_cookie(COOKIE, path="/", secure=settings.secure_cookie, httponly=True, samesite="lax")


async def is_owner(request: Request) -> bool:
    token = request.cookies.get(COOKIE)
    if not token:
        return False
    async with pool.connection() as c:
        row = await (await c.execute(
            "SELECT 1 FROM sessions WHERE token_hash = %s AND expires_at > now()", (_token_hash(token),))).fetchone()
    return row is not None


async def owner_api(request: Request) -> None:
    """Зависимость для всех закрытых API: вход плюс защита от чужих сайтов."""
    if not await is_owner(request):
        raise HTTPException(401, "Нужно войти.")
    if request.method != "GET" and not same_origin(request):
        raise HTTPException(403, "Запрос пришёл с чужого сайта.")


async def public_api(request: Request) -> None:
    """Для того, чем пользуются все: вход не нужен, но запрос должен идти с самого сайта."""
    if not same_origin(request):
        raise HTTPException(403, "Запрос пришёл с чужого сайта.")
