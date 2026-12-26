"""Office → PDF, картинки → PDF, картинка → SVG."""
import re
import subprocess
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

from .common import InFile, Job, UserError, human_size
from .ops_pdf import open_pdf, save

register_heif_opener()
Image.MAX_IMAGE_PIXELS = 60_000_000  # вдвое больше Pillow отвергнет сам

OFFICE = {".docx", ".doc", ".odt", ".rtf", ".txt", ".xlsx", ".xls", ".ods", ".csv", ".pptx", ".ppt", ".odp"}
A4 = (595.0, 842.0)


def open_image(f: InFile) -> Image.Image:
    try:
        im = Image.open(f.path)
        im.load()
    except (UnidentifiedImageError, OSError, SyntaxError):
        raise UserError("«{name}» не похож на картинку.", name=f.name) from None
    except Image.DecompressionBombError:
        raise UserError("«{name}» слишком большая картинка.", name=f.name) from None
    return ImageOps.exif_transpose(im)


def flatten(im: Image.Image) -> Image.Image:
    if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
        rgba = im.convert("RGBA")
        base = Image.new("RGB", rgba.size, "white")
        base.paste(rgba, mask=rgba.getchannel("A"))
        return base
    return im.convert("RGB")


def office_to_pdf(job: Job) -> Path:
    results = []
    for i, f in enumerate(job.files):
        ext = Path(f.name).suffix.lower()
        if ext not in OFFICE:
            raise UserError("«{name}»: такой формат не умею. Подойдут Word, Excel, PowerPoint, ODF, RTF, TXT, CSV.", name=f.name)
        src = job.tmp / f"doc{i}{ext}"
        f.path.rename(src)
        args = ["soffice", f"-env:UserInstallation=file://{job.tmp}/lo", "--headless", "--norestore", "--nolockcheck"]
        if ext in (".txt", ".csv"):  # без явной кодировки кириллица превращается в кашу
            code = _encoding(src)
            args.append(f"--infilter=Text (encoded):{code}" if ext == ".txt" else f"--infilter=CSV:44,34,{'76' if code == 'UTF8' else '35'}")
        args += ["--convert-to", "pdf", "--outdir", str(job.tmp / "pdf"), str(src)]
        p = subprocess.run(args, capture_output=True, text=True)
        made = job.tmp / "pdf" / f"doc{i}.pdf"
        if not made.exists():
            print(p.stdout[-800:], p.stderr[-800:], flush=True)
            raise UserError("«{name}» перевести в PDF не получилось. Возможно, файл повреждён или с паролем.", name=f.name)
        results.append((f, made))
    if len(results) == 1:
        f, made = results[0]
        return made.rename(job.out / f"{f.stem}.pdf")
    out = pymupdf.open()
    toc = []
    for f, made in results:
        toc.append([1, f.stem, out.page_count + 1])
        out.insert_pdf(pymupdf.open(made))
    out.set_toc(toc)
    job.note("Файлов: {n}, сшиты в один PDF по порядку", n=len(results))
    return save(out, job.out / f"{results[0][0].stem} + {len(results) - 1}.pdf")


def _encoding(path: Path) -> str:
    try:
        path.read_bytes().decode("utf-8")
        return "UTF8"
    except UnicodeDecodeError:
        return "MS_1251"


def images_to_pdf(job: Job) -> Path:
    """Картинки (и PDF вперемешку) по порядку в один PDF."""
    size = job.choice("size", ("a4", "fit"), "a4")
    margin = {"none": 0, "small": 20, "big": 45}[job.choice("margin", ("none", "small", "big"), "small")]
    out = pymupdf.open()
    for i, f in enumerate(job.files):
        if Path(f.name).suffix.lower() == ".pdf":
            out.insert_pdf(open_pdf(f))
            continue
        im = open_image(f)
        lossless = im.format == "PNG" or f.name.lower().endswith(".png")
        flat = flatten(im)
        flat.thumbnail((3500, 3500), Image.LANCZOS)
        ready = job.tmp / f"img{i}.{'png' if lossless else 'jpg'}"
        flat.save(ready, **({} if lossless else {"quality": 88}))
        w, h = flat.size
        if size == "fit":
            scale = 842 / max(w, h)
            page = out.new_page(width=w * scale + 2 * margin, height=h * scale + 2 * margin)
        else:
            page = out.new_page(width=A4[w > h], height=A4[w <= h])
        page.insert_image(page.rect + (margin, margin, -margin, -margin), filename=ready, keep_proportion=True)
    job.note("Страниц: {n}", n=out.page_count)
    return save(out, job.out / f"{job.files[0].stem}.pdf")


