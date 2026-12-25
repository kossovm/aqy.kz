import os
from dataclasses import dataclass
from urllib.parse import urlsplit


def flag(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    database_url: str = os.environ.get("DATABASE_URL", "postgresql://aqy@127.0.0.1/aqy")
    public_url: str = os.environ.get("PUBLIC_URL", "https://aqy.kz").rstrip("/")
    password_hash: str = os.environ.get("ADMIN_PASSWORD_HASH", "")
    shlink_url: str = os.environ.get("SHLINK_URL", "http://shlink:8080")
    shlink_api_key: str = os.environ.get("SHLINK_API_KEY", "")
    # Куда отправлять с неизвестных адресов: при https://пример.kz/ адрес /abc уйдёт на https://пример.kz/abc. Пусто: никуда.
    fallback_url: str = os.environ.get("FALLBACK_URL", "").rstrip("/")
    fallback_seconds: int = int(os.environ.get("FALLBACK_SECONDS", "1"))
    # Ссылка на исходный код: лицензия AGPL требует показывать её посетителям.
    source_url: str = os.environ.get("SOURCE_URL", "")
    # Ссылки, которые сайт заводит сам при первом запуске: "m=https://… meet=https://…"
    seed_links: str = os.environ.get("SEED_LINKS", "")
    # DNS, который не отвечает за вредоносные домены. Пусто: не проверять.
    domain_check_url: str = os.environ.get("DOMAIN_CHECK_URL", "https://security.cloudflare-dns.com/dns-query")
    worker_socket: str = os.environ.get("WORKER_SOCKET", "/run/aqy/worker.sock")
    work_mb: int = int(os.environ.get("WORK_MB", "450"))  # рабочая папка обработчика, как в docker-compose.yml
    max_upload_mb: int = int(os.environ.get("MAX_UPLOAD_MB", "100"))
    # За Caddy адрес посетителя берём из X-Forwarded-For. Без прокси выключить, иначе его можно подделать.
    trust_proxy: bool = flag("TRUST_PROXY", "1")
    secure_cookie: bool = flag("COOKIE_SECURE", "1")

    @property
    def origin(self) -> str:
        u = urlsplit(self.public_url)
        return f"{u.scheme}://{u.netloc}"

    @property
    def host(self) -> str:
        return urlsplit(self.public_url).netloc


settings = Settings()
