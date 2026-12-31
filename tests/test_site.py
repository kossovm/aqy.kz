import asyncio
import html
import re
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi import HTTPException
from conftest import PASSWORD, client

from app import db, guard, i18n, main, ratelimit, security, seed, shlink, shortener
from app import wish as wishes

pytestmark = pytest.mark.usefixtures("clean")


async def make(c, content, **kw):
    r = await c.post("/api/links", json={"content": content} | kw)
    assert r.status_code == 200, r.text
    return r.json()


async def expire(code, ago=1):
    end = shortener.now() - timedelta(seconds=ago)
    await shlink.change(code, validUntil=shlink.stamp(end))
    async with db.pool.connection() as c:
        await c.execute("UPDATE notes SET expires_at = %s WHERE code = %s", (end, code))


async def refused(c, **data):
    r = await c.post("/api/links", json={"content": "https://e.com"} | data)
    assert r.status_code == 422, r.text
    return r.json()["error"]


# ---------- короткие ссылки ----------

async def test_default_is_two_symbols_for_a_day(owner, guest):
    link = await make(owner, "https://example.com/a?b=1#c")
    assert re.fullmatch(r"[2-9a-z]{2}", link["code"]) and 86000 < link["left"] <= 86400
    r = await guest.get("/" + link["code"])
    assert (r.status_code, r.headers["location"]) == (307, "https://example.com/a?b=1#c")
    assert "no-store" in r.headers["cache-control"]
    assert (await guest.get("/" + link["code"].upper())).status_code == 307
    assert (await guest.head("/" + link["code"])).status_code == 307
    assert "example.com" in (await guest.get("/" + link["code"] + "+")).text


async def test_visits_are_counted_by_shlink(owner, guest):
    link = await make(owner, "https://example.com")
    for _ in range(3):
        await guest.get("/" + link["code"], headers={"User-Agent": "Mozilla/5.0 (iPhone)"})
    await guest.head("/" + link["code"])
    for _ in range(30):  # Shlink засчитывает переходы в фоне
        if (await owner.get("/api/links")).json()[0]["views"] == 3:
            return
        await asyncio.sleep(0.1)
    raise AssertionError("переходы не посчитаны")


async def test_forever_is_three_symbols(owner, guest):
    link = await make(owner, "https://example.com", ttl="never")
    assert len(link["code"]) == 3 and link["left"] is None
    assert len((await make(owner, "https://example.com", ttl="never", address="long"))["code"]) == 20


async def test_shorter_forever_only_from_admin(owner, guest):
    assert "/admin" in await refused(owner, ttl="never", address="2")
    assert "/admin" in await refused(owner, ttl="never", address="custom", custom="ab")
    assert "/admin" in await refused(owner, address="custom", custom="z")
    assert len((await make(owner, "https://e.com", ttl="never", address="2", admin=True))["code"]) == 2
    for code in ("ab", "z", "my-very-long-address-for-the-physics-club-2026"):
        assert (await make(owner, "https://e.com", ttl="never", address="custom", custom=code, admin=True))["code"] == code
        assert (await guest.get("/" + code)).status_code == 307


@pytest.mark.parametrize("given,expected", [
    ("example.com/x", "https://example.com/x"), ("HTTP://Example.com", "http://example.com"),
    ("https://президент.рф/путь?q=ы", "https://xn--d1abbgf6aiiy.xn--p1ai/%D0%BF%D1%83%D1%82%D1%8C?q=%D1%8B"),
    ("https://e.com/%D0%B0%20b", "https://e.com/%D0%B0%20b"), ("https://e.com/a\r\nSet-Cookie: x=1", None),
    ("javascript:alert(1)", None), ("data:text/html,x", None), ("просто текст", None), ("слово", None), ("https://", None), ("ftp://e.com/x", None), ("https://e.com/" + "ы" * 2000, None),
])
def test_url_detection(given, expected):
    assert shortener.as_url(given) == expected


async def test_url_kind_rejects_text(owner):
    assert "не похоже" in await refused(owner, content="javascript:alert(1)", kind="url")


async def test_custom_address(owner, guest):
    assert (await make(owner, "https://e.com", address="custom", custom=" /Slides/ "))["code"] == "slides"
    assert (await guest.get("/SLIDES")).status_code == 307
    for bad in ("slides", "qr", "admin", "два", "a/b", "-a", "x" * 65, ""):
        await refused(owner, address="custom", custom=bad, admin=True)


