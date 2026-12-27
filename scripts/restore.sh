#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Database restore from a pg_dump custom-format archive.
#
#   TARGET_DATABASE_URL=postgresql://user:pass@host:5432/teampulse_restore \
#     ./scripts/restore.sh ./backups/teampulse-20260101T000000Z.dump
#
# The target database must exist. Use --clean to drop objects first (DESTRUCTIVE).
# ---------------------------------------------------------------------------
set -euo pipefail

DUMP="${1:?usage: restore.sh <dump-file> [--clean]}"
CLEAN_FLAG="${2:-}"
: "${TARGET_DATABASE_URL:?TARGET_DATABASE_URL must be set}"
PG_URL="${TARGET_DATABASE_URL/postgresql+psycopg/postgresql}"

[ -f "$DUMP" ] || { echo "✗ dump not found: $DUMP" >&2; exit 1; }

if [ -f "${DUMP}.sha256" ]; then
  echo "→ verifying checksum"
  ( cd "$(dirname "$DUMP")" && sha256sum -c "$(basename "$DUMP").sha256" )
fi

echo "→ restoring ${DUMP} into target database"
pg_restore \
  --dbname="$PG_URL" \
  --no-owner --no-privileges --exit-on-error --single-transaction \
  ${CLEAN_FLAG:+--clean --if-exists} \
  "$DUMP" 2>&1 | tail -20

echo "✓ restore complete"
echo "→ verify schema version:  psql \"$PG_URL\" -c 'SELECT version_num FROM alembic_version;'"
