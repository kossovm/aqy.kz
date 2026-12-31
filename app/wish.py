"""Желание под куранты. Сервер получает только шифр: ключ остался в телефоне и там же выброшен.

Шифр лежит в памяти процесса SECONDS секунд, всё это время его затирают случайными байтами, потом
удаляют. Ни базы, ни файла, ни строчки о содержимом в журнале. Принимаем с 00:00 31 декабря до
03:01 1 января по Алматы, каждый год. Считаем от UTC: пояс сервера ни на что не влияет."""
import asyncio
import os
import secrets
from datetime import UTC, datetime, timedelta

MAX = 2 * 1024 * 1024 + 28   # 2 МБ текста плюс вектор и метка AES-GCM
POOL = 24 * 1024 * 1024      # всего под желания: у контейнера 256 МБ
SMALL, RESERVE = 32 * 1024, 8 * 1024 * 1024  # обычному желанию оставлено место, даже если большие заняли своё
SECONDS, PAUSE = 12, 1.0
ALMATY = timedelta(hours=5)

held = 0                                 # байт под желаниями, вместе с ещё не дошедшими целиком
live: dict[str, bytearray] = {}
erased: dict[str, None] = {}             # номера стёртых, чтобы телефон мог переспросить
_tasks: set[asyncio.Task] = set()


class Refused(Exception):
    """args[0] это код ответа."""


def now() -> datetime:
    return datetime.now(UTC)


def is_open() -> bool:
    a = now() + ALMATY
    return (a.month, a.day) == (12, 31) or ((a.month, a.day) == (1, 1) and (a.hour, a.minute) < (3, 1))


def ms() -> int:
    return int(now().timestamp() * 1000)


def closes() -> int:
    a = now() + ALMATY
    return int((datetime(a.year + (a.month == 12), 1, 1, 3, 1, tzinfo=UTC) - ALMATY).timestamp() * 1000)


async def receive(chunks) -> str:
    global held
    box = bytearray()
    try:
        async with asyncio.timeout(60):
            async for chunk in chunks:
                if len(box) + len(chunk) > MAX:
                    raise Refused(413)
                if held + len(chunk) > POOL - (RESERVE if len(box) + len(chunk) > SMALL else 0):
                    raise Refused(503)
                box += chunk
                held += len(chunk)
        if len(box) < 29:
            raise Refused(400)
    except BaseException:
        held -= len(box)
        box.clear()
        raise
    key = secrets.token_urlsafe(16)
    live[key] = box
    task = asyncio.create_task(erase(key))  # своя задача: обрыв связи стиранию не мешает
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return key


async def erase(key: str) -> None:
    global held
    box = live[key]
    size, step = len(box), len(box) // SECONDS + 1
    try:
        for start in range(0, SECONDS * step, step):
            end = min(start + step, size)
            if start < end:
                box[start:end] = os.urandom(end - start)
            await asyncio.sleep(PAUSE)
    finally:
        box.clear()
        del live[key]
        held -= size
        erased[key] = None
        while len(erased) > 10_000:
            del erased[next(iter(erased))]
