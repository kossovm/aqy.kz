"""Передаёт файл в изолированный контейнер. Сайт его не читает и на диск не кладёт."""
import asyncio

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.requests import ClientDisconnect

from .config import settings
from .i18n import Say, tr

OPS = {"merge", "split", "pages", "compress", "ocr", "text", "word", "images", "numbers",
       "watermark", "protect", "unlock", "preview", "office", "topdf", "svg"}
client = httpx.AsyncClient(
    transport=httpx.AsyncHTTPTransport(uds=settings.worker_socket),
    base_url="http://worker", timeout=httpx.Timeout(900, connect=5),
)


class TooBig(Exception):
    pass


class Download(StreamingResponse):
    """Отдаёт результат и всегда закрывает соединение с обработчиком: тот по нему понимает, что файл можно стереть."""

    def __init__(self, answer: httpx.Response, headers: dict):
        super().__init__(answer.aiter_bytes(), headers=headers)
        self.answer, self.done = answer, lambda: None
        self.size = int(headers.get("content-length") or 0)

    async def __call__(self, scope, receive, send):
        try:
            # Кто забирает медленнее 100 КБ/с, не держит память сервера вечно.
            async with asyncio.timeout(60 + self.size / 100_000):
                await super().__call__(scope, receive, send)
        except TimeoutError:
            pass
        finally:
            self.done()
            await self.answer.aclose()


async def forward(op: str, request: Request, lang: str = "ru"):
    if op not in OPS:
        raise HTTPException(404, "Нет такой операции.")
    kind = request.headers.get("content-type", "")
    if not kind.startswith("multipart/form-data"):
        raise HTTPException(400, "Жду файл.")
    limit = settings.max_upload_mb * 1024 * 1024
    too_big = Say("Больше {mb} МБ за раз нельзя.", mb=settings.max_upload_mb)
    if int(request.headers.get("content-length") or 0) > limit + 65536:
        raise HTTPException(413, too_big)

    clock = asyncio.get_running_loop().time
    received, started, last, size = False, clock(), clock(), 0

    async def body():
        nonlocal received, last, size
        async for chunk in request.stream():
            last = clock()
            size += len(chunk)
            if size > limit + 65536:
                raise TooBig
            yield chunk
        received = True

    sending = asyncio.create_task(client.send(
        client.build_request("POST", f"/run/{op}", params={"lang": lang}, content=body(), headers={"content-type": kind}), stream=True))
    try:
        while not (await asyncio.wait({sending}, timeout=1))[0]:
            if received:
                # Человек закрыл вкладку: обрываем соединение, и обработчик бросает задание.
                if await request.is_disconnected():
                    raise HTTPException(499, "Отменено.")
            elif clock() - last > 40 or (spent := clock() - started) > 180 or (spent > 40 and size / spent < 20_000):
                raise HTTPException(408, "Файл отправляется слишком долго. Попробуй на быстром интернете.")
        answer = sending.result()
    except TooBig:
        raise HTTPException(413, too_big) from None
    except ClientDisconnect:
        raise HTTPException(499, "Отменено.") from None
    except httpx.ConnectError:
        raise HTTPException(503, "Обработчик файлов сейчас не запущен.") from None
    except httpx.HTTPError:
        raise HTTPException(502, "Обработчик файлов прервался. Попробуй ещё раз.") from None
    finally:
        if not sending.done():
            sending.cancel()
            await asyncio.wait({sending}, timeout=5)

    if answer.status_code != 200:
        try:
            text = (await answer.aread() and answer.json())["error"]
        except (ValueError, KeyError, TypeError):
            text = tr(lang, "Обработчик файлов ответил ошибкой.")
        finally:
            await answer.aclose()
        return JSONResponse({"error": text}, status_code=answer.status_code if answer.status_code < 500 else 502)
    keep = {k: v for k, v in answer.headers.items() if k in ("content-type", "content-disposition", "content-length", "x-notes")}
    return Download(answer, keep | {"Cache-Control": "no-store"})
