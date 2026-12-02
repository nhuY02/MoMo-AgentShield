#!/bin/sh
# One container, one command: prepare the database when allowed to, then serve.
set -eu
if [ -n "${AGENTSHIELD_MIGRATION_DATABASE_URL:-}" ]; then
    python -m app.core.migrate
    python -m fixtures.seed
fi
# The server itself never needs the owner's connection string.
unset AGENTSHIELD_MIGRATION_DATABASE_URL
exec uvicorn app.api.main:app --host 0.0.0.0 --port "${PORT:-8000}" --no-proxy-headers
