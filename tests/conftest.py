"""Тесты ходят в настоящие Postgres и Shlink. Перед каждым тестом сайта обе базы очищаются.

Чтобы не стереть рабочие ссылки, ключ тестового Shlink всегда testkey: рабочий его не примет.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
url = os.environ.get("TEST_DATABASE_URL", "postgresql://aqy:dev@127.0.0.1:5544/aqy_test")
if not url.rsplit("/", 1)[-1].split("?")[0].endswith("_test"):
    sys.exit("Имя тестовой базы должно кончаться на _test: тесты её стирают.")
os.environ.update(DATABASE_URL=url, PUBLIC_URL="https://aqy.kz", SHLINK_API_KEY="testkey",
                  SHLINK_URL=os.environ.get("TEST_SHLINK_URL", "http://127.0.0.1:8085"), FALLBACK_URL="https://b2a.kz", DOMAIN_CHECK_URL="", COOKIE_SECURE="1", TRUST_PROXY="1")

from app import security  # noqa: E402

PASSWORD = "correct horse battery"
os.environ["ADMIN_PASSWORD_HASH"] = security.make_hash(PASSWORD)
object.__setattr__(security.settings, "password_hash", os.environ["ADMIN_PASSWORD_HASH"])

import httpx  # noqa: E402
import pytest_asyncio  # noqa: E402

from app import db, main, ratelimit, shlink  # noqa: E402


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def running():
    async with main.lifespan(main.app):
        yield


@pytest_asyncio.fixture(loop_scope="session")
async def clean(running):
    async with db.pool.connection() as c:
        await c.execute("TRUNCATE notes, sessions")
    for row in await shlink.everything():
        await shlink.delete(row["shortCode"])
    for x in vars(ratelimit).values():
        if isinstance(x, ratelimit.Limiter):
            x.hits.clear()


def client(**kw):
    return httpx.AsyncClient(transport=httpx.ASGITransport(main.app), base_url="https://aqy.kz", headers={"Origin": "https://aqy.kz"} | kw)


@pytest_asyncio.fixture(loop_scope="session")
async def guest():
    async with client() as c:
        yield c


@pytest_asyncio.fixture(loop_scope="session")
async def owner():
    async with client() as c:
        r = await c.post("/login", data={"password": PASSWORD})
        assert r.status_code == 303
        yield c
