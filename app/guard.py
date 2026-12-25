"""Что гостю нельзя сократить без пароля владельца: чужие сокращатели и подозрительные ссылки.

Мошенники прячут плохой адрес за цепочкой сокращателей, и тогда браузеры помечают опасным весь наш домен.
Проверка не идеальна и не должна быть: сомнительное просто ждёт владельца.
"""
import asyncio
import ipaddress
import logging
import re
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .config import settings
from .shortener import RESERVED, as_url

log = logging.getLogger("aqy")
MESSAGE = "Сорри, а тут нужен пароль админа"

# Короткие адреса самих сервисов: ведут только на своё, спрятать за ними чужое нельзя.
OFFICIAL = set("""
    youtu.be t.me telegram.me wa.me forms.gle g.co g.page maps.app.goo.gl photos.app.goo.gl apple.co apple.news discord.gg
    instagr.am ig.me fb.me m.me redd.it spoti.fi spotify.link pin.it amzn.to amzn.eu a.co ebay.to aka.ms msft.it github.co
    adobe.ly flic.kr wp.me purdue.university man.ac.uk nus.edu go.nasa.gov go.osu.edu go.vic.gov.au on.ny.gov on.nyc.gov
""".split())
FRIENDS = {"b2a.kz"}
EXTRA = {"goo.su", "qps.ru", "clc.to", "short.gy", "page.link", "shorturl.at", "to.click", "tiny.cc", "u.to"}
SHORTENERS = {x for x in (Path(__file__).parent / "data/shorteners.txt").read_text().split("\n") if x and x[0] != "#"} | EXTRA

# Чужое имя в адресе, который этому имени не принадлежит: kaspi-podarok.xyz
BRANDS = {
    "kaspi": ["kaspi.kz"], "halykbank": ["halykbank.kz"], "homebank": ["homebank.kz"], "egov": ["gov.kz", "egov.kz"],
    "telegram": ["telegram.org", "telegram.me", "telegram.dog"], "whatsapp": ["whatsapp.com", "whatsapp.net"],
    "paypal": ["paypal.com", "paypal.me"], "steamcommunity": ["steamcommunity.com"], "binance": ["binance.com"],
}
PROGRAMS = re.compile(r"\.(exe|msi|scr|pif|bat|cmd|ps1|vbs|hta|lnk|jar|apk|reg)$", re.I)
# Длины ограничены и начало только на границе слова: иначе на длинном тексте выражение зависает.
IN_TEXT = re.compile(r"https?://[^\s<>\"']{1,3000}|(?<![\w.@-])(?:[\w-]{1,63}\.){1,6}[^\W\d_]{2,24}(?![\w-])(?:/[^\s<>\"']{0,3000})?", re.I)

client = httpx.AsyncClient(timeout=2.5)
HOST = re.compile(r"[a-z0-9_-]+(\.[a-z0-9_-]+)*\.[a-z][a-z0-9-]+")  # последняя часть не число: 0x7f.1 браузер поймёт как IP


def host_of(url: str) -> str:
    return (urlsplit(url).hostname or "").rstrip(".")  # «bit.ly.» открывается так же, как «bit.ly»


def belongs(host: str, domains) -> bool:
    parts = host.split(".")
    return any(".".join(parts[i:]) in domains for i in range(len(parts)))


def is_shortener(host: str) -> bool:
    if belongs(host, OFFICIAL) or belongs(host, FRIENDS):
        return False
    if host in SHORTENERS or host.removeprefix("www.") in SHORTENERS:
        return True
    return ".".join(host.split(".")[-2:]) in SHORTENERS  # имя.short.gy, но не всё подряд в чужой зоне из трёх частей


def is_local(host: str) -> bool:
    """localhost и домашние адреса: в тексте это обычно кусок настройки, а не приманка."""
    try:
        return not ipaddress.ip_address(host).is_global
    except ValueError:
        return "." not in host


def is_suspicious(url: str) -> bool:
    u, host = urlsplit(url), host_of(url)
    if "@" in u.netloc or (u.port or 443) not in (80, 443, 8080, 8443):
        return True
    # IP, localhost и хитрости вроде «bit.ly\x» и «bit%2ely», которые браузер прочтёт не так, как мы
    if not HOST.fullmatch(host) or PROGRAMS.search(u.path):
        return True
    for label in host.split("."):  # латиница вперемешку с кириллицей: «kаspi» с русской «а»
        if label.startswith("xn--"):
            try:
                name = label.encode().decode("idna")
            except UnicodeError:
                return True
            if re.search(r"[a-z]", name) and re.search(r"[\u0370-\u052f]", name):
                return True
    return any(word in host and not belongs(host, own) for word, own in BRANDS.items())


def leads_to_ourselves(url: str) -> bool:
    """Ссылка на чужую короткую ссылку здесь же: цепочка или петля. Обычные страницы сайта можно."""
    u = urlsplit(url)
    return host_of(url).removeprefix("www.") == settings.host.split(":")[0] and u.path.strip("/").split("/")[0].lower() not in RESERVED | {""}


async def is_malware(host: str) -> bool:
    """Спрашиваем DNS, который не отвечает за известные вредоносные домены. Уходит только имя домена. Не ответил: пропускаем."""
    if not settings.domain_check_url:
        return False
    try:
        r = await client.get(settings.domain_check_url, params={"name": host, "type": "A"}, headers={"accept": "application/dns-json"})
        return any(a.get("data") == "0.0.0.0" for a in r.json().get("Answer", []))
    except (httpx.HTTPError, ValueError, AttributeError) as e:
        log.warning("проверка домена не ответила: %r", e)
        return False


async def verdict(content: str) -> str | None:
    """None: можно. «shortener» или «suspicious»: только с паролем владельца."""
    url = as_url(content)
    if url:
        links = [url]
    else:  # в тексте смотрим все ссылки: иначе запрет обходится одним лишним словом
        links, seen = [], set()
        for m in IN_TEXT.finditer(content):
            found = m[0].rstrip(".,;:!?)»")
            full = as_url(found)
            host = full and host_of(full)
            # Слова вроде «отчёт.docx» тоже похожи на домен. Без http:// ловим только сокращатели.
            if not full or is_local(host) or (not found.lower().startswith("http") and not is_shortener(host)) or full in seen:
                continue
            seen.add(full)
            links.append(full)
            if len(links) > 200:
                return "suspicious"
    if any(is_suspicious(x) for x in links):
        return "suspicious"
    if any(is_shortener(host_of(x)) or leads_to_ourselves(x) for x in links):
        return "shortener"
    hosts = list(dict.fromkeys(host_of(x) for x in links))[:8]
    if any(await asyncio.gather(*(is_malware(h) for h in hosts))):
        return "suspicious"
    return None
