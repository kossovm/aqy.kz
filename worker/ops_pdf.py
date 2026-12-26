"""Операции над PDF."""
import json
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

import pymupdf

from .common import InFile, Job, UserError, human_size, parse_ranges

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MAX_PAGES = 1000
MAX_PIXELS = 50_000_000
OCR_LANGS = {"rus", "kaz", "eng"}


def open_pdf(f: InFile, allow_locked: bool = False) -> pymupdf.Document:
    with open(f.path, "rb") as fh:
        if b"%PDF-" not in fh.read(1024):
            raise UserError("«{name}» не похож на PDF.", name=f.name)
    try:
        doc = pymupdf.open(f.path, filetype="pdf")
    except Exception:
        raise UserError("«{name}» повреждён, открыть не получилось.", name=f.name) from None
    if doc.needs_pass and not allow_locked:
        raise UserError("«{name}» закрыт паролем. Сначала сними его инструментом «Снять пароль».", name=f.name)
    if not doc.needs_pass:
        if doc.page_count == 0:
            raise UserError("В «{name}» нет страниц.", name=f.name)
        if doc.page_count > MAX_PAGES:
            raise UserError("В «{name}» больше {n} страниц, это слишком много.", name=f.name, n=MAX_PAGES)
    return doc


def save(doc: pymupdf.Document, path: Path, **kw) -> Path:
    doc.save(path, garbage=3, deflate=True, use_objstms=1, **kw)
    return path


def zip_dir(files: list[Path], target: Path) -> Path:
    with zipfile.ZipFile(target, "w", zipfile.ZIP_STORED) as z:
        for f in files:
            z.write(f, f.name)
            f.unlink()  # память ограничена, исходники архива больше не нужны
    return target


def merge(job: Job) -> Path:
    if len(job.files) < 2:
        raise UserError("Чтобы сшить, нужно хотя бы два файла.")
    result, toc = pymupdf.open(), []
    for f in job.files:
        doc = open_pdf(f)
        start = result.page_count
        toc.append([1, f.stem, start + 1])
        toc += [[lvl + 1, title, page + start] for lvl, title, page, *_ in doc.get_toc() if page > 0]
        result.insert_pdf(doc)
        doc.close()
    result.set_toc(toc)
    job.note("Файлов: {n}, страниц: {pages}", n=len(job.files), pages=result.page_count)
    return save(result, job.out / f"{job.files[0].stem} + {len(job.files) - 1}.pdf")


def split(job: Job) -> Path:
    f = job.one
    doc = open_pdf(f)
    n = doc.page_count
    mode = job.choice("mode", ("ranges", "each", "every", "extract"), "ranges")
    if mode == "each":
        groups = [[i] for i in range(n)]
    elif mode == "every":
        step = job.integer("every", 2, 1, n)
        groups = [list(range(i, min(i + step, n))) for i in range(0, n, step)]
    else:
        groups = parse_ranges(job.text("ranges", limit=2000), n)
        if mode == "extract":
            groups = [[p for g in groups for p in g]]
    files = []
    for g in groups:
        part = pymupdf.open()
        if g == list(range(g[0], g[-1] + 1)):
            part.insert_pdf(doc, from_page=g[0], to_page=g[-1])
        else:
            for p in g:
                part.insert_pdf(doc, from_page=p, to_page=p)
        if mode == "extract":
            target = job.result(f.stem, "выбранные страницы", "pdf")
        else:
            target = job.result(f.stem, "стр {n}", "pdf", n=g[0] + 1 if len(g) == 1 else f"{g[0] + 1}-{g[-1] + 1}")
        if target in files:  # один и тот же диапазон указали дважды
            continue
        files.append(save(part, target))
        part.close()
    job.note("Файлов получилось: {n}", n=len(files))
    return files[0] if len(files) == 1 else zip_dir(files, job.result(f.stem, "по частям", "zip"))


def pages(job: Job) -> Path:
    """Новый порядок, удаление и поворот: [{"p": 0, "r": 90}, …]."""
    f = job.one
    doc = open_pdf(f)
    order = job.params.get("order")
    if not isinstance(order, list) or not order:
        raise UserError("Не осталось ни одной страницы.")
    if len(order) > MAX_PAGES:
        raise UserError("Слишком много страниц.")
    try:
        plan = [(int(x["p"]), int(x.get("r", 0)) % 360) for x in order]
    except (TypeError, KeyError, ValueError):
        raise UserError("Не понял порядок страниц.") from None
    if any(not 0 <= p < doc.page_count or r % 90 for p, r in plan):
        raise UserError("Не понял порядок страниц.")
    out = pymupdf.open()
    if len({p for p, _ in plan}) == len(plan):
        doc.select([p for p, _ in plan])
        out = doc
    else:  # select не копирует страницу дважды, поэтому дубли собираем отдельно
        for p, _ in plan:
            out.insert_pdf(doc, from_page=p, to_page=p)
    for page, (_, rot) in zip(out, plan):
        if rot:
            page.set_rotation((page.rotation + rot) % 360)
    job.note("Страниц: {n}", n=len(plan))
    return save(out, job.result(f.stem, "страницы", "pdf"))


