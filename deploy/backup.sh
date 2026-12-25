#!/usr/bin/env bash
# Копии обеих баз в backups/, хранятся последние 14 дней. В cron: 17 3 * * * /srv/aqy.kz/deploy/backup.sh
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p backups
now=$(date +%F-%H%M%S)
for db in shlink aqy; do
  file="backups/$db-$now.sql.gz"
  [ ! -e "$file" ] || { echo "Копия $file уже есть, не затираю."; exit 1; }
  docker compose exec -T db pg_dump -U aqy "$db" | gzip > "$file.part"
  mv "$file.part" "$file"
  find backups -name "$db-*.sql.gz" -type f | sort -r | tail -n +15 | while read -r old; do unlink "$old"; done
  echo "$file"
done
