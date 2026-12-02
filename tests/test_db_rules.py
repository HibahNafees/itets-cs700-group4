"""Database-level rules (Phase 1): TC-15 append-only history/audit, TC-17 assignment constraints."""
import json

import pymysql
import pytest

import db


# ---------------------------------------------------------------- TC-15 (FR-07)

def _signal_refused(conn, sql, params):
    with pytest.raises(pymysql.err.OperationalError) as exc:
        with conn.cursor() as cur:
            cur.execute(sql, params)
    conn.rollback()
    assert exc.value.args[0] == db.ER_SIGNAL_EXCEPTION
    assert "append-only" in exc.value.args[1]


def test_TC15_history_event_update_and_delete_refused(conn, make_equipment):
    tag = make_equipment()
    with conn.cursor() as cur:
        cur.execute("INSERT INTO history_event (asset_tag, event_type, details, actor) VALUES (%s, %s, %s, %s)",
                    (tag, "created", json.dumps({"actor": "tester", "summary": "Record created"}), "tester"))
        hid = cur.lastrowid
    conn.commit()

    _signal_refused(conn, "UPDATE history_event SET actor = %s WHERE id = %s", ("intruder", hid))
    _signal_refused(conn, "UPDATE history_event SET details = JSON_OBJECT('x', 1) WHERE asset_tag = %s", (tag,))
    _signal_refused(conn, "DELETE FROM history_event WHERE id = %s", (hid,))
    _signal_refused(conn, "DELETE FROM history_event WHERE asset_tag = %s", (tag,))

    with conn.cursor() as cur:
        cur.execute("SELECT actor, event_type FROM history_event WHERE id = %s", (hid,))
        assert cur.fetchone() == {"actor": "tester", "event_type": "created"}


def test_TC15_audit_log_update_and_delete_refused(conn):
    with conn.cursor() as cur:
        cur.execute("INSERT INTO audit_log (actor, action, target) VALUES (%s, %s, %s)",
                    ("admin.test", "login_success", "admin.test"))
        aid = cur.lastrowid
    conn.commit()

    _signal_refused(conn, "UPDATE audit_log SET action = %s WHERE id = %s", ("login_failure", aid))
    _signal_refused(conn, "DELETE FROM audit_log WHERE id = %s", (aid,))

    with conn.cursor() as cur:
        cur.execute("SELECT action FROM audit_log WHERE id = %s", (aid,))
        assert cur.fetchone() == {"action": "login_success"}


# ---------------------------------------------------------------- TC-17 (DB rule)

def _insert_assignment(conn, tag, employee_id=None, department_id=None):
    with conn.cursor() as cur:
        cur.execute("INSERT INTO assignment (asset_tag, employee_id, department_id, assigned_by) "
                    "VALUES (%s, %s, %s, %s)", (tag, employee_id, department_id, "tester"))
    conn.commit()


def _active_count(conn, tag):
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM assignment WHERE asset_tag = %s AND returned_at IS NULL", (tag,))
        return cur.fetchone()["n"]


def test_TC17_second_active_assignment_refused_by_unique_key(conn, make_equipment, org):
    dept_id, emp_id = org
    tag = make_equipment()
    _insert_assignment(conn, tag, employee_id=emp_id)

    for kwargs in ({"employee_id": emp_id}, {"department_id": dept_id}):
        with pytest.raises(pymysql.err.IntegrityError) as exc:
            _insert_assignment(conn, tag, **kwargs)
        conn.rollback()
        assert exc.value.args[0] == db.ER_DUP_ENTRY
        assert "one_active_assignment" in exc.value.args[1]
    assert _active_count(conn, tag) == 1


def test_TC17_returned_assignments_do_not_block_a_new_active_one(conn, make_equipment, org):
    """Control case: the UNIQUE key only covers active rows (returned rows have NULL active_tag)."""
    dept_id, emp_id = org
    tag = make_equipment()
    for _ in range(3):
        _insert_assignment(conn, tag, employee_id=emp_id)
        with conn.cursor() as cur:
            cur.execute("UPDATE assignment SET returned_at = NOW(), returned_by = %s "
                        "WHERE asset_tag = %s AND returned_at IS NULL", ("tester", tag))
        conn.commit()
    _insert_assignment(conn, tag, department_id=dept_id)
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM assignment WHERE asset_tag = %s", (tag,))
        assert cur.fetchone()["n"] == 4
    assert _active_count(conn, tag) == 1


@pytest.mark.parametrize("holder", ["both", "neither"])
def test_TC17_assignment_needs_exactly_one_holder(conn, make_equipment, org, holder):
    dept_id, emp_id = org
    tag = make_equipment()
    kwargs = {"employee_id": emp_id, "department_id": dept_id} if holder == "both" else {}
    with pytest.raises(pymysql.err.OperationalError) as exc:
        _insert_assignment(conn, tag, **kwargs)
    conn.rollback()
    assert exc.value.args[0] == db.ER_CHECK_CONSTRAINT
    assert "chk_assignment_one_holder" in exc.value.args[1]
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM assignment WHERE asset_tag = %s", (tag,))
        assert cur.fetchone()["n"] == 0


# ---------------------------------------------------------------- TC-15 (FR-07): least-privilege app account

@pytest.mark.parametrize("table", ["history_event", "audit_log"])
@pytest.mark.parametrize("statement", ["TRUNCATE TABLE {t}", "DROP TABLE {t}", "ALTER TABLE {t} DROP COLUMN actor"])
def test_TC15_app_user_cannot_truncate_drop_or_alter(app_conn, conn, make_equipment, table, statement):
    """Triggers don't fire on TRUNCATE/DROP, so the API's MySQL account must not hold those rights at all."""
    tag = make_equipment()
    with conn.cursor() as cur:  # make sure there is a row to lose
        if table == "history_event":
            cur.execute("INSERT INTO history_event (asset_tag, event_type, details, actor) VALUES (%s, 'created', %s, 'tester')",
                        (tag, json.dumps({"actor": "tester"})))
        else:
            cur.execute("INSERT INTO audit_log (actor, action) VALUES ('tester', 'login_success')")
        cur.execute(f"SELECT COUNT(*) AS n FROM {table}")
        before = cur.fetchone()["n"]
    conn.commit()

    with pytest.raises(pymysql.err.OperationalError) as exc:
        with app_conn.cursor() as cur:
            cur.execute(statement.format(t=table))
    assert exc.value.args[0] == db.ER_TABLEACCESS_DENIED
    assert "command denied" in exc.value.args[1]

    with conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) AS n FROM {table}")
        assert cur.fetchone()["n"] == before
        cur.execute("SELECT COUNT(*) AS n FROM information_schema.columns "
                    "WHERE table_schema = DATABASE() AND table_name = %s AND column_name = 'actor'", (table,))
        assert cur.fetchone()["n"] == 1


def test_TC15_app_user_has_only_dml_grants(app_conn):
    with app_conn.cursor() as cur:
        cur.execute("SHOW GRANTS FOR CURRENT_USER()")
        grants = " ".join(next(iter(r.values())) for r in cur.fetchall())
    assert "SELECT, INSERT, UPDATE, DELETE ON" in grants
    for forbidden in ("ALL PRIVILEGES", "DROP", "ALTER", "CREATE", "TRIGGER", "GRANT OPTION"):
        assert forbidden not in grants, forbidden
