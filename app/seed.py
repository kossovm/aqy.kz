"""Ссылки из SEED_LINKS, которые сайт заводит сам. Каждую один раз: удалишь или поменяешь её в /admin, обратно она не вернётся."""
import logging

log = logging.getLogger("aqy")


def parse(text: str) -> dict[str, str]:
    """«m=https://a.kz meet=https://b.kz» → {"m": "https://a.kz", "meet": "https://b.kz"}"""
    from .shortener import CUSTOM, RESERVED, as_url

    links = {}
    for item in text.split():
        code, _, target = item.partition("=")
        if code in RESERVED:
            log.warning("SEED_LINKS: адрес «%s» нужен самому сайту, ссылка не создана", code)
        elif CUSTOM.fullmatch(code) and (url := as_url(target)):
            links[code] = url
        else:
            log.warning("SEED_LINKS: не понял «%s»", item)
    return links
