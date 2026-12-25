# Как выложить на сервер

Нужны Docker с Compose, около 5 ГБ на диске и 2 ГБ свободной памяти. Больше сайт не возьмёт: лимиты стоят на каждом контейнере. База своя, в контейнере: к другим проектам на сервере сайт не подключается.

## 1. Проверить место

```
free -h && df -h / && docker compose version && ss -ltnp | grep 8090
```

Если порт 8090 занят, поменяй `PORT` в `.env` на шаге 2 и в блоке Caddy на шаге 3.

## 2. Запустить

```
git clone https://github.com/kossovm/aqy.kz /srv/aqy.kz && cd /srv/aqy.kz
bash deploy/setup.sh            # спросит пароль для входа, ключи и .env создаст сам
docker compose up -d --build --wait    # первая сборка долгая: ставится LibreOffice
curl -s http://127.0.0.1:8090/health
```

Последняя команда должна ответить `{"ok":true}`.

## 3. Подключить домен

1. Направь A-запись домена (и `www`) на адрес сервера. Записи почты (MX, `mail`) не трогай.
2. Поменяй домен в `.env` (`PUBLIC_URL`) и в `deploy/Caddyfile`, добавь этот блок в свой Caddyfile. Если Caddy стоит прямо на сервере, замени в блоке `aqysite:8000` на `127.0.0.1:8090`.
3. Проверь и перечитай: `caddy validate --config /etc/caddy/Caddyfile && systemctl reload caddy`

**Если Caddy сам работает в Docker,** подключи `aqysite` к его сети. Создай `docker-compose.override.yml`:

```yaml
services:
  aqysite:
    networks: [proxy]
networks:
  proxy: { name: ИМЯ_СЕТИ_CADDY, external: true }
```

Адрес `aqysite:8000` в `deploy/Caddyfile` рассчитан на этот случай.

4. Примени новый `.env` и сеть: `docker compose up -d`. Без этого вход и все формы будут отвечать ошибкой 403.

## 4. Проверить

- Открой https://ТВОЙ_ДОМЕН: должна открыться главная.
- Сократи ссылку и открой её с телефона. Войди на `/admin`: ссылка должна быть в списке.
- Сшей два PDF.
- `docker stats --no-stream` покажет, сколько памяти занято.

## Потом

| Что | Как |
|---|---|
| Сменить пароль | `bash deploy/setup.sh && docker compose up -d` |
| Обновить код | `git pull && docker compose up -d --build` |
| Копия обеих баз каждую ночь | в cron: `17 3 * * * /srv/aqy.kz/deploy/backup.sh`. Обязательно: там постоянные ссылки. Храни рядом и копию `.env`: без `SHLINK_API_KEY` из него восстановленная база не примет сайт |
| Вернуть из копии (на новом сервере сначала верни в `.env` старый `SHLINK_API_KEY`) | `bash deploy/restore.sh backups/shlink-ДАТА.sql.gz backups/aqy-ДАТА.sql.gz` |
| Журнал | `docker compose logs -f --tail 100` |
| Остановить | `docker compose down`, база останется в томе |

Не запускай `docker compose down -v`: ключ `-v` удалит базу вместе с постоянными ссылками.
