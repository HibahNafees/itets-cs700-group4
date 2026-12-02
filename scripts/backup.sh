#!/usr/bin/env bash
# Back up an ITETS database to a gzipped SQL dump (schema, data and the append-only triggers).
#
#   scripts/backup.sh                       # DB_NAME (demo) -> backups/itets-<UTC time>.sql.gz
#   scripts/backup.sh itets_test out.sql.gz # any database the admin user can read, to a chosen file
#
# Restore into an EMPTY database:  gunzip -c FILE | mysql ... <database>
set -euo pipefail
. "$(dirname "$0")/_db_env.sh"

DB="${1:-$DB_NAME}"
OUT="${2:-$ROOT/backups/${DB}-$(date -u +%Y%m%dT%H%M%SZ).sql.gz}"
mkdir -p "$(dirname "$OUT")"

# --single-transaction: consistent InnoDB snapshot without locking writers.
# No --databases: the dump has no CREATE DATABASE/USE, so it can be restored under any name.
mydump --single-transaction --triggers --routines --no-tablespaces --set-gtid-purged=OFF \
       --hex-blob --default-character-set=utf8mb4 "$DB" | gzip -9 > "$OUT"

echo "Backup of '$DB' written to $OUT"
echo "  size:   $(stat -c %s "$OUT") bytes"
echo "  sha256: $(sha256sum "$OUT" | cut -d' ' -f1)"
