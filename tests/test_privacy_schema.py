"""Phase 8: TC-28 (NFR-08) — people data is limited to name, department and work email."""
import re

PERSONAL = re.compile(r"phone|mobile|address|street|city|postcode|zip|birth|dob|age|gender|ssn|social|"
                      r"national|passport|salary|home|personal|private", re.I)


def _columns(conn, table):
    with conn.cursor() as cur:
        cur.execute("SELECT column_name AS c FROM information_schema.columns "
                    "WHERE table_schema = DATABASE() AND table_name = %s ORDER BY ordinal_position", (table,))
        return [r["c"] for r in cur.fetchall()]


def test_TC28_employee_table_has_only_name_department_and_work_email(conn):
    assert _columns(conn, "employee") == ["id", "full_name", "email", "department_id", "active"]


def test_TC28_no_table_has_other_personal_columns(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT table_name AS t, column_name AS c FROM information_schema.columns "
                    "WHERE table_schema = DATABASE()")
        hits = [(r["t"], r["c"]) for r in cur.fetchall() if PERSONAL.search(r["c"])]
    assert hits == []


def test_TC28_seeded_people_use_work_emails_only(seeded_db, conn):
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n, SUM(email LIKE '%%@example.com') AS work FROM employee")
        r = cur.fetchone()
    assert r["n"] == 400 and int(r["work"]) == 400