async def test_edit_target_and_term(owner, guest):
    link = await make(owner, "https://e.com/old")
    url = "/api/links/" + link["code"]
    changed = (await owner.patch(url, json={"target": "e.com/new"})).json()
    assert changed["head"] == "https://e.com/new" and changed["left"] > 0
    assert (await guest.get("/" + link["code"])).headers["location"] == "https://e.com/new"
    assert (await owner.patch(url, json={"ttl": "never"})).json()["left"] is None
    assert (await owner.patch(url, json={"target": "просто слова"})).status_code == 422
    assert (await owner.patch("/api/links/zzz", json={"ttl": "1d"})).status_code == 404


async def test_code_is_reused_only_after_a_day(owner, monkeypatch):
    monkeypatch.setattr(shortener, "ALPHABET", "ab")
    codes = [(await make(owner, "https://e.com"))["code"] for _ in range(4)]
    assert sorted(codes) == ["aa", "ab", "ba", "bb"]
    assert "заняты" in await refused(owner, address="2")
    assert len((await make(owner, "https://e.com"))["code"]) == 3  # двухсимвольные кончились: по умолчанию дают три
    assert (await owner.delete("/api/links/ab")).status_code == 200
    await expire("ba", ago=2 * 86400)
    await shortener.purge_codes()
    assert (await make(owner, "https://e.com"))["code"] == "ba"  # сутки прошли, свободен
    assert (await make(owner, "https://e.com"))["code"] == "ab"  # свободных нет: берём умерший раньше всех


async def test_owner_can_take_dead_address_at_once(owner):
    await make(owner, "https://e.com", address="custom", custom="club")
    await owner.delete("/api/links/club")
    assert (await owner.get("/api/links")).json() == []
    assert (await make(owner, "https://e.com/2", address="custom", custom="club"))["head"] == "https://e.com/2"


def test_seed_links_are_parsed():
    assert seed.parse("m=https://a.kz/?x=1 meet=b.kz qr=https://c.kz ПЛОХО=1 z=javascript:1") == {"m": "https://a.kz/?x=1", "meet": "https://b.kz"}


async def test_seeded_once(owner, guest):
    links = seed.parse("m=https://meet.example/room meet=https://meet.example/room")
    async with db.pool.connection() as c:
        await c.execute("DELETE FROM migrations WHERE name LIKE 'seed:%'")
    await shortener.seed(links)
    for code in ("m", "meet", "MEET"):
        assert (await guest.get("/" + code)).headers["location"] == "https://meet.example/room"
    assert (await guest.get("/m?authuser=1")).headers["location"] == "https://meet.example/room?authuser=1"
    await owner.delete("/api/links/m")
    await shortener.seed(links)
    assert (await guest.get("/m")).status_code == 404  # удалённая не воскресает


# ---------- незнакомые адреса ----------

@pytest.mark.parametrize("path,target", [
    ("/Fizika", "https://b2a.kz/Fizika"), ("/a/b", "https://b2a.kz/a/b"), ("/слово", "https://b2a.kz/%D1%81%D0%BB%D0%BE%D0%B2%D0%BE"),
    ("/x%22%3E%3Cb%3E", "https://b2a.kz/x%22%3E%3Cb%3E"), ("//evil.kz", "https://b2a.kz/evil.kz"),
])
async def test_unknown_goes_to_b2a(guest, path, target):
    r = await guest.get(path if path.startswith("//") is False else "https://aqy.kz//evil.kz")
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text))
    assert r.status_code == 404 and f'content="1; url={target}"' in r.text
    for words in ("Кажется, ничего не нашлось...", "Попробуем найти у Аскар агая?", "Возвращайтесь в aqy.kz и делайте ссылки вместе с Максимом!"):
        assert words in text


async def test_dead_and_service_paths_stay_home(owner, guest):
    link = await make(owner, "https://e.com")
    await expire(link["code"])
    for path in ("/" + link["code"], "/t/unknown", "/static/x.js", "/.env"):
        r = await guest.get(path)
        assert r.status_code == 404 and "b2a.kz" not in r.text, path


async def test_engine_failure_is_not_an_unknown_link(guest, monkeypatch):
    monkeypatch.setattr(shlink.client, "_base_url", httpx.URL("http://127.0.0.1:9"))
    r = await guest.get("/abc")
    assert r.status_code == 503 and "b2a.kz" not in r.text


async def test_strange_headers_do_not_break_links(owner, guest):
    link = await make(owner, "https://e.com")
    r = await guest.get("/" + link["code"], headers=[(b"user-agent", "Браузер".encode()), (b"referer", "https://сайт.kz/".encode())])
    assert r.status_code == 307


