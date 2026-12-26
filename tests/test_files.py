"""Обработчик файлов целиком, через его сокет. Нужен запущенный worker: WORKER_SOCKET=/путь/worker.sock."""
import io
import json
import os
import socket
import threading
import time
import urllib.parse
import zipfile

import docx
import httpx
import pymupdf
import pytest
from PIL import Image, ImageDraw

SOCKET = os.environ.get("WORKER_SOCKET", "/run/aqy/worker.sock")
pytestmark = pytest.mark.skipif(not os.path.exists(SOCKET), reason="worker не запущен")


def run(op, files, status=200, **params):
    with httpx.Client(transport=httpx.HTTPTransport(uds=SOCKET), base_url="http://worker", timeout=120) as c:
        r = c.post(f"/run/{op}", data={"params": json.dumps(params)}, files=[("files", f) for f in files])
    assert r.status_code == status, r.text[:500]
    return r if status == 200 else r.json()["error"]


def pdf(*pages, **save):
    d = pymupdf.open()
    for text in pages:
        d.new_page().insert_text((72, 90), text, fontsize=20)
    return d.tobytes(**save)


def texts(data):
    return [p.get_text().strip() for p in pymupdf.open(stream=data, filetype="pdf")]


def picture(size=(300, 200), fmt="PNG", **kw):
    im = Image.new("RGB", size, "white")
    ImageDraw.Draw(im).ellipse((40, 40, size[0] - 40, size[1] - 40), fill="#8c52ff")
    out = io.BytesIO()
    im.save(out, fmt, **kw)
    return out.getvalue()


A, B = ("a.pdf", pdf("one", "two", "three")), ("б.pdf", pdf("four"))


def test_merge_keeps_order_and_name():
    r = run("merge", [B, A])
    assert texts(r.content) == ["four", "one", "two", "three"]
    assert "б + 1.pdf" in urllib.parse.unquote(r.headers["content-disposition"])


@pytest.mark.parametrize("params,expected", [
    ({"mode": "ranges", "ranges": "1, 2-"}, [["one"], ["two", "three"]]), ({"mode": "each"}, [["one"], ["two"], ["three"]]),
    ({"mode": "every", "every": 2}, [["one", "two"], ["three"]]),
])
def test_split(params, expected):
    z = zipfile.ZipFile(io.BytesIO(run("split", [A], **params).content))
    assert [texts(z.read(n)) for n in z.namelist()] == expected


def test_extract_and_bad_ranges():
    assert texts(run("split", [A], mode="extract", ranges="3,1").content) == ["three", "one"]
    for bad in ("", "0", "4", "3-1", "abc", "1-9"):
        assert "." in run("split", [A], status=422, mode="ranges", ranges=bad)


def test_pages_reorder_rotate_delete_duplicate():
    d = pymupdf.open(stream=run("pages", [A], order=[{"p": 2, "r": 90}, {"p": 0, "r": 0}, {"p": 0, "r": 0}]).content, filetype="pdf")
    assert [(p.get_text().strip(), p.rotation) for p in d] == [("three", 90), ("one", 0), ("one", 0)]
    run("pages", [A], status=422, order=[])
    run("pages", [A], status=422, order=[{"p": 7}])


def test_protect_and_unlock():
    locked = run("protect", [A], password="ключ").content
    d = pymupdf.open(stream=locked, filetype="pdf")
    assert d.needs_pass and d.authenticate("ключ")
    assert "Пароль" in run("unlock", [("x.pdf", locked)], status=422, password="мимо")
    assert texts(run("unlock", [("x.pdf", locked)], password="ключ").content) == ["one", "two", "three"]
    assert "паролем" in run("merge", [("x.pdf", locked), A], status=422)


def test_word_keeps_text_and_links():
    d = pymupdf.open()
    page = d.new_page()
    page.insert_text((72, 90), "Contact mail@example.com now")
    box = page.search_for("mail@example.com")[0]
    page.insert_link({"kind": pymupdf.LINK_URI, "from": box, "uri": "mailto:mail@example.com"})
    out = docx.Document(io.BytesIO(run("word", [("cv.pdf", d.tobytes())]).content))
    text = " ".join(p.text for p in out.paragraphs)
    assert "Contact" in text and "mail@example.com" in text and "now" in text


