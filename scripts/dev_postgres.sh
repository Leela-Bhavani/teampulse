#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Fallback PostgreSQL bootstrap for sandboxes without Docker.
# Downloads the Debian postgresql-17 package, extracts it under /tmp and runs an
# embedded cluster on port 5433. The documented path is `docker compose up -d db`.
# ---------------------------------------------------------------------------
set -euo pipefail

PG_PORT="${PG_PORT:-5433}"
PGBIN=/tmp/pgroot/usr/lib/postgresql/17/bin
PGDATA=/tmp/pgdata
SHARE=/tmp/pgroot/usr/share/postgresql/17

if [ ! -x "$PGBIN/postgres" ]; then
  echo "→ downloading PostgreSQL 17 binaries"
  mkdir -p /tmp/deb && cd /tmp/deb
  curl -sS -O https://deb.debian.org/debian/pool/main/p/postgresql-17/postgresql-17_17.12-0+deb13u1_amd64.deb
  mkdir -p /tmp/pgroot
  dpkg-deb -x postgresql-17_17.12-0+deb13u1_amd64.deb /tmp/pgroot
fi

if [ ! -d "$PGDATA/base" ]; then
  echo "→ initialising cluster in $PGDATA"
  mkdir -p "$PGDATA"
  "$PGBIN/initdb" -D "$PGDATA" -L "$SHARE" -U postgres --auth=trust -E UTF8 --locale=C.UTF-8 >/dev/null
fi

if "$PGBIN/pg_ctl" -D "$PGDATA" status >/dev/null 2>&1; then
  echo "✓ PostgreSQL already running on port $PG_PORT"
else
  "$PGBIN/pg_ctl" -D "$PGDATA" -l /tmp/pg.log -o "-p $PG_PORT -k /tmp" start >/dev/null
  sleep 2
  echo "✓ PostgreSQL started on port $PG_PORT"
fi

"$PGBIN/psql" -h /tmp -p "$PG_PORT" -U postgres -tc "SELECT 1 FROM pg_database WHERE datname='teampulse'" | grep -q 1 \
  || "$PGBIN/psql" -h /tmp -p "$PG_PORT" -U postgres -c "CREATE DATABASE teampulse" >/dev/null
"$PGBIN/psql" -h /tmp -p "$PG_PORT" -U postgres -tc "SELECT 1 FROM pg_database WHERE datname='teampulse_test'" | grep -q 1 \
  || "$PGBIN/psql" -h /tmp -p "$PG_PORT" -U postgres -c "CREATE DATABASE teampulse_test" >/dev/null
echo "✓ databases ready (teampulse, teampulse_test)"
