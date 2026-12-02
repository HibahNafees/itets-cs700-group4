"""Phase 2: sign-in, sessions, roles, audit log — TC-01, TC-02, TC-03, TC-21, TC-22."""
import time

import pytest

from conftest import audit_rows, login, make_app

GENERIC = "Invalid username or password."


# ---------------------------------------------------------------- TC-01 (FR-10, NFR-01)

def test_TC01_valid_sign_in(client, make_user, conn):
    user = make_user("staff")
    r = login(client, user)
    assert r.status_code == 200
    assert r.get_json() == {"id": user["id"], "username": user["username"], "role": "staff"}
    me = client.get("/api/me")
    assert me.status_code == 200 and me.get_json()["username"] == user["username"]
    assert audit_rows(conn, user["username"]) == [
        {"actor": user["username"], "action": "login_success", "target": user["username"]}]


def test_TC01_wrong_password_and_disabled_user_get_same_generic_401(app, make_user, conn):
    good = make_user("staff")
    disabled = make_user("staff", active=False)
    cases = [
        (good["username"], "wrong-password-123", "reason=bad_password"),
        (disabled["username"], disabled["password"], "reason=account_disabled"),   # correct password!
        ("no.such.user", "whatever-password", "reason=unknown_user"),
    ]
    bodies = []
    for username, password, reason in cases:
        c = app.test_client()
        r = c.post("/api/login", json={"username": username, "password": password})
        assert r.status_code == 401
        bodies.append(r.get_json())
        assert c.get("/api/me").status_code == 401          # no session was created
        assert audit_rows(conn, username)[-1] == {"actor": username, "action": "login_failure", "target": reason}
    assert bodies[0] == bodies[1] == bodies[2] == {"error": "invalid_credentials", "message": GENERIC}


def test_TC01_missing_credentials_is_400(client):
    assert client.post("/api/login", json={"username": "x"}).status_code == 400
    assert client.post("/api/login", json=["not", "an", "object"]).status_code == 400


# ---------------------------------------------------------------- TC-02 (NFR-01)

def _sample_url(rule):
    values = {a: (1 if type(c).__name__ == "IntegerConverter" else "LAP-0001") for a, c in rule._converters.items()}
    return rule.build(values, append_unknown=False)[1]


def _protected_endpoints():
    """Every /api route except /api/login, with each of its methods — new endpoints are covered automatically."""
    from conftest import TEST_DB
    from app import create_app
    app = create_app({"TESTING": True, "DB_NAME": TEST_DB})
    out = set()
    for rule in app.url_map.iter_rules():
        if rule.rule.startswith("/api") and rule.rule != "/api/login":
            out |= {(m, _sample_url(rule)) for m in rule.methods - {"HEAD", "OPTIONS"}}
    return sorted(out)


PROTECTED = _protected_endpoints()


def test_TC02_endpoint_inventory_is_not_empty():
    assert ("GET", "/api/me") in PROTECTED and ("POST", "/api/users") in PROTECTED


@pytest.mark.parametrize("method,url", PROTECTED, ids=[f"{m} {u}" for m, u in PROTECTED])
def test_TC02_endpoint_without_session_returns_401(client, method, url):
    r = client.open(url, method=method, json={} if method != "GET" else None)
    assert r.status_code == 401
    assert r.get_json() == {"error": "not_signed_in", "message": "Please sign in."}


# ---------------------------------------------------------------- TC-03 (NFR-01)

ROLE_CASES = [
    # (description, method, url, body, roles that must get 403)
    ("create record", "POST", "/api/equipment", {}, ["viewer"]),
    ("edit record", "PUT", "/api/equipment/LAP-0001", {}, ["viewer"]),
    ("assign", "POST", "/api/equipment/LAP-0001/assign", {}, ["viewer"]),
    ("return", "POST", "/api/equipment/LAP-0001/return", {}, ["viewer"]),
    ("change status", "POST", "/api/equipment/LAP-0001/status", {}, ["viewer"]),
    ("list users", "GET", "/api/users", None, ["viewer", "staff"]),
    ("create user", "POST", "/api/users", {"username": "x.y.z", "password": "long-enough-pw", "role": "viewer"},
     ["viewer", "staff"]),
    ("change user", "PATCH", "/api/users/1", {"role": "admin"}, ["viewer", "staff"]),
]


def _route_exists(app, method, url):
    adapter = app.url_map.bind("localhost")
    try:
        adapter.match(url, method=method)
        return True
    except Exception:
        return False


@pytest.mark.parametrize("desc,method,url,body,roles", ROLE_CASES, ids=[c[0] for c in ROLE_CASES])
def test_TC03_role_not_allowed_gets_403(app, signed_in, conn, desc, method, url, body, roles):
    if not _route_exists(app, method, url):
        pytest.skip(f"'{desc}' endpoint is built in a later phase (3/4); this case runs once it exists")
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM audit_log")
        audit_before = cur.fetchone()["n"]
    for role in roles:
        c, _ = signed_in(role)
        r = c.open(url, method=method, json=body)
        assert r.status_code == 403, (role, r.get_json())
        assert r.get_json()["error"] == "forbidden"
    with conn.cursor() as cur:  # only the sign-ins were audited; the refused action wrote nothing
        cur.execute("SELECT COUNT(*) AS n FROM audit_log")
        assert cur.fetchone()["n"] == audit_before + len(roles)


