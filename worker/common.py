"""Общее для всех операций: ошибки, описание задания, разбор диапазонов страниц."""
import re
from dataclasses import dataclass, field
from pathlib import Path

from .kk import KK


def tr(lang: str, text: str, **kw) -> str:
    return (KK.get(text, text) if lang == "kk" else text).format(**kw)


class UserError(Exception):
    """Ошибка для человека. Шаблон и подстановки хранит отдельно, чтобы её можно было перевести."""

    def __init__(self, text: str, **kw):
        super().__init__(text)
        self.text, self.kw = text, kw


@dataclass
class InFile:
    path: Path
    name: str  # имя, с которым файл прислали

    @property
    def stem(self) -> str:
        return Path(self.name).stem or "file"


@dataclass
class Job:
    files: list[InFile]
    params: dict
    out: Path
    tmp: Path
    lang: str = "ru"
    notes: list[str] = field(default_factory=list)

    def note(self, text: str, **kw) -> None:
        self.notes.append(tr(self.lang, text, **kw))

    def result(self, stem: str, label: str, ext: str, **kw) -> Path:
        """Имя готового файла: «отчёт - сжатый.pdf»."""
        return self.out / f"{stem} - {tr(self.lang, label, **kw)}.{ext}"

    @property
    def one(self) -> InFile:
        if len(self.files) != 1:
            raise UserError("Здесь нужен ровно один файл.")
        return self.files[0]

    def text(self, key: str, default: str = "", limit: int = 200) -> str:
        return str(self.params.get(key, default) or default)[:limit]

    def choice(self, key: str, options: tuple, default):
        value = self.params.get(key, default)
        return value if value in options else default

    def integer(self, key: str, default: int, low: int, high: int) -> int:
        try:
            value = int(self.params.get(key, default))
        except (TypeError, ValueError):
            return default
        return max(low, min(high, value))


def parse_ranges(text: str, total: int) -> list[list[int]]:
    """«1-3, 5, 8-» → [[0,1,2],[4],[7,…]]. Номера страниц с единицы, результат с нуля."""
    groups = []
    for part in re.split(r"[,;\s]+", re.sub(r"\s*[-–—]\s*", "-", text.strip())):
        if not part:
            continue
        m = re.fullmatch(r"(\d*)(-?)(\d*)", part)
        if not m or not (m[1] or m[3]):
            raise UserError("Не понял диапазон «{part}». Пример: 1-3, 5, 8-10.", part=part)
        if m[2]:
            start = int(m[1]) if m[1] else 1
            end = int(m[3]) if m[3] else total
        else:
            start = end = int(m[1])
        if start < 1 or end > total or start > end:
            raise UserError("Диапазон «{part}» не подходит: в файле страниц: {n}.", part=part, n=total)
        groups.append(list(range(start - 1, end)))
    if not groups:
        raise UserError("Укажи страницы, например: 1-3, 5, 8-10.")
    return groups


def human_size(size: int) -> str:
    if size < 1024 * 1024:
        return f"{max(1, round(size / 1024))} КБ"
    return f"{size / 1024 / 1024:.1f} МБ".replace(".", ",")
