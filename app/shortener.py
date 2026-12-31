"""Короткие адреса поверх Shlink.

Временные по умолчанию: 2 символа, живут сутки. Постоянные: 3 символа, а короче только через /admin.
Алфавит без похожих знаков (нет 0/o, 1/l/i): 31 знак, 961 адрес из двух символов и 29 791 из трёх.
Просроченный адрес ещё сутки лежит в Shlink мёртвым, чтобы старый получатель не попал на чужое новое.
"""
import asyncio
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from itertools import product
from urllib.parse import quote, urlsplit, urlunsplit

from . import shlink
from .config import settings
from .db import pool
from .i18n import Say
from .security import seal

ALPHABET = "23456789abcdefghjkmnpqrstuvwxyz"
COOLDOWN = timedelta(days=1)
LONG = 20  # 99 бит, подобрать нельзя
MAX_TEXT = 512 * 1024
MAX_URL = 8000
MAX_LIST = 2000
GUEST_TEXTS = 300 * 1024 * 1024  # сколько места отдаём текстам, пока гости не упрутся: диск общий, и всё это ещё попадает в копии
log = logging.getLogger("aqy")
_lock = asyncio.Lock()  # проверить и занять адрес нужно без чужих рук посередине
TTL = {
    "10m": timedelta(minutes=10), "1h": timedelta(hours=1), "1d": timedelta(days=1),
    "7d": timedelta(days=7), "30d": timedelta(days=30), "never": None,
}
# Пути самого сайта, Shlink и то, что браузеры и роботы запрашивают сами.
RESERVED = {
    "ru", "en", "kk", "kz", "cv", "qr", "me", "id", "js", "t",
    "svg", "pdf", "links", "portfolio", "tezjol", "terminal", "wish", "tools", "login", "logout", "api", "rest", "static", "health", "admin", "raw", "www", "mail", "about",
    "robots.txt", "sitemap.xml", "favicon.ico", "favicon.svg", "manifest.json", "security.txt",
}
CODE = re.compile(r"[A-Za-z0-9_-]{1,64}")
CUSTOM = re.compile(r"[a-z0-9](?:[a-z0-9_-]{0,62}[a-z0-9])?")
BARE_URL = re.compile(r"(?:[\w-]+\.)+[^\W\d_]{2,24}(?::\d{2,5})?(?:[/?#]\S*)?", re.UNICODE)


class LinkError(ValueError):
    pass


def as_url(text: str) -> str | None:
    """Если это один адрес, вернёт его готовым к редиректу, иначе None."""
    text = text.strip()
    if not text or re.search(r"\s", text) or len(text) > 8000:
        return None
    if not re.match(r"https?://", text, re.I):
        if "://" in text or not BARE_URL.fullmatch(text):
            return None
        text = "https://" + text
    try:
        u = urlsplit(text)
        host = (u.hostname or "").encode("idna").decode()
        port = u.port
    except (ValueError, UnicodeError):
        return None
    if not host or ("." not in host and host != "localhost" and ":" not in host):
        return None
    if ":" in host:
        host = f"[{host}]"
    login = u.netloc.rpartition("@")[0]
    netloc = (quote(login, safe=":%!$&'()*+,;=") + "@" if login else "") + host + (f":{port}" if port else "")
    safe = "/%:@!$&'()*+,;=~-._"
    url = urlunsplit((u.scheme.lower(), netloc, quote(u.path, safe=safe), quote(u.query, safe=safe + "?[]{}|"),
                       quote(u.fragment, safe=safe + "?[]{}|")))
    return url if len(url) <= MAX_URL else None  # кириллица после кодирования растёт вшестеро


def now() -> datetime:
    return datetime.now(timezone.utc)


def deadline(ttl: str) -> datetime | None:
    if ttl not in TTL:
        raise LinkError("Не понял срок.")
    return now() + TTL[ttl] if TTL[ttl] else None


# ---------- адреса ----------

async def _claim(code: str, target: str, end: datetime | None, owner: bool = False) -> dict:
    """Занимает конкретный адрес. Мёртвый владелец может взять сразу, гость только через сутки."""
    busy = LinkError(Say("Адрес «{code}» уже занят.", code=code))
    async with _lock:
        try:
            return await shlink.create(code, target, end)
        except shlink.Taken:
            row = await shlink.get(code)
        if row:
            if not shlink.expired(row) or (not owner and shlink.until(row) > now() - COOLDOWN):
                raise busy
            await _bury(code)
        try:
            return await shlink.create(code, target, end)
        except shlink.Taken:
            raise busy from None


