#!/usr/bin/env bash
# TC-25 (NFR-07): prove a backup can be restored.
#
#   scripts/restore_test.sh [SOURCE_DB] [TARGET_DB]     (defaults: TEST_DB_NAME, itets_restore)
#
#  1. dump SOURCE_DB with scripts/backup.sh
#  2. record row count + CHECKSUM TABLE for every table at dump time
#  3. add records to SOURCE_DB (so the source no longer equals the dump)
#  4. drop and re-create TARGET_DB (empty), restore the dump into it
#  5. compare TARGET_DB's counts and checksums with step 2 (they must match exactly)
# The last line is "RESULT {json}" with the timings, for the test report.
set -euo pipefail
. "$(dirname "$0")/_db_env.sh"

SRC="${1:-$TEST_DB_NAME}"
DST="${2:-itets_restore}"
if [[ "$DST" == "$DB_NAME" || "$DST" == "$SRC" ]]; then
  echo "Refusing: target '$DST' must not be the demo database or the source." >&2; exit 2
fi
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
DUMP="$WORK/dump.sql.gz"
now() { date +%s.%N; }
secs() { awk -v a="$1" -v b="$2" 'BEGIN { printf "%.3f", b - a }'; }

snapshot() {  # db -> "table<TAB>rows<TAB>checksum" lines, sorted
  local db="$1" t
  for t in $(my -N -B -e "SELECT table_name FROM information_schema.tables WHERE table_schema='$db' AND table_type='BASE TABLE' ORDER BY table_name"); do
    printf '%s\t%s\t%s\n' "$t" \
      "$(my -N -B "$db" -e "SELECT COUNT(*) FROM \`$t\`")" \
      "$(my -N -B "$db" -e "CHECKSUM TABLE \`$t\` EXTENDED" | cut -f2)"
  done
}

T0=$(now)
"$ROOT/scripts/backup.sh" "$SRC" "$DUMP" > "$WORK/backup.log"
T1=$(now)
snapshot "$SRC" > "$WORK/at_dump.tsv"
echo "1. Dumped '$SRC' in $(secs "$T0" "$T1") s ($(stat -c %s "$DUMP") bytes, sha256 $(sha256sum "$DUMP" | cut -c1-16)…)"
echo "2. Snapshot at dump time:"; sed 's/^/     /' "$WORK/at_dump.tsv"

my "$SRC" -e "
  INSERT INTO location (name) VALUES (CONCAT('Restore test ', UUID()));
  INSERT INTO equipment (asset_tag, device_type, lifecycle_status, location_id)
    VALUES (CONCAT('RT-', LEFT(REPLACE(UUID(), '-', ''), 12)), 'Laptop', 'Available', LAST_INSERT_ID());
  INSERT INTO audit_log (actor, action, target) VALUES ('restore_test', 'added_after_dump', '$SRC');"
snapshot "$SRC" > "$WORK/source_after.tsv"
ADDED=$(diff "$WORK/at_dump.tsv" "$WORK/source_after.tsv" | grep -c '^>' || true)
echo "3. Added records to '$SRC' after the dump ($ADDED tables now differ from the dump)."

my -e "DROP DATABASE IF EXISTS \`$DST\`; CREATE DATABASE \`$DST\` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"
EMPTY=$(my -N -B -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='$DST'")
T2=$(now)
gunzip -c "$DUMP" | my "$DST"
T3=$(now)
echo "4. Restored into empty '$DST' (tables before restore: $EMPTY) in $(secs "$T2" "$T3") s."

snapshot "$DST" > "$WORK/restored.tsv"
TRIGGERS=$(my -N -B -e "SELECT COUNT(*) FROM information_schema.triggers WHERE trigger_schema='$DST'")
if diff -u "$WORK/at_dump.tsv" "$WORK/restored.tsv" > "$WORK/diff.txt"; then MATCH=true; else MATCH=false; fi
TABLES=$(wc -l < "$WORK/restored.tsv")
ROWS=$(awk -F'\t' '{ s += $2 } END { print s + 0 }' "$WORK/restored.tsv")
echo "5. Restored counts/checksums match the dump: $MATCH ($TABLES tables, $ROWS rows, $TRIGGERS triggers)."
[[ "$MATCH" == true ]] || { echo "   Differences:"; sed 's/^/     /' "$WORK/diff.txt"; }

TOTAL=$(secs "$T0" "$T3")
echo "Total time (dump + snapshot + changes + restore): ${TOTAL} s"
printf 'RESULT {"source": "%s", "target": "%s", "match": %s, "tables": %s, "rows": %s, "triggers": %s, "source_tables_changed_after_dump": %s, "dump_bytes": %s, "dump_seconds": %s, "restore_seconds": %s, "total_seconds": %s}\n' \
  "$SRC" "$DST" "$MATCH" "$TABLES" "$ROWS" "$TRIGGERS" "$ADDED" "$(stat -c %s "$DUMP")" \
  "$(secs "$T0" "$T1")" "$(secs "$T2" "$T3")" "$TOTAL"
[[ "$MATCH" == true ]]