def compress(job: Job) -> Path:
    f = job.one
    before = f.path.stat().st_size
    dpi, quality = {"light": (150, 80), "medium": (110, 65), "strong": (72, 45)}[
        job.choice("level", ("light", "medium", "strong"), "medium")
    ]
    doc = open_pdf(f)
    doc.rewrite_images(dpi_threshold=dpi + 10 if dpi > 72 else 73, dpi_target=dpi, quality=quality)
    try:
        doc.subset_fonts()
    except Exception:
        pass  # нестандартный шрифт: оставляем как есть, остальное всё равно сожмётся
    target = job.result(f.stem, "сжатый", "pdf")
    doc.save(target, garbage=4, deflate=True, deflate_images=True, deflate_fonts=True, use_objstms=1, clean=True)
    after = target.stat().st_size
    if after >= before * 0.98:
        shutil.copyfile(f.path, target)
        job.note("Файл уже плотный: {size}. Вернул его без изменений." if dpi == 72 else
                 "Файл уже плотный: {size}. Вернул его без изменений, попробуй уровень сильнее.", size=human_size(before))
    else:
        job.note("Было {before}, стало {after}: меньше на {n}%", before=human_size(before), after=human_size(after), n=round(100 - after / before * 100))
    return target


def _langs(job: Job) -> str:
    chosen = [x for x in job.text("langs", "rus+kaz+eng").split("+") if x in OCR_LANGS]
    return "+".join(chosen or ["rus", "kaz", "eng"])


def _run_ocr(job: Job, src: Path, target: Path, force: bool = False) -> None:
    cmd = ["ocrmypdf", "--force-ocr" if force else "--skip-text", "--rotate-pages", "-l", _langs(job),
           "--output-type", "pdf", "--jobs", "2", "--optimize", "1", "--quiet", str(src), str(target)]
    p = subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    if p.returncode or not target.exists():
        print(p.stderr[-2000:], flush=True)
        raise UserError("Распознать текст не получилось.")


def is_scan(doc: pymupdf.Document) -> bool:
    """Скан: на большинстве страниц есть картинка, а текста почти нет."""
    pictures = sum(len(page.get_text().strip()) < 20 and bool(page.get_images()) for page in doc)
    return pictures * 2 > doc.page_count


def ocr(job: Job) -> Path:
    f = job.one
    open_pdf(f).close()
    target = job.result(f.stem, "с текстом", "pdf")
    _run_ocr(job, f.path, target)
    chars = sum(len(p.get_text().strip()) for p in pymupdf.open(target))
    job.note("Знаков текста в файле: {n}. Теперь по нему работают поиск и копирование.", n=chars)
    return target


def text(job: Job) -> Path:
    f = job.one
    doc = open_pdf(f)
    if is_scan(doc):
        ready = job.tmp / "ocr.pdf"
        _run_ocr(job, f.path, ready)
        doc = pymupdf.open(ready)
        job.note("Это скан, текст распознан. Проверь имена и цифры.")
    target = job.out / f"{f.stem}.txt"
    target.write_text("\n\n".join(p.get_text(sort=True).rstrip() for p in doc) + "\n", encoding="utf-8")
    return target


def to_word(job: Job) -> Path:
    from .docx_fix import convert

    f = job.one
    doc = open_pdf(f)
    if doc.page_count > 300:
        raise UserError("Для Word не больше 300 страниц за раз. Раздели файл и переведи частями.")
    scan = is_scan(doc)
    doc.close()
    src = f.path
    if scan:
        src = job.tmp / "ocr.pdf"
        _run_ocr(job, f.path, src)
        job.note("Это скан: текст распознан, вёрстка простая. Проверь имена и цифры.")
    target = job.out / f"{f.stem}.docx"
    convert(src, target, scanned=scan)
    return target


