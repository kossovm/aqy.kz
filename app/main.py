import asyncio
import contextlib
import functools
import hashlib
import json
import logging
import re
from pathlib import Path
from urllib.parse import quote, unquote, urlencode

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import ClientDisconnect

from . import guard, i18n, ratelimit, security, seed, shlink, shortener
from .config import settings
from .content import HANDLE, LINKS, PORTFOLIO, PUBLIC, SITES, SOCIAL
from .db import migrate, pool
from .i18n import tr
from .tools import PDF_ORDER, PDF_TOOLS
from .worker_client import Download, client, forward
from . import wish as wishes

BASE = Path(__file__).parent
log = logging.getLogger("aqy")


async def janitor() -> None:
    """Раз в минуту стирает просроченный текст, раз в десять минут освобождает старые адреса."""
    seeded, minute = False, 0
    while True:
        try:
            await shortener.purge_notes()
            if not seeded:
                await shortener.seed(seed.parse(settings.seed_links))
                seeded = True
            if minute % 10 == 0:
                await shortener.purge_codes()
        except Exception as e:
            log.warning("уборка: %r", e)
        minute += 1
        await asyncio.sleep(60 if seeded else 3)


@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI):
    if not settings.password_hash:
        log.warning("ADMIN_PASSWORD_HASH пуст: войти в инструменты нельзя")
    await pool.open(wait=True, timeout=30)
    await migrate()
    task = asyncio.create_task(janitor())
    yield
    task.cancel()
    await client.aclose()
    await shlink.client.aclose()
    await guard.client.aclose()
    await pool.close()


# Тело запроса читается в память раньше любых проверок, поэтому предел стоит здесь. Для файлов он свой, ниже.
app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None, max_body_size=4 * 1024 * 1024)


class Assets(StaticFiles):
    """В адресе статики есть отпечаток содержимого, поэтому её можно кэшировать навсегда."""

    def file_response(self, *args, **kw):
        r = super().file_response(*args, **kw)
        r.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return r


class Tezjol(StaticFiles):
    """Учебный проект автора, файлы как в его репозитории, только к Bootstrap дописаны контрольные суммы. Одной странице нужен Bootstrap с CDN: политика пускает ровно два его файла."""
    BOOTSTRAP = "https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist"
    POLICY = (f"default-src 'none'; script-src 'self' {BOOTSTRAP}/js/bootstrap.bundle.min.js; style-src 'self' {BOOTSTRAP}/css/bootstrap.min.css; "
              "img-src 'self' data:; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")

    def file_response(self, *args, **kw):
        r = super().file_response(*args, **kw)
        r.headers["Content-Security-Policy"] = self.POLICY
        r.headers["Cache-Control"] = "no-cache"
        return r


def fingerprint() -> str:
    """Один отпечаток на всю статику в пути: относительные import в модулях тоже получают новую версию."""
    h = hashlib.sha256()
    for f in sorted((BASE / "static").rglob("*")):
        if f.is_file():
            h.update(f.name.encode() + f.read_bytes())
    return h.hexdigest()[:10]


