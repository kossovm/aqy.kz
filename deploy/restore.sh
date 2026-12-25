#!/usr/bin/env bash
# Возвращает ссылки из копии: bash deploy/restore.sh backups/shlink-ДАТА.sql.gz backups/aqy-ДАТА.sql.gz
# То, что сейчас в базах, заменяется. Перед этим сама делает свежую копию.
set -euo pipefail
[ $# -ge 1 ] || { grep '^# ' "$0" | cut -c3-; exit 1; }
# Работаем со своей копией файлов: страховочный backup.sh ниже может убрать старые из папки.
safe=$(mktemp -d); trap 'find "$safe" -type f -delete; rmdir "$safe"' EXIT
for f in "$@"; do gunzip -t "$f"; cp "$f" "$safe/"; done
files=("$safe"/*.sql.gz)
cd "$(dirname "$0")/.."
read -rp "Заменить базы содержимым этих копий? Напиши да: " ok; [ "$ok" = "да" ] || exit 1
bash deploy/backup.sh
docker compose stop aqysite shlink
for f in "${files[@]}"; do
  db=$(basename "$f" | cut -d- -f1)
  case "$db" in shlink) owner=shlink ;; aqy) owner=aqy ;; *) echo "Не понял, чья это копия: $f"; exit 1 ;; esac
  docker compose exec -T db psql -q -v ON_ERROR_STOP=1 -U aqy -d postgres -c "ALTER DATABASE $db RENAME TO ${db}_old_$(date +%s)" -c "CREATE DATABASE $db OWNER $owner"
  gunzip -c "$f" | docker compose exec -T db psql -q -v ON_ERROR_STOP=1 -U aqy -d "$db" >/dev/null
  echo "Вернул $db"
done
docker compose up -d
echo "Готово. Прежние базы остались рядом с именами …_old_…"
