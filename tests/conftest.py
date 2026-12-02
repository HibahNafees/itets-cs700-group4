"""Shared pytest fixtures.

Tests run against a SEPARATE database (TEST_DB_NAME, default itets_test), which is
dropped and recreated from backend/schema.sql once per test session (admin account).
The Flask app under test connects with the restricted app account, as in production.
"""
import http.cookiejar
import itertools
import json
import os
import secrets
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from werkzeug.security import generate_password_hash
from werkzeug.serving import make_server

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
import db  # noqa: E402
from app import create_app  # noqa: E402

TEST_DB = os.environ.get("TEST_DB_NAME", "itets_test")
_tag_numbers = itertools.count(1)   # unique across the whole test session
_user_numbers = itertools.count(1)
# Fast hash for fixture users only (production uses werkzeug's default scrypt).
_FIXTURE_HASH_METHOD = "pbkdf2:sha256:1000"


@pytest.fixture(scope="session")
def test_db_name():
    if TEST_DB == db.default_database():
        pytest.exit("TEST_DB_NAME must differ from DB_NAME; refusing to wipe the demo database.")
    db.reset_schema(TEST_DB)
    return TEST_DB


@pytest.fixture
def fresh_db(test_db_name):
    """Empty the test database (schema re-created) for tests that need exact global totals.

    Safe because every other test creates its own uniquely named rows when it runs.
    Request this fixture FIRST so users etc. are created after the reset.
    """
    db.reset_schema(test_db_name)
    return test_db_name


@pytest.fixture
def seeded_db(test_db_name, capsys):
    """Load the full 1,200-record demo seed into the test database (same data as the demo)."""
    import seed
    seed.main(["--database", test_db_name, "--no-reference-csv"])
    capsys.readouterr()  # keep the seed's summary out of the test output
    return test_db_name


@pytest.fixture
def conn(test_db_name):
    """Admin connection to the test database, for setup and for checking results.

    Autocommit, so every check reads the latest committed data (a REPEATABLE READ
    snapshot left open by an earlier SELECT would hide rows the API wrote since).
    """
    c = db.connect(test_db_name, role="admin", autocommit=True)
    yield c
    c.rollback()
    c.close()


@pytest.fixture
def app_conn(test_db_name):
    """Connection as the restricted app account (the one the API uses)."""
    c = db.connect(test_db_name, role="app")
    yield c
    c.rollback()
    c.close()


def make_app(test_db_name, **config):
    return create_app({"TESTING": True, "DB_NAME": test_db_name, **config})


@pytest.fixture(scope="session")
def app(test_db_name):
    return make_app(test_db_name)


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def make_user(conn):
    """Insert an app_user directly; returns {"id", "username", "password", "role"}."""
    def _make(role, active=True, prefix=None):
        username = f"{prefix or role}.t{next(_user_numbers):04d}.{secrets.token_hex(2)}"
        password = secrets.token_urlsafe(12)
        with conn.cursor() as cur:
            cur.execute("INSERT INTO app_user (username, password_hash, role, active) VALUES (%s, %s, %s, %s)",
                        (username, generate_password_hash(password, method=_FIXTURE_HASH_METHOD), role, active))
            uid = cur.lastrowid
        conn.commit()
        return {"id": uid, "username": username, "password": password, "role": role}
    return _make


def login(client, user):
    return client.post("/api/login", json={"username": user["username"], "password": user["password"]})


@pytest.fixture
def signed_in(app, make_user):
    """signed_in("staff") -> (test client with a live session, user dict)."""
    def _signed_in(role):
        user = make_user(role)
        c = app.test_client()
        assert login(c, user).status_code == 200
        return c, user
    return _signed_in


def audit_rows(conn, actor):
    with conn.cursor() as cur:
        cur.execute("SELECT actor, action, target FROM audit_log WHERE actor = %s ORDER BY id", (actor,))
        return cur.fetchall()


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


# ---- real HTTP server (threaded) for concurrency and timing tests

@pytest.fixture
def live_server(test_db_name):
    """The app on a real threaded HTTP server on a free localhost port; yields its base URL."""
    srv = make_server("127.0.0.1", 0, make_app(test_db_name), threaded=True)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def http_opener():
    """A urllib opener with its own cookie jar (= one browser session)."""
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def http_request(opener, url, body=None, method=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method or ("POST" if data else "GET"),
                                 headers={"Content-Type": "application/json"} if data else {})
    try:
        with opener.open(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def http_post(opener, url, body):
    return http_request(opener, url, body, "POST")
