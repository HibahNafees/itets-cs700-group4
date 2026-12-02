"""Regression test for T-169: the seed must never write timestamps in the future.

The original bug only showed when seeding before 08:00 UTC, so this checks every
seeded timestamp column against the database clock right after seeding.
"""
import pytest

CHECKS = {  # column -> (future rows, all rows); literal SQL, nothing built from strings
    "equipment.created_at":     ("SELECT COUNT(*) AS n FROM equipment WHERE created_at > NOW(6)", "SELECT COUNT(*) AS n FROM equipment"),
    "equipment.updated_at":     ("SELECT COUNT(*) AS n FROM equipment WHERE updated_at > NOW(6)", "SELECT COUNT(*) AS n FROM equipment"),
    "assignment.assigned_at":   ("SELECT COUNT(*) AS n FROM assignment WHERE assigned_at > NOW(6)", "SELECT COUNT(*) AS n FROM assignment"),
    "history_event.created_at": ("SELECT COUNT(*) AS n FROM history_event WHERE created_at > NOW(6)", "SELECT COUNT(*) AS n FROM history_event"),
    "audit_log.created_at":     ("SELECT COUNT(*) AS n FROM audit_log WHERE created_at > NOW(6)", "SELECT COUNT(*) AS n FROM audit_log"),
    "app_user.created_at":      ("SELECT COUNT(*) AS n FROM app_user WHERE created_at > NOW(6)", "SELECT COUNT(*) AS n FROM app_user"),
}


@pytest.mark.parametrize("column", CHECKS)
def test_seed_writes_no_future_timestamps(seeded_db, conn, column):
    future_sql, all_sql = CHECKS[column]
    with conn.cursor() as cur:
        cur.execute(future_sql)
        assert cur.fetchone()["n"] == 0
        cur.execute(all_sql)
        assert cur.fetchone()["n"] > 0
