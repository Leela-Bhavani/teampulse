#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Database backup: compressed custom-format pg_dump with retention + checksum.
#
#   DATABASE_URL=postgresql://user:pass@host:5432/teampulse ./scripts/backup.sh
#   BACKUP_DIR=/backups RETAIN_DAYS=14 ./scripts/backup.sh
#
# Exit codes: 0 ok, 1 usage/dump error.
# ---------------------------------------------------------------------------
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
RETAIN_DAYS="${RETAIN_DAYS:-14}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
FILE="${BACKUP_DIR}/teampulse-${STAMP}.dump"

: "${DATABASE_URL:?DATABASE_URL must be set (postgresql://user:pass@host:port/db)}"
# pg_dump does not understand the SQLAlchemy "+psycopg" driver suffix
PG_URL="${DATABASE_URL/postgresql+psycopg/postgresql}"

mkdir -p "$BACKUP_DIR"

echo "→ dumping database to ${FILE}"
pg_dump --format=custom --compress=9 --no-owner --no-privileges --file="$FILE" "$PG_URL"

SIZE="$(du -h "$FILE" | cut -f1)"
( cd "$BACKUP_DIR" && sha256sum "$(basename "$FILE")" > "$(basename "$FILE").sha256" )
echo "✓ backup complete (${SIZE})"

# --- retention -------------------------------------------------------------
find "$BACKUP_DIR" -name 'teampulse-*.dump' -type f -mtime "+${RETAIN_DAYS}" -print -delete \
  | sed 's/^/  removed expired backup: /' || true

echo "→ to restore:  ./scripts/restore.sh ${FILE}"