def test_every_route_is_reserved():
    first = {r.path.split("/")[1] for r in main.app.routes if len(r.path) > 1} - {"{code}"}
    assert first <= shortener.RESERVED, first - shortener.RESERVED


# ---------- текст ----------

def note_url(page):
    return re.search(r"/t/[\w-]+", page.text)[0]


async def test_text_is_shown_exactly_and_escaped(owner, guest):
    text = "\n  отступ\n<script>alert(1)</script>\t&amp; 'ы' \n\n"
    link = await make(owner, text)
    page = await guest.get("/" + link["code"], headers={"Accept-Language": "ru"})
    assert page.status_code == 200
    assert "<script>alert(1)" not in page.text and "&lt;script&gt;alert(1)" in page.text and "Скопировать текст" in page.text
    assert "noindex" in page.headers["x-robots-tag"]
    raw = await guest.get(f"/{link['code']}/raw", follow_redirects=True)
    assert raw.text == text and raw.headers["content-type"].startswith("text/plain")


async def test_password_encrypts_and_limits_guessing(owner, guest):
    link = await make(owner, "очень личное", password="ключ")
    async with db.pool.connection() as c:
        body = (await (await c.execute("SELECT body FROM notes")).fetchone())["body"]
    assert "очень".encode() not in body and "личное" not in (await owner.get("/api/links")).text
    page = await guest.get("/" + link["code"])
    url = note_url(page)
    assert "очень личное" not in page.text and (await guest.get(url + "/raw")).status_code == 404
    assert "очень личное" in (await guest.post(url, data={"password": "ключ"})).text
    for _ in range(45):  # верный пароль попыткой не считается: ссылку могли дать целому классу
        assert (await guest.post(url, data={"password": "ключ"})).status_code == 200
    for _ in range(8):
        assert (await guest.post(url, data={"password": "мимо"})).status_code == 401
    assert (await guest.post(url, data={"password": "ключ"})).status_code == 429


async def test_once_survives_bots_but_not_second_reader(owner, guest):
    code = "/" + (await make(owner, "шифр от сейфа", once=True))["code"]
    for _ in range(3):
        r = await guest.get(code)
        assert r.status_code == 200 and "шифр от сейфа" not in r.text
    url = note_url(r)
    assert "шифр от сейфа" in (await guest.post(url)).text
    for again in (await guest.post(url), await guest.get(code)):
        assert again.status_code == 404 and "b2a.kz" not in again.text
    assert (await owner.get("/api/links")).json() == []


async def test_once_is_shown_even_if_engine_fails(owner, guest, monkeypatch):
    code = "/" + (await make(owner, "не потеряйся", once=True))["code"]
    url = note_url(await guest.get(code))
    base = shlink.client.base_url
    shlink.client.base_url = "http://127.0.0.1:9"
    try:
        assert "не потеряйся" in (await guest.post(url)).text
        assert (await guest.post(url)).status_code == 404
    finally:
        shlink.client.base_url = base


async def test_lost_answer_does_not_leave_address_busy(owner, monkeypatch):
    real = shlink._api

    async def flaky(method, path, **kw):
        answer = await real(method, path, **kw)
        if method == "POST":
            raise shlink.Down("ответ потерялся")
        return answer
    monkeypatch.setattr(shlink, "_api", flaky)
    assert (await make(owner, "текст", address="custom", custom="club"))["code"] == "club"


async def test_wrong_password_does_not_burn_once(owner, guest):
    code = "/" + (await make(owner, "https://e.com/x", once=True, password="ключ"))["code"]
    url = note_url(await guest.get(code))
    await guest.post(url, data={"password": "мимо"})
    assert "https://e.com/x" in (await guest.post(url, data={"password": "ключ"})).text


async def test_expired_text_is_erased(owner, guest):
    link = await make(owner, "секрет")
    await expire(link["code"])
    assert "секрет" not in (await guest.get("/" + link["code"])).text
    await shortener.purge_notes()
    async with db.pool.connection() as c:
        assert (await (await c.execute("SELECT count(*) n FROM notes")).fetchone())["n"] == 0


async def test_scanning_is_blocked_per_visitor(owner):
    link = await make(owner, "https://e.com")
    async with client(**{"X-Forwarded-For": "203.0.113.7"}) as robot, client(**{"X-Forwarded-For": "203.0.113.8"}) as human:
        for i in range(60):
            assert (await robot.get(f"/no-{i}")).status_code == 404
        assert (await robot.get("/" + link["code"])).status_code == 429
        assert (await human.get("/" + link["code"])).status_code == 307


