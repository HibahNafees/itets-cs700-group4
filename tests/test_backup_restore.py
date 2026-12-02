"""Phase 8: TC-25 (NFR-07) — backup and restore with scripts/restore_test.sh."""
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import pymysql
import pytest

import db

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "docs" / "results" / "tc25_restore.json"


def test_TC25_backup_restores_into_empty_database_with_matching_checksums(seeded_db):
    t0 = time.perf_counter()
    proc = subprocess.run([str(ROOT / "scripts" / "restore_test.sh"), seeded_db, "itets_restore"],
                          capture_output=True, text=True, timeout=300)
    wall = time.perf_counter() - t0
    print("\n" + proc.stdout)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    result = json.loads(next(l for l in proc.stdout.splitlines() if l.startswith("RESULT "))[7:])

    assert result["match"] is True
    assert result["tables"] == 8 and result["triggers"] == 4
    assert result["rows"] >= 1200 + 400 + 720                     # devices + employees + assignments at least
    assert result["source_tables_changed_after_dump"] >= 3        # the source really moved on after the dump

    # the restored copy is a working ITETS database: data present, append-only rule still enforced
    c = db.connect("itets_restore", role="admin", autocommit=True)
    try:
        with c.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM equipment")
            assert cur.fetchone()["n"] == 1200
            with pytest.raises(pymysql.err.OperationalError) as exc:
                cur.execute("UPDATE history_event SET actor = 'x' LIMIT 1")
            assert exc.value.args[0] == db.ER_SIGNAL_EXCEPTION
    finally:
        c.close()

    record = {"test": "TC-25", "requirement": "NFR-07",
              "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              **result, "script_wall_seconds": round(wall, 3)}
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(f"TC-25: restore matched ({result['rows']} rows, {result['tables']} tables); "
          f"dump {result['dump_seconds']} s, restore {result['restore_seconds']} s, total {result['total_seconds']} s")