async def _claim_random(length: int, target: str, end: datetime | None, owner: bool = False) -> dict:
    for _ in range(12):
        code = "".join(secrets.choice(ALPHABET) for _ in range(length))
        if code in RESERVED:
            continue
        try:
            return await shlink.create(code, target, end)
        except shlink.Taken:
            pass
    # Почти всё занято: смотрим список целиком.
    rows = {r["shortCode"]: r for r in await shlink.everything(brief=True)}
    free = [c for c in map("".join, product(ALPHABET, repeat=length)) if c not in rows and c not in RESERVED] if length < 4 else []
    limit = now() if owner else now() - COOLDOWN
    dead = sorted((r for c, r in rows.items() if len(c) == length and (u := shlink.until(r)) and u <= limit), key=shlink.until)
    if not free and not dead:
        raise LinkError(Say("Все адреса из {n} символов заняты. Удали ненужные в /admin или выбери длинный.", n=length))
    code = secrets.choice(free) if free else dead[0]["shortCode"]
    return await _claim(code, target, end, owner)


async def create(content: str, kind: str = "auto", ttl: str = "1d", address: str = "short",
                 custom: str = "", password: str = "", once: bool = False, admin: bool = False, owner: bool = False) -> dict:
    if not content.strip():
        raise LinkError("Пусто. Вставь ссылку или текст.")
    if len(content.encode()) > MAX_TEXT:
        raise LinkError("Текст больше 512 КБ, в короткую ссылку не поместится.")
    end = deadline(ttl)
    url = as_url(content)
    if kind == "url" and not url:
        raise LinkError("Это не похоже на ссылку. Подойдёт адрес, который начинается с http:// или https://.")
    if kind not in ("url", "text"):
        kind = "url" if url else "text"

    length = {"short": 3 if end is None else 2, "2": 2, "3": 3, "long": LONG}.get(address, 0)
    if address == "custom":
        custom = custom.strip().strip("/").lower()
        if not CUSTOM.fullmatch(custom):
            raise LinkError("Свой адрес: до 64 знаков, латинские буквы, цифры, дефис.")
        if custom in RESERVED:
            raise LinkError(Say("Адрес «{code}» нужен самому сайту, выбери другой.", code=custom))
        length = len(custom)
    if not length:
        raise LinkError("Не понял адрес.")
    if not admin and (length < 2 or (end is None and length < 3)):
        raise LinkError("Такой короткий постоянный адрес делается командой /admin в терминале." if end is None else "Адрес из одного символа делается командой /admin в терминале.")

    note = None
    if kind == "text" or password or once:  # этого Shlink не умеет: короткий адрес поведёт на нашу страницу
        if not owner and await _texts_size() > GUEST_TEXTS:
            raise LinkError("Место для текстов на сервере кончилось. Обычные ссылки работают.")
        note = secrets.token_urlsafe(18)
        body, salt = (url if kind == "url" else content.replace("\r\n", "\n")).encode(), None
        if password:
            body, salt = await seal(body, password)
    target = f"{settings.public_url}/t/{note}" if note else url
    if address == "custom":
        row = await _claim(custom, target, end, owner)
    else:
        try:
            row = await _claim_random(length, target, end, owner)
        except LinkError:
            if address != "short" or length != 2:
                raise
            row = await _claim_random(3, target, end, owner)  # двухсимвольные кончились, даём три
    code, about = row["shortCode"], {}
    if note:
        about = {note: {"kind": kind, "once": once, "locked": salt is not None, "head": None if salt else body[:400]}}
        try:
            async with pool.connection() as c:
                await c.execute("INSERT INTO notes (id, code, kind, body, salt, once, expires_at) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                                (note, code, kind, body, salt, once, end))
        except Exception:
            await shlink.delete(code)
            raise
    return _describe(row, about)  # второй раз не спрашиваем: ссылка уже есть, и сбой здесь показал бы ошибку зря


async def _texts_size() -> int:
    async with pool.connection() as c:
        return (await (await c.execute("SELECT coalesce(sum(length(body)), 0) AS n FROM notes")).fetchone())["n"]


def note_id(target: str) -> str | None:
    """Ведёт ли адрес на нашу же страницу с текстом."""
    path = urlsplit(target).path
    return path[3:] if target.startswith(settings.public_url + "/t/") else None


async def _notes(ids: list[str]) -> dict[str, dict]:
    async with pool.connection() as c:
        rows = await (await c.execute(
            """SELECT id, kind, once, salt IS NOT NULL AS locked, CASE WHEN salt IS NULL THEN substring(body FROM 1 FOR 400) END AS head
               FROM notes WHERE id = ANY(%s)""", (ids,))).fetchall()
    return {r["id"]: r for r in rows}


def _describe(row: dict, notes: dict[str, dict]) -> dict:
    code, end = row["shortCode"], shlink.until(row)
    note = notes.get(note_id(row["longUrl"]) or "", {})
    head = note["head"].decode("utf-8", "ignore") if note.get("head") else "" if note else row["longUrl"]
    return {
        "code": code, "url": f"{settings.public_url}/{code}", "short": f"{settings.host}/{code}",
        "kind": note.get("kind", "url"), "note": bool(note), "once": note.get("once", False), "locked": note.get("locked", False),
        "head": head, "views": row["visitsSummary"]["nonBots"],
        "left": None if end is None else max(0, int((end - now()).total_seconds())),
    }


async def find(code: str) -> dict | None:
    row = await shlink.get(code)
    if not row or shlink.expired(row):
        return None
    return _describe(row, await _notes([note_id(row["longUrl"]) or ""]))


async def listing() -> list[dict]:
    rows = await shlink.everything(limit=MAX_LIST, alive=True)
    notes = await _notes([i for r in rows if (i := note_id(r["longUrl"]))])
    return [_describe(r, notes) for r in rows]


async def edit(code: str, ttl: str | None = None, target: str | None = None) -> dict | None:
    old = await find(code)
    if not old:
        return None
    fields = {}
    if target is not None:
        url = as_url(target)
        if not url:
            raise LinkError("Это не похоже на ссылку.")
        if old["note"]:
            raise LinkError("У текста и ссылок с паролем цель не меняется. Сделай новую с тем же адресом.")
        fields["longUrl"] = url
    if ttl is not None:
        end = deadline(ttl)
        fields["validUntil"] = shlink.stamp(end)
        async with pool.connection() as c:
            await c.execute("UPDATE notes SET expires_at = %s WHERE code = %s", (end, code))
    if fields:
        await shlink.change(code, **fields)
    return await find(code)


async def remove(code: str) -> bool:
    if not await find(code):
        return False
    await _expire(code)
    return True


async def _expire(code: str) -> None:
    """Адрес умирает сразу, а освобождается через сутки. Содержимое стираем немедленно."""
    async with pool.connection() as c:
        await c.execute("DELETE FROM notes WHERE code = %s", (code,))
    await shlink.change(code, validUntil=shlink.stamp(now() - timedelta(seconds=1)))


async def _bury(code: str) -> None:
    async with pool.connection() as c:
        await c.execute("DELETE FROM notes WHERE code = %s", (code,))
    await shlink.delete(code)


# ---------- текст, пароль, одноразовые ----------

async def read_note(note: str) -> dict | None:
    async with pool.connection() as c:
        return await (await c.execute(
            "SELECT * FROM notes WHERE id = %s AND (expires_at IS NULL OR expires_at > now())", (note,))).fetchone()


async def burn(note: dict) -> bool:
    """Стирает одноразовую. False: её уже открыл кто-то другой."""
    async with pool.connection() as c:
        gone = await (await c.execute("DELETE FROM notes WHERE id = %s RETURNING id", (note["id"],))).fetchone()
    if gone:
        try:
            await _expire(note["code"])
        except Exception as e:  # текст уже стёрт, показать его обязаны. Адрес погаснет сам или его уберёт владелец
            log.warning("одноразовая %s: адрес не погашен: %r", note["code"], e)
    return gone is not None


# ---------- уборка ----------

async def purge_notes() -> None:
    async with pool.connection() as c:
        await c.execute("DELETE FROM notes WHERE expires_at <= now()")


async def purge_codes() -> None:
    old = [r["shortCode"] for r in await shlink.everything(brief=True) if (end := shlink.until(r)) and end < now() - COOLDOWN]
    for code in old:
        async with _lock:  # за это время адрес могли занять заново: смотрим ещё раз
            row = await shlink.get(code)
            if row and (end := shlink.until(row)) and end < now() - COOLDOWN:
                await _bury(code)


async def seed(links: dict[str, str]) -> None:
    """Заводит ссылки из SEED_LINKS. Каждую один раз за всю жизнь базы."""
    for code, target in links.items():
        async with pool.connection() as c:
            name = f"seed:{code}"
            if await (await c.execute("SELECT 1 FROM migrations WHERE name = %s", (name,))).fetchone():
                continue
            try:
                await _claim(code, target, None, owner=True)
            except LinkError:
                row = await shlink.get(code)
                if row and row["longUrl"] != target:
                    log.warning("SEED_LINKS: адрес «%s» уже занят, ссылка не создана. Поменяй её в /admin", code)
            await c.execute("INSERT INTO migrations (name) VALUES (%s)", (name,))