# ---------- вход ----------

@pytest.mark.parametrize("path", ["/admin"])
async def test_managing_needs_login(guest, path):
    r = await guest.get(path)
    assert (r.status_code, r.headers["location"]) == (303, "/login?next=" + path)


async def test_everyone_creates_only_owner_manages(guest, owner):
    link = await make(guest, "https://e.com/guest")
    assert len(link["code"]) == 2
    assert (await make(guest, "https://e.com", ttl="never", address="custom", custom="z", admin=True))["code"] == "z"
    url = "/api/links/" + link["code"]
    assert (await guest.get("/api/links")).status_code == 401
    assert (await guest.patch(url, json={"target": "https://evil.kz"})).status_code == 401
    assert (await guest.delete(url)).status_code == 401
    assert len((await owner.get("/api/links")).json()) == 2
    for c in (guest, owner):
        assert (await c.post("/api/links", json={"content": "x"}, headers={"Origin": "https://evil.kz"})).status_code == 403
        assert (await c.post("/api/files/merge", headers={"Origin": "https://evil.kz"})).status_code == 403
    assert (await guest.post("/api/files/merge")).status_code == 400


async def test_guest_picks_address_on_the_main_page(guest):
    """Без /admin и без пароля: три символа, длинный или свой."""
    for ttl in ("1d", "never"):
        assert len((await make(guest, "https://e.com", ttl=ttl, address="3"))["code"]) == 3
        assert len((await make(guest, "https://e.com", ttl=ttl, address="long"))["code"]) == 20
        code = "club-" + ttl
        assert (await make(guest, "https://e.com/club", ttl=ttl, address="custom", custom=code))["code"] == code
        assert (await guest.get("/" + code)).headers["location"] == "https://e.com/club"
    assert "уже занят" in await refused(guest, address="custom", custom="club-1d")
    assert "/admin" in await refused(guest, ttl="never", address="custom", custom="ab")
    page = (await guest.get("/")).text
    kinds = re.search(r'<select id="address-kind">(.*?)</select>', page, re.S)[1]
    assert re.findall(r'value="(\w+)"', kinds) == ["short", "3", "long", "custom"]


async def test_guest_cannot_take_busy_address(guest, owner):
    await make(owner, "https://e.com/mine", ttl="never", address="custom", custom="meet")
    r = await guest.post("/api/links", json={"content": "https://evil.kz", "ttl": "never", "address": "custom", "custom": "meet", "admin": True})
    assert r.status_code == 422 and (await guest.get("/meet")).headers["location"] == "https://e.com/mine"


async def test_guest_waits_a_day_for_dead_address(guest, owner):
    await make(owner, "https://e.com", address="custom", custom="club")
    await owner.delete("/api/links/club")
    take = {"content": "https://evil.kz", "address": "custom", "custom": "club"}
    assert (await guest.post("/api/links", json=take)).status_code == 422
    assert (await guest.post("/api/links", json=take | {"owner": True})).status_code == 422  # поле не из формы
    await expire("club", ago=2 * 86400)
    assert (await guest.post("/api/links", json=take)).status_code == 200


async def test_guest_random_code_respects_cooldown(guest, owner, monkeypatch):
    monkeypatch.setattr(shortener, "ALPHABET", "ab")
    for _ in range(4):
        await make(owner, "https://e.com")
    await owner.delete("/api/links/ab")
    assert len((await make(guest, "https://e.com"))["code"]) == 3  # «ab» умер только что
    assert (await make(owner, "https://e.com"))["code"] == "ab"


async def test_guest_texts_have_a_budget(guest, owner, monkeypatch):
    monkeypatch.setattr(shortener, "GUEST_TEXTS", 10)
    await make(guest, "первый текст")
    assert "Место для текстов" in (await guest.post("/api/links", json={"content": "второй"})).json()["error"]
    await make(guest, "https://e.com")
    await make(owner, "текст владельца")


@pytest.mark.parametrize("path,kind,start", [
    ("/api/links", "application/json", b'{"content":"'), ("/api/login", "application/json", b'{"password":"'),
    ("/login", "application/x-www-form-urlencoded", b"password="), ("/t/x", "application/x-www-form-urlencoded", b"password="),
])
async def test_huge_body_is_not_read_into_memory(guest, path, kind, start):
    read = 0

    async def big():
        nonlocal read
        yield start
        for _ in range(60):
            read += 1
            yield b"x" * 1024 * 1024
    r = await guest.post(path, content=big(), headers={"Content-Type": kind})
    assert r.status_code in (400, 413) and read <= 5


