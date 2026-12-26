"""HTTP-сервер на unix-сокете. Сам файлы не разбирает: кладёт в папку в памяти,
запускает процесс-задание, отдаёт результат и стирает папку."""
import asyncio
import contextlib
import json
import mimetypes
import os
import resource
import shutil
import signal
import sys
import tempfile
import urllib.parse
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.background import BackgroundTask
from starlette.exceptions import HTTPException
from starlette.formparsers import MultiPartException
from starlette.requests import ClientDisconnect, Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from .common import tr
from .job import OPS

WORK = Path(os.environ.get("WORK_DIR", "/work"))
SOCKET = os.environ.get("WORKER_SOCKET", "/run/aqy/worker.sock")
TIMEOUT = int(os.environ.get("JOB_TIMEOUT", "240"))
SLOT_COUNT = int(os.environ.get("JOB_SLOTS", "2"))
SLOTS = asyncio.Semaphore(SLOT_COUNT)
MAX_FILES = 100
MAX_RESULT = 150 * 1024 * 1024
# Включено только в своём контейнере, где кроме сервера и заданий никого нет.
ISOLATED = os.environ.get("WORKER_ISOLATED") == "1" and SLOT_COUNT == 1
_socket_inode: int | None = None
_active: set[Path] = set()  # папки, у которых есть живой запрос: уборщик их не трогает


def fail(request: Request, text: str, status: int = 422, **kw) -> JSONResponse:
    return JSONResponse({"error": tr(lang_of(request), text, **kw)}, status_code=status)


def lang_of(request: Request) -> str:
    return "kk" if request.query_params.get("lang") == "kk" else "ru"


def limits() -> None:
    """Выполняется в дочернем процессе перед запуском задания."""
    os.setsid()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CPU, (TIMEOUT * 2, TIMEOUT * 2))
    # При нехватке памяти ядро должно убить задание, а не сервер.
    with contextlib.suppress(OSError):
        Path("/proc/self/oom_score_adj").write_text("900")


def kill_group(pid: int) -> None:
    with contextlib.suppress(ProcessLookupError):
        os.killpg(pid, signal.SIGKILL)


def clean_up_after_job() -> None:
    """Взломанный файл мог оставить процесс в чужой группе или подменить сокет. Добиваем всех, кроме себя."""
    global _socket_inode
    # PID 1 и вызвавшего ядро не трогает. Отказ по одному процессу (в эту секунду Docker запускает проверку здоровья)
    # остальным не мешает: сигнал уже ушёл всем, до кого можно дотянуться.
    with contextlib.suppress(OSError):
        os.kill(-1, signal.SIGKILL)
    try:
        inode = os.stat(SOCKET).st_ino
    except OSError:
        inode = None
    if _socket_inode is None:
        _socket_inode = inode
    if inode is None or inode != _socket_inode:
        print("сокет подменён, перезапускаюсь", flush=True)
        os._exit(1)


async def execute(op: str, root: Path, request: Request) -> dict:
    env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "HOME": str(root / "tmp"), "TMPDIR": str(root / "tmp"),
           "PYTHONDONTWRITEBYTECODE": "1"}
    p = await asyncio.create_subprocess_exec(
        sys.executable, "-W", "ignore", "-m", "worker.job", op, str(root),
        cwd="/srv", env=env, preexec_fn=limits,
        stdin=asyncio.subprocess.DEVNULL,
    )
    waiting = asyncio.create_task(p.wait())
    try:
        for _ in range(TIMEOUT * 2):
            done, _ = await asyncio.wait({waiting}, timeout=0.5)
            if done:
                break
            if await request.is_disconnected():
                raise ClientDisconnect()
        else:
            return {"error": tr(lang_of(request), "Не уложился в {n} секунд. Попробуй файл поменьше.", n=TIMEOUT)}
    finally:
        kill_group(p.pid)
        await waiting
        if ISOLATED:
            clean_up_after_job()
    try:
        return json.loads((root / "result.json").read_text())
    except (FileNotFoundError, ValueError):
        return {"error": tr(lang_of(request), "Файлу не хватило памяти сервера. Попробуй файл поменьше.")}


async def take_slot(request: Request) -> None:
    """Ждёт очереди. Если человек ушёл, не ждёт: иначе его файл занимал бы память до своей очереди."""
    waiting = asyncio.create_task(SLOTS.acquire())
    try:
        while not (await asyncio.wait({waiting}, timeout=0.5))[0]:
            if await request.is_disconnected():
                raise ClientDisconnect()
    except BaseException:
        if waiting.done() and not waiting.cancelled():
            SLOTS.release()
        waiting.cancel()
        raise