def to_svg(job: Job) -> Path:
    import vtracer

    f = job.one
    rgba = open_image(f).convert("RGBA")
    size = rgba.size
    kind = job.choice("kind", ("logo", "bw", "photo"), "logo")
    detail = job.integer("detail", 2, 1, 3)
    limit = {"logo": 1400, "bw": 2200, "photo": 1000}[kind]
    rgba.thumbnail((limit, limit), Image.LANCZOS)
    common = dict(mode="spline", filter_speckle={1: 10, 2: 5, 3: 2}[detail], path_precision=2,
                  corner_threshold=60, length_threshold=4.0, simplify=0.6)
    if kind == "photo":
        cfg = vtracer.Config(clustering="color-cluster", hierarchical="stacked", color_precision={1: 5, 2: 6, 3: 7}[detail],
                             layer_difference={1: 32, 2: 20, 3: 10}[detail], **common)
    elif kind == "logo":
        colors = job.integer("colors", 6, 2, 32)
        rgba, palette = flat_colors(rgba, colors, keep_thin=detail == 3)
        # Цвета уже сведены, поэтому трассировщику запрещаем делить их дальше.
        cfg = vtracer.Config(clustering="color-cluster", hierarchical="stacked", color_precision=8, layer_difference=0, **common)
    else:
        rgba, used = black_and_white(rgba, job.params.get("threshold"))
        job.note("Порог чёрного: {n}", n=used)
        cfg = vtracer.Config(clustering="bw", binary_threshold=128, **common | {"filter_speckle": {1: 6, 2: 2, 3: 1}[detail]})
    traced = vtracer.convert_pixels(rgba.tobytes(), *rgba.size, cfg)
    if kind == "logo":  # на стыках трассировщик смешивает цвета, возвращаем их к палитре
        traced = re.sub(r"#[0-9A-Fa-f]{6}", lambda m: nearest(m[0], palette), traced)
    svg = with_viewbox(traced, rgba.size, size)
    target = job.out / f"{f.stem}.svg"
    target.write_text(svg, encoding="utf-8")
    job.note("Контуров: {n}, размер {size}", n=svg.count("<path"), size=human_size(target.stat().st_size))
    if len(svg) > 3_000_000:
        job.note("Файл тяжёлый: для фотографий SVG почти всегда хуже PNG.")
    return target


def upscale(size: tuple[int, int], goal: int) -> float:
    """Мелкие картинки увеличиваем: контур выходит глаже."""
    return max(1.0, min(4.0, goal / max(size)))


def flat_colors(rgba: Image.Image, colors: int, keep_thin: bool) -> tuple[Image.Image, np.ndarray]:
    """Сводит картинку к нескольким ровным цветам с гладкими границами.

    Сначала каждый пиксель получает номер цвета, и только потом границы сглаживаются,
    для каждого цвета отдельно. Если сглаживать саму картинку, между цветами появляется кайма.
    """
    pixels = np.asarray(flatten(rgba)).astype(np.float32)
    opaque = np.asarray(rgba.getchannel("A")) >= 128
    palette = pick_palette(pixels[opaque], colors)
    distance = np.stack([((pixels - c) ** 2).sum(2) for c in palette])
    labels = distance.argmin(0).astype(np.uint8)
    blurred = distance.min(0) > (60**2 if keep_thin else 28**2)  # кромка: цвет на полпути между соседями
    clear = len(palette)
    labels[~opaque] = clear
    around = np.asarray(Image.fromarray(labels).filter(ImageFilter.ModeFilter(3)))
    labels = np.where(blurred & opaque, around, labels)
    k = upscale(rgba.size, 1000)
    size = (round(rgba.width * k), round(rgba.height * k))
    best, winner = np.zeros(size[::-1], np.uint8), np.zeros(size[::-1], np.uint8)
    for n in np.unique(labels):
        layer = Image.fromarray(((labels == n) * 255).astype(np.uint8)).resize(size, Image.BICUBIC)
        layer = np.asarray(layer.filter(ImageFilter.GaussianBlur(0.8 * k)))
        better = layer > best
        best[better], winner[better] = layer[better], n
    table = np.vstack([np.hstack([palette, np.full((len(palette), 1), 255, np.uint8)]), [[0, 0, 0, 0]]]).astype(np.uint8)
    return Image.fromarray(table[winner], "RGBA"), palette


