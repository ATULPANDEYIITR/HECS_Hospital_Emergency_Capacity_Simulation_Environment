#!/bin/sh
set -eu

: "${HECS_DB_APP_USER:?HECS_DB_APP_USER must be set}"
: "${HECS_DB_APP_PASSWORD:?HECS_DB_APP_PASSWORD must be set}"

# PostgreSQL's POSTGRES_USER remains the database bootstrap administrator.
# The application connects with a distinct, non-superuser role.
psql \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set=ON_ERROR_STOP=1 \
  --set=app_user="$HECS_DB_APP_USER" \
  --set=app_password="$HECS_DB_APP_PASSWORD" \
  --set=app_db="$POSTGRES_DB" <<'SQL'
CREATE ROLE :"app_user" LOGIN PASSWORD :'app_password';
GRANT CONNECT ON DATABASE :"app_db" TO :"app_user";
GRANT USAGE, CREATE ON SCHEMA public TO :"app_user";
SQL
