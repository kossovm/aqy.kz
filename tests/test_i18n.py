"""Перевод полный: каждая русская фраза, которую видит человек, есть в казахском словаре, и лишних там нет."""
import ast
import json
import re
from pathlib import Path

import pytest

from app import content, i18n, tools
from worker.kk import KK as WORKER

ROOT = Path(__file__).parents[1]
RUS = re.compile("[А-Яа-яЁёӘәҒғҚқҢңӨөҰұҮүҺһІі]")
UNITS = {"КБ", "МБ"}
SAME = {"Портфолио", "Терминал", "QR-код", "Формат", "Фон", "10 минут", "Маска: ", "Алматы (GMT+5)", "Калининград (GMT+2)"}  # в казахском пишутся так же


def python_phrases(path: Path) -> set[str]:
    """Строки кода, кроме описаний функций и того, что идёт в журнал."""
    tree, skip = ast.parse(path.read_text()), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            skip.add(node.value)
        if isinstance(node, ast.Call) and (ast.unparse(node.func).startswith("log.") or ast.unparse(node.func) == "print"):
            skip.update(ast.walk(node))
    return {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and n not in skip and isinstance(n.value, str) and RUS.search(n.value)}


def template_phrases() -> set[str]:
    found = set()
    for path in (ROOT / "app/templates").glob("*.html"):
        text = path.read_text()
        found |= set(re.findall(r'_\("([^"]+)"', text))
        bare = re.sub(r"\{\{.*?\}\}|\{%.*?%\}|\{#.*?#\}", "", text, flags=re.S)
        assert not RUS.search(bare), f"{path.name}: русский текст мимо перевода: {[x for x in bare.splitlines() if RUS.search(x)]}"
    return {x for x in found if RUS.search(x)}


def script_phrases() -> set[str]:
    found = set()
    for path in (ROOT / "app/static/js").glob("*.js"):
        if path.name == "kk.js":
            continue
        text = path.read_text()
        if path.name == "terminal.js":  # другие имена команд переводить не нужно: они работают на всех языках сразу
            text = re.sub(r'^(\s*(?:commands\.)?\w+(?::| =) )\[\[.*?\]', r"\1[", text, flags=re.M)
        for token in re.findall(r'"(?:\\.|[^"\\\n])*"|`(?:\\.|[^`\\])*`|//[^\n]*|/\*.*?\*/', text, re.S):
            words = re.sub(r"\$\{.*?\}", "", token[1:-1]).strip()
            if token[0] in '"`' and RUS.search(token) and words not in UNITS | {"ё"}:
                found.add(token[1:-1])
    return found


def script_dictionary() -> dict:
    text = (ROOT / "app/static/js/kk.js").read_text()
    return json.loads(text[text.index("{"):text.rindex("}") + 1])


def server_phrases() -> set[str]:
    code = set().union(*(python_phrases(ROOT / "app" / f) for f in ("main.py", "shortener.py", "security.py", "worker_client.py", "guard.py", "tools.py")))
    return template_phrases() | code - {"Қазақша", "Русский"}


def worker_phrases() -> set[str]:
    found = set().union(*(python_phrases(p) for p in (ROOT / "worker").glob("*.py") if p.name != "kk.py"))
    return {x for x in found if x.strip() not in UNITS}


@pytest.mark.parametrize("used,words", [(server_phrases, lambda: i18n.KK), (script_phrases, script_dictionary), (worker_phrases, lambda: WORKER)], ids=["сервер", "браузер", "обработчик"])
def test_every_phrase_is_translated(used, words):
    used, words = used(), words()
    assert used - words.keys() == set(), "нет перевода"
    assert words.keys() - used == set(), "перевод есть, а фразы уже нет"
    for ru, kk in words.items():
        assert sorted(re.findall(r"\{\w+\}", ru)) == sorted(re.findall(r"\{\w+\}", kk)), ru
        assert kk.strip() and (kk != ru or ru in SAME), f"не переведено: {ru}"
        assert ru[:1].isspace() == kk[:1].isspace() and ru[-1:].isspace() == kk[-1:].isspace(), ru


def shape(x):
    if isinstance(x, dict):
        return {k: shape(v) for k, v in x.items()}
    return [shape(v) for v in x] if isinstance(x, list) else bool(x)


def numbers(x) -> list[str]:
    """Числа без разрядов: перевод не должен ничего прибавить или потерять."""
    text = re.sub(r"(?<=\d)[,\s](?=\d{3}\b)", "", json.dumps(x, ensure_ascii=False).replace("\u00a0", " "))
    return sorted(re.findall(r"\d+", re.sub(r"https?://[^\"]+", "", text)))


def test_portfolio_is_the_same_in_three_languages():
    en, ru, kk = (content.PORTFOLIO[x] for x in ("en", "ru", "kk"))
    assert shape(en) == shape(ru) == shape(kk)
    assert numbers(ru) == numbers(kk)
    for part in ("work", "awards", "education", "leadership"):
        for a, b in zip(ru[part], kk[part]):
            assert numbers(a) == numbers(b), b
    assert [w["link"][1] for w in ru["work"]] == [w["link"][1] for w in kk["work"]]
    assert shape(content.PUBLIC["en"]) == shape(content.PUBLIC["ru"]) == shape(content.PUBLIC["kk"])
    assert all("{host}" in content.PUBLIC[x]["home"] for x in content.PUBLIC)


def test_live_projects_have_names_and_pictures():
    for page in content.PORTFOLIO.values():
        assert page["sites"].keys() == content.SITES.keys()
    for url, picture in content.SITES.values():
        assert url.startswith("https://") and (ROOT / "app/static/img/works" / picture).is_file()


def test_tool_translation_keeps_values():
    for spec in tools.PDF_TOOLS.values():
        done = i18n.tool("kk", spec)
        assert done["op"] == spec["op"] and done["title"] != spec["title"] and i18n.tool("ru", spec) == spec
        for a, b in zip(spec["fields"], done["fields"]):
            assert a["key"] == b["key"] and [v for v, _ in a.get("options", [])] == [v for v, _ in b.get("options", [])]


def test_phrase_with_values():
    say = i18n.Say("Адрес «{code}» уже занят.", code="{x}")
    assert say == "Адрес «{x}» уже занят." and "{x}" in i18n.tr("kk", say) and i18n.tr("en", say) == say
    assert i18n.tr("kk", "чего в словаре {нет}") == "чего в словаре {нет}"
