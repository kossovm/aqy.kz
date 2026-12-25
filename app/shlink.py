"""Клиент Shlink: он хранит короткие адреса, считает открытия и отвечает, куда ведёт адрес.

Shlink виден только этому сайту, наружу его API не выставлен.
"""
from datetime import datetime, timezone
from urllib.parse import quote

import httpx

from .config import settings

client = httpx.AsyncClient(base_url=settings.shlink_url, timeout=8, follow_redirects=False)
API = "/rest/v3/short-urls"


class Down(Exception):
    """Shlink не ответил. Это не то же самое, что «адреса нет»."""


class Taken(Exception):
    pass


async def _api(method: str, path: str, **kw) -> dict | None:
    try:
        r = await client.request(method, path, headers={"X-Api-Key": settings.shlink_api_key}, **kw)
        if r.status_code == 404:
            return None
        data = r.json() if r.content else {}
    except (httpx.HTTPError, ValueError) as e:
        raise Down(repr(e)) from None
    if r.status_code == 400 and str(data.get("type", "")).endswith("non-unique-slug"):
        raise Taken
    if r.status_code >= 400:
        raise Down(f"{r.status_code} {data.get('detail')}")
    return data


def stamp(moment: datetime | None) -> str | None:
    return moment and moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def until(row: dict) -> datetime | None:
    value = row["meta"]["validUntil"]
    return value and datetime.fromisoformat(value)


def expired(row: dict) -> bool:
    end = until(row)
    return end is not None and end <= datetime.now(timezone.utc)


async def create(code: str, target: str, end: datetime | None) -> dict:
    try:
        return await _api("POST", API, json={"customSlug": code, "longUrl": target, "validUntil": stamp(end), "findIfExists": False})
    except Down:  # мог записать и не успеть ответить: проверяем, чтобы адрес не остался занятым впустую
        row = await get(code)
        if row and row["longUrl"] == target:
            return row
        raise


async def get(code: str) -> dict | None:
    return await _api("GET", f"{API}/{quote(code, safe='')}")


async def change(code: str, **fields) -> dict | None:
    return await _api("PATCH", f"{API}/{quote(code, safe='')}", json=fields)


async def delete(code: str) -> None:
    await _api("DELETE", f"{API}/{quote(code, safe='')}")


async def everything(brief: bool = False, limit: int = 1_000_000, alive: bool = False) -> list[dict]:
    """Все адреса, новые первыми. Лишние поля выбрасываем сразу: памяти у сайта мало. brief: только адрес и срок. alive: без просроченных."""
    rows, page = [], 1
    while True:
        part = (await _api("GET", API, params={"page": page, "itemsPerPage": 500, "orderBy": "dateCreated-DESC"}))["shortUrls"]
        for r in part["data"]:
            if alive and expired(r):
                continue
            row = {"shortCode": r["shortCode"], "meta": {"validUntil": r["meta"]["validUntil"]}}
            if not brief:
                row |= {"longUrl": r["longUrl"], "visitsSummary": {"nonBots": r["visitsSummary"]["nonBots"]}}
            rows.append(row)
        if page >= part["pagination"]["pagesCount"] or len(rows) >= limit:
            return rows[:limit]
        page += 1


async def visit(code: str, query: str, ip: str, headers) -> str | None:
    """Переход по адресу глазами посетителя: Shlink его засчитывает и говорит, куда вести."""
    passed = {k: headers[k].encode("ascii", "ignore").decode() for k in ("user-agent", "referer", "accept-language") if k in headers}
    try:
        r = await client.get(f"/{quote(code, safe='')}" + (f"?{query}" if query else ""),
                             headers=passed | {"X-Forwarded-For": ip, "Host": settings.host})
    except httpx.HTTPError as e:
        raise Down(repr(e)) from None
    if r.status_code == 404:
        return None
    if not r.is_redirect:
        raise Down(str(r.status_code))
    return r.headers["location"]