def test_file_load_is_shared_fairly():
    load, mb = main.Load(), 1024 * 1024
    mine = [load.enter("a", mb) for _ in range(3)]
    with pytest.raises(HTTPException):
        load.enter("a", mb)
    big = [load.enter(x, 120 * mb) for x in "bcd"]
    with pytest.raises(HTTPException):
        load.enter("e", 120 * mb)
    with pytest.raises(HTTPException):  # один человек не займёт больше половины
        main.Load.enter(half := main.Load(), "x", 150 * mb), half.enter("x", 100 * mb)
    big[0].sending(5 * mb)  # отработал, отдаёт маленький результат
    load.enter("e", 100 * mb).close()
    for t in mine + big:
        t.close()
        t.close()
    assert not load.tickets


SHORT = ["https://bit.ly/x", "https://BIT.ly./x", "https://bit。ly/x", "https://aqy.kz:443/m", "tinyurl.com/abc", "http://www.clck.ru/1", "https://goo.gl/abc", "https://me.short.gy/x", "https://t.co/x",
         "https://aqy.kz/m", "https://www.aqy.kz/meet", "смотри bit.ly/x тут", "текст (https://cutt.ly/abc)."]
BAD = [r"https://bit.ly\x", "https://www.bit%2ely/x", "http://0x7f.1/", "http://127.1/", "http://8.8.8.8/login", "http://127.0.0.1:3000/", "заходи http://8.8.8.8/login", "https://kaspi.kz@evil.xyz/", "https://kaspi-podarok.xyz/", "https://xn--kspi-43d.kz/", "https://e.com/setup.exe",
       "https://e.com:4444/x", "https://egov.kz.evil.top/", "бери тут: https://e.com/a.apk"]
FINE = ["https://halyk-arna.kz/", "запусти http://localhost:3000 и http://192.168.0.1/admin", "https://youtu.be/abc", "https://t.me/kossovm", "https://maps.app.goo.gl/abc", "https://forms.gle/x", "https://b2a.kz/dispres", "https://aqy.kz/portfolio",
        "https://kaspi.kz/shop", "https://my.egov.kz/x", "https://президент.рф/", "https://satbayev.university/a.pdf", "https://e.com:8443/x", "https://nis.edu.kz",
        "отчёт.docx и setup.bat, почта a@bit.ly.example, версия 2.5", "просто текст\nв две строки", "a" * 100_000, "a." * 60_000, "x-" * 60_000]


@pytest.mark.parametrize("content", SHORT)
async def test_other_shorteners_need_admin(content):
    assert await guard.verdict(content) == "shortener"


@pytest.mark.parametrize("content", BAD)
async def test_suspicious_links_need_admin(content):
    assert await guard.verdict(content) == "suspicious"


@pytest.mark.parametrize("content", FINE)
async def test_normal_links_pass(content):
    started = time.monotonic()
    assert await guard.verdict(content) is None
    assert time.monotonic() - started < 1


async def test_known_malware_domain_needs_admin(monkeypatch):
    answers = {"bad.example": "0.0.0.0", "good.example": "192.0.2.1"}

    def dns(request):
        return httpx.Response(200, json={"Answer": [{"data": answers[request.url.params["name"]]}]})
    monkeypatch.setattr(guard, "client", httpx.AsyncClient(transport=httpx.MockTransport(dns)))
    object.__setattr__(guard.settings, "domain_check_url", "https://dns.test/q")
    try:
        assert await guard.verdict("https://bad.example/x") == "suspicious"
        assert await guard.verdict("https://good.example/x") is None
        answers.clear()  # проверяющий сломался: не мешаем людям
        monkeypatch.setattr(guard, "client", httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(500, text="x"))))
        assert await guard.verdict("https://bad.example/x") is None
    finally:
        object.__setattr__(guard.settings, "domain_check_url", "")


async def test_guard_stops_guest_but_not_owner(guest, owner):
    r = await guest.post("/api/links", json={"content": "https://bit.ly/x"})
    assert r.status_code == 403 and r.json()["error"] == "Сорри, а тут нужен пароль админа"
    assert (await guest.post("/api/links", json={"content": "https://bit.ly/x", "once": True, "password": "1"})).status_code == 403
    assert (await make(owner, "https://bit.ly/x"))["head"] == "https://bit.ly/x"
    for _ in range(5):
        assert (await guest.post("/api/links", json={"content": "http://203.0.113.5/"})).status_code == 403
    assert (await guest.post("/api/links", json={"content": "https://e.com"})).status_code == 403  # пять подозрительных: час паузы
    await make(owner, "http://203.0.113.5/")


