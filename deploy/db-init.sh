#!/bin/sh
# Выполняется один раз, на пустой базе: отдельный пользователь и отдельная база для Shlink.
set -e
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v pass="$SHLINK_DB_PASSWORD" <<'SQL'
CREATE ROLE shlink LOGIN PASSWORD :'pass';
CREATE DATABASE shlink OWNER shlink;
REVOKE CONNECT ON DATABASE aqy FROM PUBLIC;
SQL
