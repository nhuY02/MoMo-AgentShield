#!/bin/sh
set -eu
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    --set=ON_ERROR_STOP=1 --set=app_password="$AGENTSHIELD_APP_DB_PASSWORD" <<'SQL'
CREATE ROLE agentshield_runtime NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE agentshield_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'app_password';
GRANT agentshield_runtime TO agentshield_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
SQL