async def test_guest_link_limit(guest, owner):
    for _ in range(30):
        ratelimit.guest_links.hit("127.0.0.1")
    r = await guest.post("/api/links", json={"content": "x"})
    assert r.status_code == 403 and r.json() == {"error": "Сорри, а тут нужен пароль админа", "admin": True}
    await make(owner, "https://e.com")


async def test_login_limits_and_redirect(guest):
    assert (await guest.post("/login", data={"password": PASSWORD, "next": "//evil.kz"})).headers["location"] == "/"
    assert (await guest.post("/login", data={"password": PASSWORD, "next": "/pdf/word"})).headers["location"] == "/pdf/word"
    for _ in range(6):
        assert (await guest.post("/login", data={"password": "мимо"})).status_code == 401
    assert (await guest.post("/login", data={"password": PASSWORD})).status_code == 429


async def test_login_from_terminal(guest):
    assert (await guest.get("/api/me")).json() == {"owner": False}
    assert (await guest.post("/api/login", json={"password": PASSWORD}, headers={"Origin": "https://evil.kz"})).status_code == 403
    assert (await guest.post("/api/login", json={"password": "мимо"})).status_code == 401
    assert (await guest.post("/api/login", json={"password": PASSWORD})).json() == {"owner": True}
    assert (await guest.get("/api/me")).json() == {"owner": True}
    assert len((await make(guest, "https://e.com", ttl="never"))["code"]) == 3


async def test_logout_kills_session(owner):
    cookie = owner.cookies.get("__Host-aqy")
    r = await owner.post("/logout")
    assert r.status_code == 303
    async with client() as thief:
        thief.cookies.set("__Host-aqy", cookie, domain="aqy.kz")
        assert (await thief.get("/api/links")).status_code == 401


async def test_new_password_ends_old_sessions(owner):
    assert (await owner.get("/api/me")).json() == {"owner": True}
    old = security.settings.password_hash
    object.__setattr__(security.settings, "password_hash", security.make_hash("другой длинный пароль"))
    try:
        assert (await owner.get("/api/me")).json() == {"owner": False}
    finally:
        object.__setattr__(security.settings, "password_hash", old)


# ---------- языки ----------

SITE_PAGES = ["/", "/login", "/qr", "/svg", *(f"/pdf/{x}" for x in main.PDF_TOOLS)]


@pytest.mark.parametrize("path", SITE_PAGES)
async def test_page_is_fully_kazakh(guest, path):
    page = (await guest.get(path + "?lang=kk")).text
    assert '<html lang="kk">' in page and 'hreflang="ru">Русский</a>' in page
    left = [ru for ru, kk in i18n.KK.items() if kk != ru and "{" not in ru and re.search(rf"(?<!\w){re.escape(html.escape(ru))}(?!\w)", page)]
    assert not left


async def test_language_is_chosen_once(guest):
    assert '<html lang="ru">' in (await guest.get("/")).text
    r = await guest.get("/pdf/word?lang=kk")
    assert "PDF-тен Word-қа" in r.text and 'href="?lang=ru"' in r.text
    assert "lang=kk" in r.headers["set-cookie"] and "HttpOnly" in r.headers["set-cookie"]
    assert "Қысқарту" in (await guest.get("/")).text
    assert "Мұнда ештеңе жоқ" in (await guest.get("/t/unknown", headers={"Accept-Language": "en"})).text
    assert "Сократить" in (await guest.get("/?lang=ru")).text
    assert "Сократить" in (await guest.get("/")).text
    assert "set-cookie" not in (await guest.get("/?lang=xx%0d%0a")).headers
    await guest.get("/?lang=kk")
    assert "lang=en-kk;" in (await guest.get("/portfolio?lang=en")).headers["set-cookie"]
    assert "Қысқарту" in (await guest.get("/")).text and "Nothing here" in (await guest.get("/t/unknown")).text  # английский помнят только страницы получателя


@pytest.mark.parametrize("accept,receiver", [
    ("", "ru"), ("*", "ru"), (",;q=,", "ru"), ("ru-RU,ru;q=0.9,kk;q=0.8", "ru"), ("kk-KZ,kk;q=0.9", "ru"), ("en-US,kk;q=0.5", "ru"), ("en-US,en;q=0.9", "en"), ("de", "en")])