def test_TC03_admin_is_allowed_on_users(signed_in):
    c, _ = signed_in("admin")
    assert c.get("/api/users").status_code == 200


# ---------------------------------------------------------------- TC-21 (FR-10)

def test_TC21_admin_creates_user_changes_role_disables(app, signed_in, conn):
    admin_c, admin = signed_in("admin")
    pw = "a-long-test-password"
    r = admin_c.post("/api/users", json={"username": "new.hire.tc21", "password": pw, "role": "staff"})
    assert r.status_code == 201, r.get_json()
    new = r.get_json()
    assert new["role"] == "staff" and new["active"] is True and "password_hash" not in new
    assert any(u["username"] == "new.hire.tc21" for u in admin_c.get("/api/users").get_json()["users"])

    # the new user signs in; staff can't manage users
    user_c = app.test_client()
    assert login(user_c, {"username": "new.hire.tc21", "password": pw}).status_code == 200
    assert user_c.get("/api/users").status_code == 403

    # role change takes effect on the user's very next request (no re-login)
    r = admin_c.patch(f"/api/users/{new['id']}", json={"role": "admin"})
    assert r.status_code == 200 and r.get_json()["role"] == "admin"
    assert user_c.get("/api/users").status_code == 200
    assert admin_c.patch(f"/api/users/{new['id']}", json={"role": "viewer"}).status_code == 200
    assert user_c.get("/api/me").get_json()["role"] == "viewer"

    # disabling kills the existing session on its next request
    r = admin_c.patch(f"/api/users/{new['id']}", json={"active": False})
    assert r.status_code == 200 and r.get_json()["active"] is False
    assert user_c.get("/api/me").status_code == 401
    assert login(app.test_client(), {"username": "new.hire.tc21", "password": pw}).status_code == 401

    # re-enable works
    assert admin_c.patch(f"/api/users/{new['id']}", json={"active": True}).status_code == 200
    assert login(app.test_client(), {"username": "new.hire.tc21", "password": pw}).status_code == 200

    assert [(a["action"], a["target"]) for a in audit_rows(conn, admin["username"]) if a["action"] != "login_success"] == [
        ("user_created", "new.hire.tc21 (role=staff)"),
        ("role_changed", "new.hire.tc21: staff -> admin"),
        ("role_changed", "new.hire.tc21: admin -> viewer"),
        ("user_disabled", "new.hire.tc21"),
        ("user_enabled", "new.hire.tc21"),
    ]


def test_TC21_admin_cannot_disable_or_demote_self(signed_in, conn):
    c, admin = signed_in("admin")
    for body in ({"active": False}, {"role": "staff"}, {"role": "viewer"}):
        r = c.patch(f"/api/users/{admin['id']}", json=body)
        assert r.status_code == 400 and r.get_json()["error"] == "cannot_change_self"
    me = c.get("/api/me")
    assert me.status_code == 200 and me.get_json()["role"] == "admin"
    assert [a["action"] for a in audit_rows(conn, admin["username"])] == ["login_success"]


def test_TC21_user_validation_duplicate_and_missing(signed_in, make_user):
    c, _ = signed_in("admin")
    existing = make_user("viewer")
    r = c.post("/api/users", json={"username": existing["username"], "password": "long-enough-pw", "role": "viewer"})
    assert r.status_code == 409 and r.get_json()["error"] == "duplicate_username"
    r = c.post("/api/users", json={"username": "ok.name.tc21b", "password": "short", "role": "boss"})
    assert r.status_code == 400 and set(r.get_json()["fields"]) == {"password", "role"}
    assert c.patch("/api/users/999999", json={"role": "staff"}).status_code == 404
    assert c.patch(f"/api/users/{existing['id']}", json={"active": "no"}).status_code == 400


# ---------------------------------------------------------------- TC-22 (Session)

def test_TC22_idle_timeout_returns_401(test_db_name, make_user):
    app = make_app(test_db_name, SESSION_IDLE_SECONDS=2)
    c = app.test_client()
    assert login(c, make_user("staff")).status_code == 200
    time.sleep(1.2)
    assert c.get("/api/me").status_code == 200        # activity inside the window keeps the session alive
    time.sleep(1.2)
    assert c.get("/api/me").status_code == 200        # 2.4 s since sign-in, but only 1.2 s idle
    time.sleep(2.5)
    r = c.get("/api/me")
    assert r.status_code == 401
    assert r.get_json() == {"error": "session_expired", "message": "Session expired, please sign in again."}
    assert c.get("/api/me").get_json()["error"] == "not_signed_in"   # the expired session was cleared


def test_TC22_session_cookie_flags(client, make_user):
    r = login(client, make_user("viewer"))
    cookie = r.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
