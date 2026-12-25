#!/usr/bin/env bash
# Первый запуск: создаёт .env со случайными ключами и спрашивает пароль для входа.
# Повторный запуск ключи не трогает, только меняет пароль.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
[ -f .env ] || { cp .env.example .env; echo "Создал .env"; }
for key in DB_PASSWORD SHLINK_DB_PASSWORD SHLINK_API_KEY; do
  grep -q "^$key=." .env || { sed -i "/^$key=/d" .env; echo "$key=$(openssl rand -hex 24)" >> .env; }
done

docker build -q -t aqy-app ./app >/dev/null
read -rsp "Пароль для входа на сайт (не короче 10 знаков): " one; echo
read -rsp "Ещё раз: " two; echo
[ "$one" = "$two" ] || { echo "Пароли не совпали."; exit 1; }
hash=$(printf '%s\n' "$one" | docker run --rm -i --network none aqy-app python -m app.cli hash)
sed -i "s/^ADMIN_PASSWORD_HASH=.*/ADMIN_PASSWORD_HASH=$hash/" .env
echo "Готово. Запуск: docker compose up -d --build"