async def test_russian_until_another_language_is_chosen(guest, accept, receiver):
    """Сайт открывается на русском при любом браузере. Английский сам появится только у получателя ссылки, который русского не знает."""
    browser = {"Accept-Language": accept}
    assert '<html lang="ru">' in (await guest.get("/", headers=browser)).text
    assert f'<html lang="{receiver}">' in (await guest.get("/t/unknown", headers=browser)).text


async def test_errors_speak_the_language_of_the_page(guest, owner):
    kk = {"X-Lang": "kk"}
    await make(owner, "https://e.com", address="custom", custom="club")
    async def error(**data):
        return (await guest.post("/api/links", json={"content": "https://e.com"} | data, headers=kk)).json()["error"]
    assert await error(address="custom", custom="club") == "«club» мекенжайы бос емес."
    assert await error(content="https://bit.ly/x") == "Сорри, бұл жерде админнің құпиясөзі керек"
    assert (await guest.get("/api/links", headers=kk)).json()["error"] == "Кіру керек."
    assert (await guest.post("/api/links", json={}, headers=kk)).json()["error"] == "Сұрау түсініксіз."
    assert "Құпиясөз дұрыс емес." in (await guest.post("/login?lang=kk", data={"password": "мимо"})).text


async def test_unknown_address_in_kazakh(guest):
    r = await guest.get("/abc-kk?lang=kk")
    assert r.status_code == 404 and "Асқар ағайдан" in r.text and "https://b2a.kz/abc-kk" in r.text


async def test_portfolio_links_to_other_languages(guest):
    for path, lang, others in (("/portfolio", "en", ["kk", "ru"]), ("/portfolio/ru", "ru", ["kk", "en"]), ("/portfolio/kk", "kk", ["ru", "en"])):
        r = await guest.get(path)
        assert f'<html lang="{lang}">' in r.text and "set-cookie" not in r.headers
        bar = re.search(r"<header class=\"wrap bar\".*?</header>", r.text, re.S)[0]
        assert re.findall(r'hreflang="(\w+)"', bar) == others


# ---------- открытые страницы ----------

@pytest.mark.parametrize("path", ["/", "/?lang=kk", "/portfolio", "/portfolio/ru", "/portfolio/kk", "/login", "/qr", "/svg", "/pdf/word"])
async def test_public_pages(guest, path):
    r = await guest.get(path)
    assert r.status_code == 200 and "default-src 'none'" in r.headers["content-security-policy"]
    assert "style=" not in r.text and not re.search(r"<script(?![^>]*src=)", r.text)
    for src in re.findall(r'(?:src|href)="(/static/[^"]+)"', r.text):
        assert (await guest.get(src)).status_code == 200, src


async def test_tezjol_opens_whole(guest):
    r = await guest.get("/tezjol")
    assert (r.status_code, r.headers["location"]) == (308, "/tezjol/")
    for name in ("", "index.html", "zones.html", "tips.html", "quiz.html"):
        r = await guest.get("/tezjol/" + name)
        assert r.status_code == 200 and "Tezjol" in r.text
        policy = r.headers["content-security-policy"]
        assert "default-src 'none'" in policy and "unsafe" not in policy and "style=" not in r.text
        for src in re.findall(r'(?:src|href)="([^"#]+)"', r.text):
            assert src in policy if src.startswith("https://cdn.") else (await guest.get("/tezjol/" + src)).status_code == 200, src
    assert (await guest.get("/tezjol/data/zones.json")).json()
    r = await guest.get("/tezjol/нет")
    assert r.status_code == 404 and "b2a.kz" not in r.text


@pytest.mark.parametrize("path", ["/", "/portfolio", "/portfolio/ru", "/portfolio/kk"])
async def test_no_phone_and_no_certificates(guest, path):
    text = (await guest.get(path)).text
    assert not re.search(r"(\+7|\b8)[\s(-]*7\d\d[\s)-]*\d{3}[\s-]*\d\d", text) and "tel:" not in text and "iploma" not in text


# ---------- желание под куранты ----------

def at(monkeypatch, almaty):
    moment = datetime.fromisoformat(almaty + "+05:00").astimezone(UTC)
    monkeypatch.setattr(wishes, "now", lambda: moment)


SEALED = b"\x01" * 12 + b"cipher-bytes-that-must-not-be-logged" + b"\x02" * 16


