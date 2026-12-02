"""Shared pytest fixtures.

Tests run against a SEPARATE database (TEST_DB_NAME, default itets_test), which is
dropped and recreated from backend/schema.sql once per test session.
"""
import itertools
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
import db  # noqa: E402

TEST_DB = os.environ.get("TEST_DB_NAME", "itets_test")
_tag_numbers = itertools.count(1)  # unique across the whole test session


@pytest.fixture(scope="session")
def test_db_name():
    if TEST_DB == db.db_settings()["database"]:
        pytest.exit("TEST_DB_NAME must differ from DB_NAME; refusing to wipe the demo database.")
    db.reset_schema(TEST_DB)
    return TEST_DB


@pytest.fixture
def conn(test_db_name):
    """A fresh connection to the test database (rolled back and closed afterwards)."""
    c = db.connect(test_db_name)
    yield c
    c.rollback()
    c.close()


@pytest.fixture
def make_equipment(conn):
    """Insert a minimal Available device with a unique tag; returns the tag."""
    def _make(prefix="TST"):
        tag = f"{prefix}-{next(_tag_numbers):05d}"
        with conn.cursor() as cur:
            cur.execute("INSERT INTO equipment (asset_tag, device_type, lifecycle_status) "
                        "VALUES (%s, %s, 'Available')", (tag, "Laptop"))
        conn.commit()
        return tag
    return _make


@pytest.fixture
def org(conn):
    """One department and one employee in it; returns (department_id, employee_id)."""
    with conn.cursor() as cur:
        cur.execute("INSERT INTO department (name) VALUES (%s)", (f"Test Dept {os.urandom(4).hex()}",))
        dept_id = cur.lastrowid
        cur.execute("INSERT INTO employee (full_name, email, department_id) VALUES (%s, %s, %s)",
                    ("Test Person", f"test.{os.urandom(4).hex()}@example.com", dept_id))
        emp_id = cur.lastrowid
    conn.commit()
    return dept_id, emp_id
