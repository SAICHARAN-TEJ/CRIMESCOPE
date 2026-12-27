#!/bin/bash
# CrimeScope API container entrypoint (master plan §24).
#
# Role selection:
#   - services that pass a custom command (celery worker/beat) run that
#     directly — they must NOT run the API's DB init or uvicorn.
#   - the API role runs the idempotent DB bootstrap, then execs uvicorn.
#
# DB bootstrap sequence:
#   1. Wait for Postgres (30 x 1s TCP probe against DATABASE_URL host:port)
#   2. Legacy-schema check: a pre-alembic database is stamped with the first revision
#      so step 3 adds only what is missing instead of crashing on existing tables
#   3. `alembic upgrade head` (idempotent)
#   4. `python -m app.db.init_db` (idempotent seed: admin user)
#   5. exec uvicorn (PID 1, clean signal handling)

set -euo pipefail

if [ "$#" -gt 0 ] && [ "$1" != migrate ]; then
    # e.g. "celery -A celery_config worker ..." — worker role containers
    exec "$@"
fi

start_api() {
    echo "[entrypoint] Starting uvicorn..."
    # Only the proxy on the private container network may state the visitor's address.
    exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers "${UVICORN_WORKERS:-2}" \
        --proxy-headers --forwarded-allow-ips "${TRUSTED_PROXIES:-172.16.0.0/12,192.168.0.0/16,10.0.0.0/8}" \
        --ws-max-size 8192 --no-server-header --timeout-graceful-shutdown 20
}

# With a separate "migrate" container the API never sees the owner's password.
if [ "$#" -eq 0 ] && [ "${MIGRATIONS:-here}" = elsewhere ]; then
    start_api
fi

# ── 1. Wait for Postgres (30 x 1s) ────────────────────────────────────
postgres_ready() {
    python -c "
import os, re, socket, sys
url = os.environ.get('DATABASE_URL', '')
m = re.search(r'@([^:/]+):(\d+)', url)
host, port = (m.groups() if m else ('localhost', '5432'))
try:
    s = socket.create_connection((host, int(port)), timeout=2)
    s.close()
except OSError:
    sys.exit(1)
"
}

i=1
until postgres_ready; do
    if [ "$i" -gt 30 ]; then
        echo "[entrypoint] FATAL: Postgres not reachable after 30s" >&2
        exit 1
    fi
    echo "[entrypoint] Waiting for Postgres ($i/30)..."
    i=$((i + 1))
    sleep 1
done
echo "[entrypoint] Postgres reachable"

# ── 2. Legacy-schema check → stamp the first revision ────────────────────────
schema_state="$(python -c "
import asyncio, os
import asyncpg


async def main():
    url = os.environ['DATABASE_URL'].replace('postgresql+asyncpg://', 'postgresql://')
    conn = await asyncpg.connect(url)
    try:
        has_alembic = await conn.fetchval(
            'SELECT EXISTS (SELECT 1 FROM information_schema.tables '
            \"WHERE table_schema = 'public' AND table_name = 'alembic_version')\"
        )
        if has_alembic:
            print('managed')
            return
        has_legacy = await conn.fetchval(
            'SELECT EXISTS (SELECT 1 FROM information_schema.tables '
            \"WHERE table_schema = 'public' AND table_name = 'jobs')\"
        )
        print('legacy' if has_legacy else 'empty')
    finally:
        await conn.close()


asyncio.run(main())
" 2>/dev/null || echo "unknown")"

case "$schema_state" in
    legacy)
        echo "[entrypoint] Legacy (pre-alembic) schema detected — stamping baseline"
        alembic stamp 62c648a20dd0
        ;;
    managed|empty)
        echo "[entrypoint] Schema state: $schema_state"
        ;;
    *)
        echo "[entrypoint] WARNING: could not inspect schema state ('$schema_state'); attempting migration anyway" >&2
        ;;
esac

# ── 3. Apply migrations (idempotent) ───────────────────────────────────
alembic upgrade head

# ── 4. Idempotent seed (admin user, indexes) ────────────────────────────
python -m app.db.init_db

# ── 5. Limit the app's own account, or start the API ─────────────────────────
if [ "${1:-}" = migrate ]; then
    [ -z "${APP_DATABASE_URL:-}" ] || python -m app.db.grant
    exit 0
fi
start_api