def nearest(color: str, palette: np.ndarray) -> str:
    rgb = np.array([int(color[i:i + 2], 16) for i in (1, 3, 5)])
    return "#{:02x}{:02x}{:02x}".format(*palette[((palette.astype(int) - rgb) ** 2).sum(1).argmin()])


def pick_palette(pixels: np.ndarray, colors: int) -> np.ndarray:
    """Цвета, которые человек назвал бы разными: важны и площадь, и непохожесть на уже выбранные."""
    if not len(pixels):
        return np.zeros((1, 3), np.uint8)
    bins, back, count = np.unique((pixels // 8).astype(np.int32) @ [1024, 32, 1], return_inverse=True, return_counts=True)
    mean = np.stack([np.bincount(back.ravel(), pixels[:, i]) for i in range(3)], 1) / count[:, None]
    strong = count >= max(1, len(pixels) // 4000)
    if strong.any():
        mean, count = mean[strong], count[strong].astype(float)
    chosen = [mean[count.argmax()]]
    while len(chosen) < colors:
        gap = np.min([((mean - c) ** 2).sum(1) for c in chosen], axis=0)
        if gap.max() < 12**2:
            break  # все заметные цвета уже выбраны
        chosen.append(mean[(gap * count**0.5).argmax()])
    centers = np.array(chosen)
    for _ in range(6):
        near = ((mean[:, None] - centers) ** 2).sum(2).argmin(1)
        for i in range(len(centers)):
            if (near == i).any():
                centers[i] = np.average(mean[near == i], axis=0, weights=count[near == i])
    return centers.round().astype(np.uint8)


def black_and_white(rgba: Image.Image, threshold) -> tuple[Image.Image, int]:
    gray = flatten(rgba).convert("L")
    if not isinstance(threshold, int) or isinstance(threshold, bool):
        threshold = otsu(gray)
    threshold = max(5, min(250, threshold))
    k = upscale(gray.size, 1600)
    if k > 1:
        gray = gray.resize((round(gray.width * k), round(gray.height * k)), Image.BICUBIC)
    gray = gray.filter(ImageFilter.GaussianBlur(0.5 * k))
    return gray.point(lambda v: 0 if v <= threshold else 255).convert("RGBA"), threshold


def otsu(gray: Image.Image) -> int:
    """Порог, который лучше всего делит картинку на тёмное и светлое."""
    hist = np.array(gray.histogram(), float)
    weight = np.cumsum(hist)
    mean = np.cumsum(hist * np.arange(256))
    with np.errstate(divide="ignore", invalid="ignore"):
        spread = (mean[-1] * weight - mean * weight[-1]) ** 2 / (weight * (weight[-1] - weight))
    spread = np.nan_to_num(spread, posinf=0)
    top = np.flatnonzero(spread >= spread.max() - 1e-9)  # между двумя цветами порог любой: берём середину
    return int(top.mean())


def with_viewbox(svg: str, traced: tuple[int, int], original: tuple[int, int]) -> str:
    """Размер как у исходника плюс viewBox, иначе SVG не масштабируется в вёрстке."""
    head = f'<svg xmlns="http://www.w3.org/2000/svg" width="{original[0]}" height="{original[1]}" viewBox="0 0 {traced[0]} {traced[1]}">'
    return re.sub(r"<svg[^>]*>", head, svg, count=1)