def to_images(job: Job) -> Path:
    f = job.one
    doc = open_pdf(f)
    if doc.page_count > 200:
        raise UserError("В картинки не больше 200 страниц за раз.")
    dpi = job.choice("dpi", (100, 150, 300), 150)
    ext = job.choice("format", ("jpg", "png"), "jpg")
    files, width = [], len(str(doc.page_count))
    for i, page in enumerate(doc, 1):
        real = min(dpi, int(72 * (MAX_PIXELS / max(1, page.rect.width * page.rect.height)) ** 0.5))
        pix = page.get_pixmap(dpi=max(real, 10), alpha=False)
        target = job.out / (f"{f.stem}.{ext}" if doc.page_count == 1 else f"{f.stem} - {i:0{width}}.{ext}")
        pix.save(target, jpg_quality=88) if ext == "jpg" else pix.save(target)
        files.append(target)
    job.note("Картинок: {n}", n=len(files))
    return files[0] if len(files) == 1 else zip_dir(files, job.result(f.stem, "картинки", "zip"))


def numbers(job: Job) -> Path:
    f = job.one
    doc = open_pdf(f)
    start = job.integer("start", 1, 0, 99999)
    skip = job.integer("skip", 0, 0, doc.page_count)
    place = job.choice("place", ("center", "right", "left"), "center")
    total = doc.page_count - skip + start - 1
    font = pymupdf.Font(fontfile=FONT.replace("-Bold", ""))
    for i, page in enumerate(doc):
        if i < skip:
            continue
        label = f"{i - skip + start} / {total}" if job.params.get("total") else str(i - skip + start)
        # Пишем в координатах видимой страницы, иначе на повёрнутых номер уедет вбок.
        box, size = page.rect, 10
        w = font.text_length(label, size)
        x = {"center": (box.width - w) / 2, "right": box.width - w - 36, "left": 36}[place]
        point = pymupdf.Point(x, box.height - 24) * page.derotation_matrix
        page.insert_text(point, label, fontsize=size, fontname="aqynum", fontfile=font_path(), rotate=page.rotation)
    return save(doc, job.result(f.stem, "с номерами", "pdf"))


def font_path() -> str:
    return FONT.replace("-Bold", "")


def watermark(job: Job) -> Path:
    f = job.one
    label = job.text("text", limit=80).strip()
    if not label:
        raise UserError("Напиши текст водяного знака.")
    doc = open_pdf(f)
    opacity = job.integer("opacity", 18, 5, 80) / 100
    font = pymupdf.Font(fontfile=FONT)
    for page in doc:
        page.remove_rotation()
        box = page.rect
        diagonal = (box.width**2 + box.height**2) ** 0.5
        size = min(120, diagonal * 0.72 / max(font.text_length(label, 1), 0.1))
        width = font.text_length(label, size)
        center = pymupdf.Point(box.width / 2, box.height / 2)
        writer = pymupdf.TextWriter(box, color=(0.55, 0.32, 1), opacity=opacity)
        writer.append(pymupdf.Point(center.x - width / 2, center.y + size * 0.35), label, font=font, fontsize=size)
        angle = pymupdf.Matrix(1, 1).prerotate(-45 if box.height >= box.width else -30)
        writer.write_text(page, morph=(center, angle), overlay=True)
    return save(doc, job.result(f.stem, "с водяным знаком", "pdf"))


def protect(job: Job) -> Path:
    f = job.one
    password = str(job.params.get("password") or "")
    if not 1 <= len(password.encode()) <= 127:
        raise UserError("Нужен пароль, не длиннее 127 символов.")
    doc = open_pdf(f)
    return save(doc, job.result(f.stem, "с паролем", "pdf"),
                encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=password, owner_pw=password)


def unlock(job: Job) -> Path:
    f = job.one
    doc = open_pdf(f, allow_locked=True)
    if doc.needs_pass:
        if not doc.authenticate(str(job.params.get("password") or "")):
            raise UserError("Пароль не подошёл.")
    elif not doc.metadata.get("encryption"):
        job.note("На файле и не было пароля.")
    return save(doc, job.result(f.stem, "без пароля", "pdf"), encryption=pymupdf.PDF_ENCRYPT_NONE)


def preview(job: Job) -> Path:
    """Миниатюры для экрана «Страницы»: JSON с картинками."""
    import base64

    doc = open_pdf(job.one)
    if doc.page_count > 300:
        raise UserError("Миниатюры показываю до 300 страниц. Сначала раздели файл.")
    items = []
    for page in doc:
        zoom = min(220 / page.rect.width, 300 / page.rect.height)
        data = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("jpg", jpg_quality=70)
        items.append("data:image/jpeg;base64," + base64.b64encode(data).decode())
    target = job.out / "preview.json"
    target.write_text(json.dumps({"pages": items}))
    return target