@pytest.mark.parametrize("moment,is_open", [
    ("2026-12-30T23:59:59", False), ("2026-12-31T00:00:00", True), ("2027-01-01T02:59:59", True), ("2027-01-01T03:00:05", True),
    ("2027-01-01T03:00:13", True), ("2027-01-01T03:00:59", True), ("2027-01-01T03:01:00", False), ("2027-06-01T12:00:00", False),
    ("2027-12-31T00:00:00", True), ("2028-01-01T03:00:00", True),
])
async def test_wish_opens_only_around_new_year(guest, monkeypatch, moment, is_open):
    at(monkeypatch, moment)
    r = await guest.get("/wish")
    assert r.status_code == (200 if is_open else 404)
    assert ('id="wish"' in r.text) == is_open and ("следующий Новый год" in r.text)
    assert ('href="/wish"' in (await guest.get("/")).text) == is_open
    assert (await guest.post("/api/wish", content=SEALED)).status_code == (200 if is_open else 404)


async def test_wish_page(guest, monkeypatch):
    at(monkeypatch, "2027-01-01T02:00:00")
    r = await guest.get("/wish")
    assert "только зашифрованным" in r.text and "не отправляется на сервер" not in r.text
    assert "<form" not in r.text, "в форме желание могло бы уйти вместе с отправкой"
    field = r.text[r.text.index("<textarea"):r.text.index("</textarea>")]
    assert 'autocomplete="off"' in field and 'spellcheck="false"' in field and " name=" not in field and "maxlength" not in field
    assert r.headers["cache-control"] == "no-store" and (await guest.get("/")).headers["cache-control"] == "no-store"
    script = (Path(main.__file__).parent / "static/js/wish.js").read_text()
    assert not any(x in script for x in ("localStorage", "sessionStorage", "sendBeacon", "XMLHttpRequest", "location", "cookie", "console."))
    assert re.findall(r'fetch\("([^"]+)"', script) == ["/health", "/api/wish", "/api/wish/"]
    assert "Тілек тілеу" in (await guest.get("/wish?lang=kk")).text


async def test_wish_cipher_is_wiped_and_dropped(guest, monkeypatch, caplog):
    at(monkeypatch, "2027-01-01T03:00:01")
    monkeypatch.setattr(wishes, "PAUSE", 0.05)
    caplog.set_level("DEBUG", logger="aqy")
    key = (await guest.post("/api/wish", content=SEALED)).json()["id"]
    box = wishes.live[key]
    assert (await guest.get("/api/wish/" + key)).json() == {"erased": False}
    await asyncio.sleep(0.4)
    assert bytes(box[:20]) != SEALED[:20], "шифр должен затираться, а не просто ждать удаления"
    await asyncio.gather(*wishes._tasks)
    assert (await guest.get("/api/wish/" + key)).json() == {"erased": True}
    assert len(box) == 0 and not wishes.live and wishes.held == 0
    assert "cipher-bytes" not in caplog.text
    assert (await guest.get("/api/wish/nothing")).json() == {"erased": False}


async def test_wish_limits(guest, monkeypatch):
    at(monkeypatch, "2027-01-01T03:00:01")
    monkeypatch.setattr(wishes, "PAUSE", 0)
    assert (await guest.post("/api/wish", content=b"short")).status_code == 400
    assert (await guest.post("/api/wish", content=b"x" * (wishes.MAX + 1))).status_code == 413
    monkeypatch.setattr(wishes, "POOL", 50)
    assert (await guest.post("/api/wish", content=b"x" * 60)).status_code == 503
    monkeypatch.setattr(wishes, "POOL", 10**6)
    assert (await guest.post("/api/wish", content=SEALED, headers={"Origin": "https://evil.kz"})).status_code == 403
    monkeypatch.setattr(ratelimit.wishes, "limit", 10)
    for _ in range(10):
        last = (await guest.post("/api/wish", content=SEALED)).status_code
    assert last == 429
    await asyncio.gather(*wishes._tasks)
    assert wishes.held == 0 and not wishes.live


async def test_wish_big_ones_leave_room_for_small(monkeypatch):
    for name, value in (("POOL", 100_000), ("RESERVE", 40_000), ("SMALL", 1000), ("PAUSE", 0.05)):
        monkeypatch.setattr(wishes, name, value)

    async def body(size):
        yield b"x" * size

    await wishes.receive(body(50_000))
    with pytest.raises(wishes.Refused):
        await wishes.receive(body(20_000))
    await wishes.receive(body(900))
    await asyncio.gather(*wishes._tasks)
    assert wishes.held == 0 and not wishes.live


async def test_wish_upload_cut_off_leaves_nothing():
    async def broken():
        yield b"x" * 1000
        raise ConnectionError

    with pytest.raises(ConnectionError):
        await wishes.receive(broken())
    assert wishes.held == 0 and not wishes.live


async def test_wish_address_is_taken(guest):
    assert await refused(guest, address="custom", custom="wish")
