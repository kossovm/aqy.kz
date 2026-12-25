"""PDF → Word через pdf2docx и починка трёх его ошибок.

1. Ссылка вкладывается внутрь текстового фрагмента (w:r > w:hyperlink). Это неверный
   документ: LibreOffice такой текст просто не показывает, и из файла пропадает почта.
2. Высота строк текста и таблиц задаётся жёстко (exact), и всё, что не влезло, обрезается.
3. Фотографии сохраняются как PNG, и файл вырастает раз в десять.
"""
import copy
import io
import logging
from pathlib import Path

from docx import Document
from docx.opc.packuri import PackURI
from docx.oxml.ns import qn
from docx.parts.image import ImagePart
from pdf2docx import Converter
from PIL import Image

from .common import UserError

logging.getLogger().setLevel(logging.ERROR)


def convert(src: Path, target: Path, scanned: bool = False) -> None:
    conv = Converter(str(src))
    try:
        conv.convert(str(target), ocr=2 if scanned else 0, multi_processing=False, ignore_page_error=False)
    except Exception as e:
        print(repr(e), flush=True)
        raise UserError("Перевести этот PDF в Word не получилось.") from None
    finally:
        conv.close()
    repair(target)


def repair(path: Path) -> None:
    doc = Document(str(path))
    body = doc.element.body
    for link in list(body.iter(qn("w:hyperlink"))):
        outer = link.getparent()
        if outer.tag != qn("w:r"):
            continue
        style = outer.find(qn("w:rPr"))
        for run in link.findall(qn("w:r")):
            old = run.find(qn("w:rPr"))
            if old is not None:
                run.remove(old)
            if style is not None:
                run.insert(0, copy.deepcopy(style))
            for t in run.findall(qn("w:t")):
                t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        outer.addnext(link)
        if all(child.tag == qn("w:rPr") for child in outer):
            outer.getparent().remove(outer)
    for spacing in body.iter(qn("w:spacing")):
        if spacing.get(qn("w:lineRule")) == "exact":
            spacing.set(qn("w:lineRule"), "atLeast")
    for height in body.iter(qn("w:trHeight")):
        if height.get(qn("w:hRule")) == "exact":
            height.set(qn("w:hRule"), "atLeast")
    for part in doc.part.package.iter_parts():
        if isinstance(part, ImagePart) and len(part.blob) > 150_000:
            shrink(part)
    doc.save(str(path))


def shrink(part: ImagePart) -> None:
    im = Image.open(io.BytesIO(part.blob))
    if im.mode in ("RGBA", "LA", "P") and im.convert("RGBA").getchannel("A").getextrema()[0] < 255:
        return  # прозрачность в JPEG не сохранить
    im = im.convert("RGB")
    im.thumbnail((2000, 2000), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=85, optimize=True)
    if out.tell() < len(part.blob):
        part._blob = out.getvalue()
        part._content_type = "image/jpeg"
        part.partname = PackURI(str(part.partname).rsplit(".", 1)[0] + ".jpg")