def test_scan_is_recognised_in_russian():
    d = pymupdf.open()
    page = d.new_page()
    page.insert_textbox((60, 80, 540, 400), "Договор аренды помещения\nгород Алматы", fontsize=30, fontname="dv",
                        fontfile=next(p for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",) if os.path.exists(p)))
    scan = pymupdf.open()
    scan.new_page().insert_image(scan[0].rect, pixmap=page.get_pixmap(dpi=200))
    data = scan.tobytes(deflate=True)
    assert texts(data) == [""]
    assert "Алматы" in texts(run("ocr", [("скан.pdf", data)], langs="rus").content)[0]
    assert "Договор аренды" in run("text", [("скан.pdf", data)], langs="rus").content.decode()


def test_office_to_pdf():
    d = docx.Document()
    d.add_paragraph("Қазақша мәтін және русский текст")
    out = io.BytesIO()
    d.save(out)
    assert "Қазақша мәтін және русский текст" in texts(run("office", [("ж.docx", out.getvalue())]).content)[0]
    assert "Привет" in texts(run("office", [("старый.txt", "Привет, мир".encode("cp1251"))]).content)[0]
    both = texts(run("office", [("a.docx", out.getvalue()), ("t.csv", "имя;сумма\nЕрлан;5\n".encode())]).content)
    assert len(both) == 2 and "Ерлан" in both[1]
    assert "не умею" in run("office", [("x.exe", b"MZ")], status=422)


def test_images_to_pdf_and_back():
    r = run("topdf", [("1.png", picture()), ("2.jpg", picture((900, 1600), "JPEG")), A])
    d = pymupdf.open(stream=r.content, filetype="pdf")
    assert d.page_count == 5 and d[0].rect.width > d[0].rect.height and d[1].rect.height > d[1].rect.width
    z = zipfile.ZipFile(io.BytesIO(run("images", [A], format="png", dpi=100).content))
    assert len(z.namelist()) == 3 and Image.open(io.BytesIO(z.read(z.namelist()[0]))).format == "PNG"
    assert run("images", [B], format="jpg", dpi=300).headers["content-type"] == "image/jpeg"


def test_phone_photo_is_upright():
    exif = Image.Exif()
    exif[0x0112] = 6  # телефон держали вертикально
    d = pymupdf.open(stream=run("topdf", [("p.jpg", picture((800, 400), "JPEG", exif=exif))]).content, filetype="pdf")
    assert d[0].rect.height > d[0].rect.width


def test_compress_never_grows():
    noise = Image.effect_noise((2400, 2400), 60).convert("RGB")
    raw = io.BytesIO()
    noise.save(raw, "JPEG", quality=97)
    d = pymupdf.open()
    d.new_page().insert_image((50, 50, 550, 550), stream=raw.getvalue())
    big = d.tobytes()
    assert len(run("compress", [("n.pdf", big)], level="strong").content) < len(big) / 4
    assert len(run("compress", [B], level="light").content) <= len(B[1])


def test_numbers_and_watermark():
    assert "one\n5 / 7" not in "".join(texts(A[1]))
    out = texts(run("numbers", [A], start=5, skip=1, total=True).content)
    assert "5 / 6" in out[1] and "6 / 6" in out[2] and out[0] == "one"
    assert "Черновик" in texts(run("watermark", [A], text="Черновик").content)[0]
    run("watermark", [A], status=422, text=" ")


@pytest.mark.parametrize("kind", ["logo", "bw", "photo"])
def test_svg(kind):
    svg = run("svg", [("лого.png", picture())], kind=kind, colors=2).content.decode()
    assert svg.count("<path") >= 1 and 'viewBox="0 0' in svg and 'width="300"' in svg and "<script" not in svg
    if kind == "logo":
        assert len(svg) < 6000


def test_bad_files_get_clear_errors():
    assert "не похож на PDF" in run("text", [("x.pdf", b"hello")], status=422)
    assert "повреждён" in run("text", [("x.pdf", b"%PDF-1.7\n" + os.urandom(300))], status=422)
    assert "не похож на картинку" in run("svg", [("x.png", b"\x89PNG....")], status=422)
    run("svg", [], status=422)
    run("rm", [A], status=404)


def test_file_name_cannot_escape():
    r = run("compress", [("../../../etc/пароли\n.pdf", A[1])], level="light")
    assert "/" not in urllib.parse.unquote(r.headers["content-disposition"].split("=", 1)[1]).replace("utf-8''", "")


def test_decompression_bomb_is_refused():
    out = io.BytesIO()
    Image.new("1", (30000, 30000)).save(out, "PNG")
    assert "слишком большая" in run("svg", [("bomb.png", out.getvalue())], status=422)


def test_stalled_upload_does_not_block_others():
    """Кто-то начал отправку и замолчал. Остальные должны работать как обычно."""
    slow = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    slow.connect(SOCKET)
    slow.sendall(b"POST /run/merge HTTP/1.1\r\nHost: w\r\nContent-Type: multipart/form-data; boundary=x\r\nContent-Length: 5000000\r\n\r\n--x\r\n")
    try:
        time.sleep(0.5)
        started = time.time()
        assert texts(run("split", [A], mode="extract", ranges="1").content) == ["one"]
        assert time.time() - started < 20
    finally:
        slow.close()


@pytest.mark.parametrize("name,ext", [("д" * 118 + ".pdf", ".pdf"), ("очень длинное имя " * 12 + ".PDF", ".pdf")])
def test_long_names_work(name, ext):
    r = run("watermark", [(name, A[1])], text="Черновик")
    got = urllib.parse.unquote(r.headers["content-disposition"])
    assert got.endswith(ext) and "с водяным знаком" in got


def test_cancelled_upload_leaves_the_queue_and_too_many_files_is_explained():
    assert "100 файлов" in run("merge", [A] * 101, status=422)
    heavy = threading.Thread(target=lambda: run("images", [("h.pdf", pdf(*["стр"] * 60))], format="png", dpi=300))
    heavy.start()
    time.sleep(0.7)
    with pytest.raises(httpx.TimeoutException), httpx.Client(transport=httpx.HTTPTransport(uds=SOCKET), base_url="http://worker", timeout=1) as c:
        c.post("/run/merge", data={"params": "{}"}, files=[("files", A), ("files", B)])
    heavy.join()
    assert texts(run("merge", [A, B]).content)[-1] == "four"


def test_answers_in_kazakh():
    """Язык приходит в адресе запроса: от него зависят ошибки, пометки и имена файлов."""
    def ask(op, files, **params):
        with httpx.Client(transport=httpx.HTTPTransport(uds=SOCKET), base_url="http://worker", timeout=120) as c:
            return c.post(f"/run/{op}", params={"lang": "kk"}, data={"params": json.dumps(params)}, files=[("files", f) for f in files])
    r = ask("split", [A], mode="ranges", ranges="1, 2-3")
    assert urllib.parse.unquote(r.headers["x-notes"]) == "Шыққан файл саны: 2"
    assert "a - бөліктері.zip" in urllib.parse.unquote(r.headers["content-disposition"])
    assert sorted(zipfile.ZipFile(io.BytesIO(r.content)).namelist()) == ["a - 1-бет.pdf", "a - 2-3-бет.pdf"]
    assert ask("split", [A], mode="ranges", ranges="9").json()["error"] == "«9» аралығы жарамайды: файлдағы бет саны: 3."
    assert ask("merge", [A]).json()["error"] == "Біріктіру үшін кемінде екі файл керек."
    assert ask("merge", []).json()["error"] == "Файл жоқ."
    assert ask("nope", [A]).json()["error"] == "Мұндай операция жоқ."
    assert ask("merge", [("{x}.pdf", b"text"), A]).json()["error"] == "«{x}.pdf» PDF-ке ұқсамайды."