def safe_name(name: str | None) -> str:
    """Имя без папок и не длиннее 210 байт: к нему ещё допишут « - сжатый.pdf», а предел файловой системы 255."""
    p = Path((name or "file").replace("\\", "/"))
    return (p.stem.encode()[:200].decode(errors="ignore") + p.suffix[:10]) or "file"


async def run(request: Request):
    global _socket_inode
    if _socket_inode is None:  # запрос пришёл по настоящему сокету: запоминаем его
        with contextlib.suppress(OSError):
            _socket_inode = os.stat(SOCKET).st_ino
    op = request.path_params["op"]
    if op not in OPS:
        return fail(request, "Нет такой операции.", 404)
    root = Path(tempfile.mkdtemp(prefix="job-", dir=WORK))
    _active.add(root)
    keep = False
    try:
        for name in ("in", "out", "tmp"):
            (root / name).mkdir()
        async with request.form(max_files=MAX_FILES, max_fields=4, max_part_size=1024 * 1024) as form:
            files = []
            for i, item in enumerate(form.getlist("files")):
                if isinstance(item, str):
                    continue
                # На диске имя служебное: присланное имя не влияет на пути.
                with open(root / "in" / f"{i:03}", "wb") as out:
                    while chunk := await item.read(1024 * 1024):
                        out.write(chunk)
                files.append({"path": f"{i:03}", "name": safe_name(item.filename)})
                await item.close()
            try:
                params = json.loads(form.get("params") or "{}")
            except ValueError:
                return fail(request, "Не понял настройки.")
        if not files:
            return fail(request, "Не вижу файла.")
        if not isinstance(params, dict):
            return fail(request, "Не понял настройки.")
        (root / "job.json").write_text(json.dumps({"files": files, "params": params, "lang": lang_of(request)}))
        # Место в очереди занимает только сама работа. Пока файл едет по сети, другие не ждут.
        await take_slot(request)
        try:
            result = await execute(op, root, request)
        finally:
            SLOTS.release()
        if "error" in result:
            return JSONResponse({"error": result["error"]}, status_code=422)  # уже на нужном языке
        target = root / "out" / Path(result["file"]).name
        if target.stat().st_size > MAX_RESULT:
            return fail(request, "Результат получился больше 150 МБ. Раздели файл или выбери качество ниже.")
        for name in ("in", "tmp"):  # память нужна следующим, а отдавать осталось только результат
            shutil.rmtree(root / name, ignore_errors=True)
        kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        response = FileResponse(target, media_type=kind, filename=target.name, headers={
            "X-Notes": urllib.parse.quote("\n".join(result.get("notes", [])))},
            background=BackgroundTask(shutil.rmtree, root, ignore_errors=True))
        keep = True
        return response
    except (MultiPartException, HTTPException) as e:
        text = str(getattr(e, "message", None) or getattr(e, "detail", ""))
        print("multipart:", text, flush=True)
        if "Too many files" in text:
            return fail(request, "Не больше {n} файлов за раз.", n=MAX_FILES)
        return fail(request, "Файл пришёл повреждённым, отправь ещё раз.")
    except ClientDisconnect:
        return fail(request, "Отменено.", 499)
    except OSError as e:
        print("io:", e.errno, e.strerror, flush=True)
        return fail(request, "На сервере не хватило места под этот файл. Попробуй поменьше.", 507)
    finally:
        _active.discard(root)  # дальше папку держит только отдача, а если она сорвётся, приберёт уборщик
        if not keep:
            shutil.rmtree(root, ignore_errors=True)


async def sweep() -> None:
    """Страховка: если отдача сорвалась, папка всё равно исчезнет."""
    import time

    while True:
        for d in WORK.glob("job-*"):
            with contextlib.suppress(OSError):
                if d not in _active and time.time() - d.stat().st_mtime > TIMEOUT * 3:
                    shutil.rmtree(d, ignore_errors=True)
        await asyncio.sleep(60)


@contextlib.asynccontextmanager
async def lifespan(_app):
    for d in WORK.glob("job-*"):
        shutil.rmtree(d, ignore_errors=True)
    task = asyncio.create_task(sweep())
    yield
    task.cancel()


async def health(_request):
    return JSONResponse({"ok": True})


app = Starlette(routes=[Route("/health", health), Route("/run/{op}", run, methods=["POST"])], lifespan=lifespan)

if __name__ == "__main__":
    os.environ["TMPDIR"] = tempfile.tempdir = str(WORK)
    with contextlib.suppress(FileNotFoundError):
        os.unlink(SOCKET)
    os.umask(0o007)
    uvicorn.run(app, uds=SOCKET, log_level="warning", access_log=False)
