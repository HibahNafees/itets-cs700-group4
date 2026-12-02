"""Phase 6: TC-24 — 415 for non-JSON writes, security headers, SQL injection in search."""
import pytest

from conftest import login

HEADERS = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
           "Content-Security-Policy": "default-src 'self'"}

WRITES = [("POST", "/api/login"), ("POST", "/api/logout"), ("POST", "/api/equipment"),
          ("PUT", "/api/equipment/LAP-0001"), ("POST", "/api/equipment/LAP-0001/assign"),
          ("POST", "/api/equipment/LAP-0001/return"), ("POST", "/api/equipment/LAP-0001/status"),
          ("POST", "/api/users"), ("PATCH", "/api/users/1")]
NON_JSON = {
    "form": {"data": {"username": "x", "status": "Lost"}},                       # application/x-www-form-urlencoded
    "text": {"data": '{"status": "Lost"}', "content_type": "text/plain"},       # JSON text, wrong type
    "none": {"data": b'{"status": "Lost"}'},                                    # no Content-Type at all
    "xml": {"data": "<status>Lost</status>", "content_type": "application/xml"},
}


# ---------------------------------------------------------------- 415

@pytest.mark.parametrize("kind", NON_JSON)
@pytest.mark.parametrize("method,url", WRITES, ids=[f"{m} {u}" for m, u in WRITES])
def test_TC24_write_without_json_returns_415(signed_in, method, url, kind):
    c, _ = signed_in("admin")              # signed in with full rights, so only the body type can fail
    r = c.open(url, method=method, **NON_JSON[kind])
    assert r.status_code == 415
    assert r.get_json() == {"error": "unsupported_media_type",
                            "message": "Send the request body as JSON (Content-Type: application/json)."}


def test_TC24_415_changes_nothing(signed_in, conn, make_equipment):
    c, _ = signed_in("staff")
    tag = make_equipment()
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM history_event")
        before = cur.fetchone()["n"]
    r = c.post(f"/api/equipment/{tag}/status", data={"status": "Lost"})
    assert r.status_code == 415
    with conn.cursor() as cur:
        cur.execute("SELECT lifecycle_status FROM equipment WHERE asset_tag = %s", (tag,))
        assert cur.fetchone()["lifecycle_status"] == "Available"
        cur.execute("SELECT COUNT(*) AS n FROM history_event")
        assert cur.fetchone()["n"] == before
    assert c.get("/api/me").status_code == 200   # session unaffected


def test_TC24_json_with_charset_is_accepted(client, make_user):
    user = make_user("viewer")
    r = client.post("/api/login", data=f'{{"username": "{user["username"]}", "password": "{user["password"]}"}}',
                    content_type="application/json; charset=utf-8")
    assert r.status_code == 200


# ---------------------------------------------------------------- security headers

def test_TC24_security_headers_on_every_kind_of_response(app, signed_in):
    anon = app.test_client()
    staff, _ = signed_in("staff")
    responses = {
        "200 GET /api/me": staff.get("/api/me"),
        "200 search": staff.get("/api/equipment"),
        "201 create": None,
        "400 bad input": staff.get("/api/reports/warranty?days=0"),
        "401 not signed in": anon.get("/api/me"),
        "401 bad login": anon.post("/api/login", json={"username": "nobody", "password": "nothing-here"}),
        "403 forbidden": staff.get("/api/users"),
        "404 no route": staff.get("/api/does-not-exist"),
        "404 no record": staff.get("/api/equipment/NOPE-0000"),
        "405 method": staff.delete("/api/me", json={}),
        "415 not JSON": staff.post("/api/logout", data="x"),
    }
    responses.pop("201 create")
    expected_codes = {k: int(k.split()[0]) for k in responses}
    for name, r in responses.items():
        assert r.status_code == expected_codes[name], name
        for h, v in HEADERS.items():
            assert r.headers.get(h) == v, (name, h)


def test_TC24_session_cookie_is_httponly_samesite_strict(client, make_user):
    cookie = login(client, make_user("staff")).headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie


# ---------------------------------------------------------------- SQL injection

INJECTIONS = [
    "' OR '1'='1",
    "' OR 1=1 -- ",
    "SQL-0001' OR '1'='1",
    "\"; DROP TABLE equipment; --",
    "x'); DELETE FROM history_event; --",
    "%' UNION SELECT username, password_hash FROM app_user -- ",
    "\\",
    "%",
    "_",
    "' AND SLEEP(5) -- ",
]


@pytest.fixture
def sql_world(fresh_db, conn):
    with conn.cursor() as cur:
        cur.execute("INSERT INTO location (name) VALUES ('Vault Room')")
        loc = cur.lastrowid
        for tag in ("SQL-0001", "SQL-0002"):
            cur.execute("INSERT INTO equipment (asset_tag, serial_number, device_type, `condition`, purchase_date, "
                        "warranty_end_date, lifecycle_status, location_id) VALUES "
                        "(%s, %s, 'Laptop', 'Good', '2025-01-01', '2028-01-01', 'Available', %s)",
                        (tag, f"SER{tag[-1]}", loc))


def _table_counts(conn):
    with conn.cursor() as cur:
        out = {}
        for t in ("equipment", "history_event", "app_user", "audit_log"):
            cur.execute(f"SELECT COUNT(*) AS n FROM {t}")
            out[t] = cur.fetchone()["n"]
        return out


@pytest.mark.parametrize("payload", INJECTIONS)
def test_TC24_sql_injection_in_q_is_treated_as_text(sql_world, signed_in, conn, payload):
    c, _ = signed_in("staff")
    before = _table_counts(conn)
    r = c.get("/api/equipment", query_string={"q": payload})
    assert r.status_code == 200
    body = r.get_json()
    assert set(body) == {"items", "total", "total_all", "page", "page_size", "pages"}   # normal shape
    assert (body["total"], body["items"], body["total_all"]) == (0, [], 2)               # matches nothing
    text = r.get_data(as_text=True)
    assert "password_hash" not in text and "scrypt" not in text and "pbkdf2" not in text
    assert _table_counts(conn) == before
    # the query still works normally afterwards
    assert [i["asset_tag"] for i in c.get("/api/equipment", query_string={"q": "sql-000"}).get_json()["items"]] \
        == ["SQL-0001", "SQL-0002"]


def test_TC24_injection_in_other_inputs(sql_world, signed_in, client, conn):
    c, _ = signed_in("staff")
    before = _table_counts(conn)
    assert c.get("/api/equipment/SQL-0001' OR '1'='1").status_code == 404
    assert c.get("/api/equipment", query_string={"department_id": "1 OR 1=1"}).status_code == 400
    assert c.get("/api/equipment", query_string={"status": "Available' OR '1'='1"}).status_code == 400
    assert c.get("/api/reports/warranty", query_string={"days": "90; DROP TABLE equipment"}).status_code == 400
    r = client.post("/api/login", json={"username": "admin' -- ", "password": "' OR '1'='1"})
    assert r.status_code == 401
    after = _table_counts(conn)
    assert after["audit_log"] == before["audit_log"] + 1      # the failed sign-in, stored as plain text
    assert {k: v for k, v in after.items() if k != "audit_log"} == {k: v for k, v in before.items() if k != "audit_log"}