VERSION = fingerprint()
app.mount(f"/static/{VERSION}", Assets(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")


@app.api_route("/tezjol", methods=["GET", "HEAD"])
async def tezjol():
    return RedirectResponse("/tezjol/", 308)  # со слешем: внутри проекта все пути относительные


app.mount("/tezjol", Tezjol(directory=BASE / "tezjol", html=True), name="tezjol")


def asset(path: str) -> str:
    return f"/static/{VERSION}/{path}"


templates.env.globals.update(asset=asset, site=settings.public_url, host=settings.host, source=settings.source_url, handle=HANDLE, social=SOCIAL)
templates.env.trim_blocks = templates.env.lstrip_blocks = True


class SecurityHeaders:
    """Простая ASGI-обёртка. app.middleware("http") здесь не годится: она прячет от обработчика обрыв связи."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def with_headers(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for k, v in security.HEADERS.items():
                    headers.setdefault(k, v)
                if not scope["path"].startswith("/static/"):
                    headers.setdefault("Cache-Control", "no-store")
            await send(message)

        await self.app(scope, receive, with_headers)


app.add_middleware(SecurityHeaders)


SITE = ("ru", "kk")  # языки самого сайта. Страницы получателя и портфолио есть ещё и на английском
HERE = {"ru", "kk", "be", "uk", "ky", "uz"}  # есть хоть один такой язык в браузере, значит русский подходит


def lang_of(request: Request, known: tuple = SITE) -> str:
    """Что выбрал человек: ?lang=, язык открытой страницы, cookie. Не выбирал, значит русский, что бы ни стояло в браузере.
    Исключение: получателю ссылки, у которого в браузере только чужие языки, страница откроется на английском."""
    for code in (request.query_params.get("lang"), request.headers.get("x-lang"), *request.cookies.get("lang", "").split("-")):
        if code in known:
            return code
    browser = {x.strip()[:2] for x in request.headers.get("accept-language", "").lower().split(",") if x.strip()[:1].isalpha()}
    return "en" if "en" in known and browser and not browser & HERE else "ru"


def page(request: Request, template: str, status: int = 200, lang: str = "", **context) -> HTMLResponse:
    lang = lang or lang_of(request)
    other = "ru" if lang == "kk" else "kk"
    words = {"lang": lang, "_": functools.partial(tr, lang), "other": other, "switch": "?" + urlencode(dict(request.query_params) | {"lang": other})}
    r = templates.TemplateResponse(request, template, words | context, status_code=status)
    if (chosen := request.query_params.get("lang")) in PUBLIC:
        # английского у самого сайта нет: рядом с ним помним язык сайта, например en-kk
        r.set_cookie("lang", chosen if chosen in SITE else f"{chosen}-{lang_of(request)}", max_age=365 * 86400, path="/", httponly=True, secure=settings.secure_cookie, samesite="lax")
    return r


def public(request: Request, template: str, status: int = 200, **context) -> HTMLResponse:
    lang = lang_of(request, (*SITE, "en"))
    r = page(request, template, status, lang=lang, t=PUBLIC[lang], **context)
    r.headers["X-Robots-Tag"] = "noindex, nofollow"
    r.headers["Referrer-Policy"] = "no-referrer"
    return r


# ---------- ошибки ----------

@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    path = request.url.path
    if path.startswith("/api/"):
        return JSONResponse({"error": tr(lang_of(request), exc.detail)}, status_code=exc.status_code)
    if exc.status_code == 429:
        return public(request, "message.html", 429, key="slow")
    if exc.status_code != 404:
        return public(request, "message.html", exc.status_code, key="broken")
    # Адрес был нашим, но умер: так и говорим. Незнакомый отправляем поискать на соседний сокращатель.
    if exc.detail == "gone" or not settings.fallback_url or path.startswith(("/static/", "/t/", "/pdf/", "/tezjol/", "/.")):
        return public(request, "message.html", 404, key="gone")
    target = settings.fallback_url + "/" + quote(path.lstrip("/"), safe="/-_.~")
    return public(request, "unknown.html", 404, target=target, label=unquote(target.split("://", 1)[1]), seconds=settings.fallback_seconds)


@app.exception_handler(shlink.Down)
async def engine_down(request: Request, exc: shlink.Down):
    log.warning("shlink: %s", exc)
    if request.url.path.startswith("/api/"):
        return JSONResponse({"error": tr(lang_of(request), "Движок ссылок сейчас не отвечает. Попробуй через минуту.")}, status_code=503)
    return public(request, "message.html", 503, key="broken")


@app.exception_handler(RequestValidationError)
async def bad_input(request: Request, _exc):
    return JSONResponse({"error": tr(lang_of(request), "Не понял запрос.")}, status_code=422)


# ---------- портфолио ----------

VERSIONS = [("kk", "Қазақша", "/portfolio/kk?lang=kk"), ("ru", "Русский", "/portfolio/ru?lang=ru"), ("en", "English", "/portfolio?lang=en")]


def portfolio(request: Request, lang: str) -> HTMLResponse:
    return page(request, "portfolio.html", lang=lang, p=PORTFOLIO[lang], links=LINKS, sites=SITES, versions=VERSIONS)


@app.api_route("/portfolio", methods=["GET", "HEAD"])
async def portfolio_en(request: Request):
    return portfolio(request, "en")


@app.api_route("/portfolio/ru", methods=["GET", "HEAD"])
async def portfolio_ru(request: Request):
    return portfolio(request, "ru")


@app.api_route("/portfolio/kk", methods=["GET", "HEAD"])
async def portfolio_kk(request: Request):
    return portfolio(request, "kk")


@app.get("/cv")
async def cv():
    return RedirectResponse("/portfolio", 307)


@app.get("/health")
async def health():
    async with pool.connection() as c:
        await c.execute("SELECT 1")
    return {"ok": True}


@app.get("/robots.txt")
async def robots():
    return PlainTextResponse(f"User-agent: *\nAllow: /$\nAllow: /?lang=kk$\nAllow: /portfolio\nAllow: /tezjol\nAllow: /static/\nDisallow: /\n\nSitemap: {settings.public_url}/sitemap.xml\n")


@app.get("/sitemap.xml")
async def sitemap():
    urls = "".join(f"<url><loc>{settings.public_url}{p}</loc></url>" for p in ("/", "/?lang=kk", "/portfolio", "/portfolio/ru", "/portfolio/kk", "/tezjol/"))
    return PlainTextResponse(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>',
                             media_type="application/xml")


@app.get("/favicon.ico")
@app.get("/favicon.svg")
async def favicon():
    return FileResponse(BASE / "static/img/favicon.svg", media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/manifest.json")
async def manifest():
    return JSONResponse({
        "name": settings.host, "short_name": settings.host, "start_url": "/", "display": "standalone",
        "background_color": "#0b0a0d", "theme_color": "#0b0a0d",
        "icons": [{"src": asset("img/icon-192.png"), "sizes": "192x192", "type": "image/png"},
                  {"src": asset("img/icon-512.png"), "sizes": "512x512", "type": "image/png"}],
    }, media_type="application/manifest+json")


# ---------- вход ----------

def safe_next(target: str) -> str:
    """Только свои страницы: иначе форму входа можно превратить в редирект на чужой сайт."""
    return target if re.fullmatch(r"/(admin|qr|svg|pdf/[a-z]+)?", target) else "/"


@app.get("/login")
async def login_page(request: Request, next: str = "/"):
    if await security.is_owner(request):
        return RedirectResponse(safe_next(next), 303)
    return page(request, "login.html", next=safe_next(next), error="")


@app.post("/login")
async def login(request: Request, password: str = Form("", max_length=1000), next: str = Form("/")):
    who = security.client_key(request)
    target = safe_next(next)
    if ratelimit.login_fails.blocked(who):
        return page(request, "login.html", 429, next=target, error="Слишком много попыток. Подожди 15 минут.")
    if not security.same_origin(request):
        return page(request, "login.html", 403, next=target, error="Форма открыта с чужого адреса. Обнови страницу.")
    # Считаем до проверки: иначе параллельные запросы успеют проскочить мимо счётчика.
    ratelimit.login_fails.hit(who)
    if not await security.check_password(password):
        return page(request, "login.html", 401, next=target, error="Пароль не подошёл.")
    ratelimit.login_fails.reset(who)
    response = RedirectResponse(target, 303)
    await security.start_session(response)
    return response


class Password(BaseModel):
    password: str = Field(max_length=1000)


@app.post("/api/login")
async def login_from_terminal(request: Request, data: Password):
    who = security.client_key(request)
    if not security.same_origin(request):
        raise HTTPException(403, "Запрос пришёл с чужого сайта.")
    if ratelimit.login_fails.blocked(who):
        raise HTTPException(429, "Слишком много попыток. Подожди 15 минут.")
    ratelimit.login_fails.hit(who)
    if not await security.check_password(data.password):
        raise HTTPException(401, "Пароль не подошёл.")
    ratelimit.login_fails.reset(who)
    response = JSONResponse({"owner": True})
    await security.start_session(response)
    return response


@app.get("/api/me")
async def me(request: Request):
    return {"owner": await security.is_owner(request)}


@app.post("/logout")
async def logout(request: Request):
    response = RedirectResponse("/", 303)
    if security.same_origin(request):
        await security.end_session(request, response)
    return response


# ---------- инструменты ----------

async def owner_page(request: Request) -> None:
    if not await security.is_owner(request):
        raise HTTPException(303, headers={"Location": f"/login?next={request.url.path}"})


@app.exception_handler(303)
async def to_login(_request: Request, exc: HTTPException):
    return RedirectResponse(exc.headers["Location"], 303)


@app.api_route("/", methods=["GET", "HEAD"])
async def home(request: Request):
    return page(request, "home.html", owner=await security.is_owner(request), tools=PDF_TOOLS, order=PDF_ORDER, wish=wishes.is_open())


@app.get("/admin", dependencies=[Depends(owner_page)])
async def admin_page(request: Request):
    return page(request, "admin.html", owner=True)


@app.get("/links")
async def links_page():
    return RedirectResponse("/admin", 307)


@app.get("/qr")
async def qr_page(request: Request):
    return page(request, "qr.html", owner=await security.is_owner(request))


@app.get("/svg")
async def svg_page(request: Request):
    return page(request, "svg.html", owner=await security.is_owner(request))


@app.get("/pdf")
async def pdf_index():
    return RedirectResponse("/", 307)


@app.get("/pdf/{name}")
async def pdf_page(request: Request, name: str):
    if name not in PDF_TOOLS:
        raise HTTPException(404)
    return page(request, "pdf.html", owner=await security.is_owner(request), tool=PDF_TOOLS[name], name=name, tools=PDF_TOOLS, order=PDF_ORDER,
                max_mb=settings.max_upload_mb, spec=json.dumps(i18n.tool(lang_of(request), PDF_TOOLS[name]) | {"name": name}, ensure_ascii=False))


class Load:
    """Сколько памяти обработчика занято. Отправка и работа держат две копии файла, отдача держит результат."""

    BUDGET = settings.work_mb * 1024 * 1024 * 9 // 10  # десятую часть рабочей папки оставляем про запас
    WORKING, PER_VISITOR = 12, 3

    def __init__(self):
        self.tickets: set[Ticket] = set()

    def enter(self, who: str, size: int) -> "Ticket":
        working = sum(t.working for t in self.tickets)
        mine = [t.size for t in self.tickets if t.who == who]
        if len(mine) >= self.PER_VISITOR or (mine and sum(mine) + size > self.BUDGET // 2):
            raise HTTPException(503, "Дождись, пока закончатся твои предыдущие файлы.")
        if working >= self.WORKING or sum(t.size for t in self.tickets) + size > self.BUDGET:
            raise HTTPException(503, "Сейчас много файлов в работе. Попробуй через минуту.")
        ticket = Ticket(self, who, size)
        self.tickets.add(ticket)
        return ticket


class Ticket:
    def __init__(self, load: Load, who: str, size: int):
        self.load, self.who, self.size, self.working = load, who, size, True

    def sending(self, size: int) -> None:
        self.size, self.working = size, False

    def close(self) -> None:
        self.load.tickets.discard(self)


load = Load()
if 2 * settings.max_upload_mb * 1024 * 1024 > Load.BUDGET:
    log.warning("MAX_UPLOAD_MB=%s не поместится в рабочую папку %s МБ: увеличь WORK_MB", settings.max_upload_mb, settings.work_mb)


@app.post("/api/files/{op}", dependencies=[Depends(security.public_api)],
          max_body_size=(settings.max_upload_mb + 10) * 1024 * 1024)
async def files(op: str, request: Request):
    who = security.client_key(request)
    if not await security.is_owner(request):
        if ratelimit.guest_files.blocked(who):
            raise HTTPException(429, "Слишком много файлов подряд. Подожди 10 минут.")
        ratelimit.guest_files.hit(who)
    limit = settings.max_upload_mb * 1024 * 1024
    ticket = load.enter(who, 2 * min(int(request.headers.get("content-length") or limit), limit))
    try:
        response = await forward(op, request, lang_of(request))
    except BaseException:
        ticket.close()
        raise
    if isinstance(response, Download):
        others = sum(t.size for t in load.tickets if t.who == who and t is not ticket)
        if others and others + response.size > load.BUDGET // 2:
            await response.answer.aclose()
            ticket.close()
            raise HTTPException(503, "Сначала скачай предыдущие результаты.")
        ticket.sending(response.size)
        response.done = ticket.close
    else:
        ticket.close()
    return response


class NewLink(BaseModel):
    content: str = Field(max_length=600_000)
    kind: str = "auto"
    ttl: str = "1d"
    address: str = "short"
    custom: str = Field("", max_length=100)
    password: str = Field("", max_length=200)
    once: bool = False
    admin: bool = False  # команда /admin: можно занимать и совсем короткие постоянные адреса


class Edit(BaseModel):
    ttl: str | None = None
    target: str | None = Field(None, max_length=9000)


@app.exception_handler(shortener.LinkError)
async def link_error(request: Request, exc: shortener.LinkError):
    return JSONResponse({"error": tr(lang_of(request), exc.args[0])}, status_code=422)


class NeedAdmin(Exception):
    """Гостю нельзя, владельцу можно."""


@app.exception_handler(NeedAdmin)
async def need_admin(request: Request, _exc: NeedAdmin):
    return JSONResponse({"error": tr(lang_of(request), guard.MESSAGE), "admin": True}, status_code=403)


@app.get("/api/links", dependencies=[Depends(security.owner_api)])
async def links():
    return await shortener.listing()


@app.post("/api/links", dependencies=[Depends(security.public_api)])
async def new_link(request: Request, data: NewLink):
    """Создавать может любой. Смотреть список, менять и удалять: только владелец."""
    owner = await security.is_owner(request)
    if not owner:
        who = security.client_key(request)
        if any(x.blocked(who) for x in (ratelimit.guest_links, ratelimit.guest_links_day, ratelimit.strikes)) or ratelimit.guest_links_all.blocked("*"):
            raise NeedAdmin
        ratelimit.guest_links.hit(who)
        ratelimit.guest_links_day.hit(who)
        ratelimit.guest_links_all.hit("*")
        if len(data.content) <= shortener.MAX_TEXT and (reason := await guard.verdict(data.content)):
            if reason == "suspicious":
                ratelimit.strikes.hit(who)
            raise NeedAdmin
    return await shortener.create(**data.model_dump(), owner=owner)


@app.patch("/api/links/{code}", dependencies=[Depends(security.owner_api)])
async def edit_link(code: str, data: Edit):
    link = await shortener.edit(code.lower(), data.ttl, data.target)
    if not link:
        raise HTTPException(404, "Этой ссылки уже нет.")
    return link


@app.delete("/api/links/{code}", dependencies=[Depends(security.owner_api)])
async def delete_link(code: str):
    if not await shortener.remove(code.lower()):
        raise HTTPException(404, "Этой ссылки уже нет.")
    return {"ok": True}


# ---------- текст, пароль, одноразовые: сюда ведёт короткий адрес из Shlink ----------

async def note_or_404(note: str) -> dict:
    row = await shortener.read_note(note)
    if not row:
        raise HTTPException(404, "gone")
    return row


async def show(request: Request, note: dict, body: bytes):
    """Показывает содержимое после пароля или кнопки «Показать»."""
    if note["once"] and not await shortener.burn(note):
        raise HTTPException(404, "gone")
    if note["kind"] == "url":
        return public(request, "leave.html", target=body.decode(), code=note["code"])
    return public(request, "text.html", text=body.decode(), code=note["code"], id=note["id"], once=note["once"], locked=note["salt"] is not None)


async def cover(request: Request, note: dict):
    if note["salt"]:
        return public(request, "ask.html", id=note["id"], locked=True, error="")
    if note["once"]:
        # Роботы мессенджеров открывают ссылку ради превью. Одноразовую сжигает только нажатие кнопки.
        return public(request, "ask.html", id=note["id"], locked=False, error="")
    return await show(request, note, note["body"])


@app.api_route("/t/{note}", methods=["GET", "HEAD"])
async def note_page(request: Request, note: str):
    return await cover(request, await note_or_404(note))


@app.post("/t/{note}")
async def reveal(request: Request, note: str, password: str = Form("", max_length=1000)):
    row = await note_or_404(note)
    if not row["salt"]:
        return await show(request, row, row["body"])
    who = security.client_key(request)
    if ratelimit.unlock_ip.blocked(who) or ratelimit.unlock_code.blocked(note):
        raise HTTPException(429)
    ratelimit.unlock_ip.hit(who)
    ratelimit.unlock_code.hit(note)
    body = await security.unseal(row["body"], row["salt"], password)
    if body is None:
        return public(request, "ask.html", 401, id=note, locked=True, error="wrong")
    ratelimit.unlock_ip.reset(who)
    ratelimit.unlock_code.undo(note)  # считаем только неверные, верный пароль возвращаем
    return await show(request, row, body)


@app.get("/t/{note}/raw")
async def raw(note: str):
    row = await note_or_404(note)
    if row["kind"] != "text" or row["salt"] or row["once"]:
        raise HTTPException(404, "gone")
    return PlainTextResponse(row["body"], headers={"X-Robots-Tag": "noindex"})


@app.api_route("/wish", methods=["GET", "HEAD"])
async def wish_page(request: Request):
    """Только под Новый год, см. wish.py. В остальное время короткая страница и 404."""
    if not wishes.is_open():
        return page(request, "wish_closed.html", 404, owner=await security.is_owner(request))
    return page(request, "wish.html", owner=await security.is_owner(request), now=wishes.ms(), closes=wishes.closes())


@app.post("/api/wish", dependencies=[Depends(security.public_api)])
async def take_wish(request: Request):
    """Только шифр. Ключа здесь нет и не было, содержимое никуда не записывается."""
    if not wishes.is_open():
        raise HTTPException(404)
    who = security.client_key(request)
    if ratelimit.wishes.blocked(who):
        raise HTTPException(429)
    ratelimit.wishes.hit(who)
    try:
        return {"id": await wishes.receive(request.stream())}
    except wishes.Refused as e:
        return Response(status_code=e.args[0])
    except (ClientDisconnect, TimeoutError):
        return Response(status_code=408)


@app.get("/api/wish/{key}")
async def wish_state(key: str):
    return {"erased": key in wishes.erased}

# ---------- переход по короткому адресу (последним: ловит всё, что не занято выше) ----------

async def lookup(request: Request, code: str, visit: bool) -> str:
    who = security.client_key(request)
    if ratelimit.misses.blocked(who):
        raise HTTPException(429)
    if shortener.CODE.fullmatch(code) and code.lower() not in shortener.RESERVED:
        if visit and (target := await shlink.visit(code, request.url.query, security.client_ip(request), request.headers)):
            return target
        row = await shlink.get(code.lower())
        if row and not shlink.expired(row):
            return row["longUrl"]
        if row:
            ratelimit.misses.hit(who)
            raise HTTPException(404, "gone")
    ratelimit.misses.hit(who)
    raise HTTPException(404, "unknown")


@app.api_route("/{code}", methods=["GET", "HEAD"])
async def follow(request: Request, code: str):
    preview = code.endswith("+") and len(code) > 1  # aqy.kz/ab+ показывает, куда ведёт ссылка
    name = code[:-1] if preview else code
    target = await lookup(request, name, visit=request.method == "GET" and not preview)
    if note := shortener.note_id(target):
        return await cover(request, await note_or_404(note))
    if preview:
        return public(request, "leave.html", target=target, code=name.lower())
    return RedirectResponse(target, 307, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"})


@app.get("/{code}/raw")
async def follow_raw(request: Request, code: str):
    note = shortener.note_id(await lookup(request, code, visit=True))
    if not note:
        raise HTTPException(404, "gone")
    return RedirectResponse(f"/t/{note}/raw", 307)
