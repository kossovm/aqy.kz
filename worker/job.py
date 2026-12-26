"""Одно задание в отдельном процессе: python -m worker.job ОПЕРАЦИЯ ПАПКА.

Чужой файл открывается только здесь. Если библиотека упадёт или съест память,
умрёт этот процесс, а сервер останется жив.
"""
import importlib
import json
import sys
import traceback
from pathlib import Path

from .common import InFile, Job, UserError, tr

OPS = {
    "merge": "ops_pdf:merge", "split": "ops_pdf:split", "pages": "ops_pdf:pages",
    "compress": "ops_pdf:compress", "ocr": "ops_pdf:ocr", "text": "ops_pdf:text",
    "word": "ops_pdf:to_word", "images": "ops_pdf:to_images", "numbers": "ops_pdf:numbers",
    "watermark": "ops_pdf:watermark", "protect": "ops_pdf:protect", "unlock": "ops_pdf:unlock",
    "preview": "ops_pdf:preview",
    "office": "ops_files:office_to_pdf", "topdf": "ops_files:images_to_pdf", "svg": "ops_files:to_svg",
}


def main() -> None:
    op, root = sys.argv[1], Path(sys.argv[2])
    spec = json.loads((root / "job.json").read_text())
    lang = spec["lang"]
    job = Job(
        files=[InFile(root / "in" / x["path"], x["name"]) for x in spec["files"]],
        params=spec["params"], out=root / "out", tmp=root / "tmp", lang=lang,
    )
    try:
        module, func = OPS[op].split(":")
        target = getattr(importlib.import_module(f"worker.{module}"), func)(job)
        result = {"file": target.name, "notes": job.notes}
    except UserError as e:
        result = {"error": tr(lang, e.text, **e.kw)}
    except MemoryError:
        result = {"error": tr(lang, "Файл слишком тяжёлый для этого сервера.")}
    except Exception:
        traceback.print_exc()
        result = {"error": tr(lang, "Не получилось обработать файл. Возможно, он повреждён.")}
    (root / "result.json").write_text(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
