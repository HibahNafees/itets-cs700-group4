"""Phase 4: assign, return, lifecycle status — TC-10, TC-11, TC-12, TC-13, TC-14, TC-16 (+ TC-04 masking of new events)."""
import http.cookiejar
import itertools
import json
import random
import string
import threading
import urllib.error
import urllib.request
from collections import Counter

import pytest
from werkzeug.serving import make_server

import db
from conftest import make_app

STATUSES = ["Available", "Assigned", "Under maintenance", "Retired", "Lost"]
# The transition table from brief §4, for POST /status (written out here, NOT imported from the code under test).
ALLOWED_VIA_STATUS = {
    ("Available", "Under maintenance"), ("Available", "Retired"), ("Available", "Lost"),
    ("Assigned", "Lost"),
    ("Under maintenance", "Available"), ("Under maintenance", "Retired"),
    ("Lost", "Available"), ("Lost", "Retired"),
}
_n = itertools.count(1)


@pytest.fixture(scope="module")
def people(test_db_name):
    """Unique departments/employees: 'emp' (active), 'gone' (inactive), plus 10 for the race."""
    tok = "".join(random.choices(string.ascii_uppercase, k=5))
    p = {"tok": tok}
    c = db.connect(test_db_name, role="admin", autocommit=True)
    with c.cursor() as cur:
        cur.execute("INSERT INTO department (name) VALUES (%s)", (f"Finance {tok}",))
        p["dept"] = cur.lastrowid
        cur.execute("INSERT INTO location (name) VALUES (%s)", (f"HQ {tok}",))
        p["loc"] = cur.lastrowid

        def emp(name, active=True):
            cur.execute("INSERT INTO employee (full_name, email, department_id, active) VALUES (%s, %s, %s, %s)",
                        (name, f"{name.replace(' ', '.').lower()}.{next(_n)}@example.com", p["dept"], active))
            return cur.lastrowid
        p["emp_name"] = f"Maya Ortiz{tok.lower()}"
        p["emp"] = emp(p["emp_name"])
        p["gone"] = emp(f"Former Staff{tok.lower()}", active=False)
        p["racers"] = [emp(f"Racer{i} {tok.lower()}") for i in range(10)]
    c.close()
    return p


@pytest.fixture
def device(conn, people):
    """device(status) -> tag of a complete record already in that status (Assigned = held by people['emp'])."""
    def _make(status="Available"):
        tag = f"{people['tok']}-{next(_n):04d}"
        with conn.cursor() as cur:
            cur.execute("INSERT INTO equipment (asset_tag, serial_number, device_type, `condition`, purchase_date, "
                        "warranty_end_date, lifecycle_status, location_id) VALUES "
                        "(%s, %s, 'Laptop', 'Good', '2025-01-01', '2028-01-01', %s, %s)",
                        (tag, f"S-{tag}", status, people["loc"]))
            if status == "Assigned":
                cur.execute("INSERT INTO assignment (asset_tag, employee_id, assigned_by) VALUES (%s, %s, 'tester')",
                            (tag, people["emp"]))
        return tag
    return _make


def q1(conn, sql, *params):
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def state(conn, tag):
    """(status, condition, total assignments, active assignments, history events) for a tag."""
    e = q1(conn, "SELECT lifecycle_status, `condition` FROM equipment WHERE asset_tag = %s", tag)
    a = q1(conn, "SELECT COUNT(*) AS n, COALESCE(SUM(returned_at IS NULL), 0) AS active FROM assignment "
                 "WHERE asset_tag = %s", tag)
    h = q1(conn, "SELECT COUNT(*) AS n FROM history_event WHERE asset_tag = %s", tag)
    return e["lifecycle_status"], e["condition"], int(a["n"]), int(a["active"]), h["n"]


def events(conn, tag):
    with conn.cursor() as cur:
        cur.execute("SELECT event_type, actor, details FROM history_event WHERE asset_tag = %s ORDER BY id", (tag,))
        return [(r["event_type"], r["actor"], json.loads(r["details"])) for r in cur.fetchall()]


# ---------------------------------------------------------------- TC-10 (FR-02) assign

@pytest.mark.parametrize("target", ["employee", "department"])
def test_TC10_assign_available_device(signed_in, conn, people, device, target):
    c, staff = signed_in("staff")
    tag = device()
    body = {"employee_id": people["emp"]} if target == "employee" else {"department_id": people["dept"]}
    r = c.post(f"/api/equipment/{tag}/assign", json=body)
    assert r.status_code == 200, r.get_json()
    rec = r.get_json()
    assert rec["lifecycle_status"] == "Assigned"
    expected_name = people["emp_name"] if target == "employee" else f"Finance {people['tok']}"
    assert rec["holder"]["type"] == target and rec["holder"]["name"] == expected_name
    assert state(conn, tag) == ("Assigned", "Good", 1, 1, 1)
    (etype, actor, details), = events(conn, tag)
    assert (etype, actor, details["actor"]) == ("assigned", staff["username"], staff["username"])
    assert details["changes"]["lifecycle_status"] == {"before": "Available", "after": "Assigned"}
    assert details["changes"]["holder"]["after"]["name"] == expected_name


@pytest.mark.parametrize("body,status", [
    ({}, 400), ({"employee_id": 1, "department_id": 1}, 400), ({"employee_id": "7"}, 400),
    ({"employee_id": True}, 400), ({"employee_id": 99999999}, 404), ({"department_id": 99999999}, 404),
    ("inactive", 400),
])
def test_TC10_invalid_assign_target_changes_nothing(signed_in, conn, people, device, body, status):
    c, _ = signed_in("staff")
    tag = device()
    if body == "inactive":
        body = {"employee_id": people["gone"]}
    r = c.post(f"/api/equipment/{tag}/assign", json=body)
    assert r.status_code == status, r.get_json()
    assert state(conn, tag) == ("Available", "Good", 0, 0, 0)


def test_TC10_unknown_tag_is_404(signed_in, people):
    c, _ = signed_in("staff")
    assert c.post("/api/equipment/NOPE-0000/assign", json={"employee_id": people["emp"]}).status_code == 404


# ---------------------------------------------------------------- TC-11 (FR-02) conflict

def test_TC11_assigning_assigned_device_returns_409_with_holder_name(signed_in, conn, people, device):
    c, _ = signed_in("staff")
    tag = device("Assigned")
    before = state(conn, tag)
    r = c.post(f"/api/equipment/{tag}/assign", json={"department_id": people["dept"]})
    assert r.status_code == 409
    assert r.get_json() == {
        "error": "already_assigned", "current_status": "Assigned",
        "message": f"Cannot assign. {tag} is already assigned to {people['emp_name']}. "
                   "Record a return first. Nothing was changed."}
    assert state(conn, tag) == before == ("Assigned", "Good", 1, 1, 0)


def test_TC11_department_holder_and_non_available_statuses(signed_in, conn, people, device):
    c, _ = signed_in("admin")
    tag = device()
    assert c.post(f"/api/equipment/{tag}/assign", json={"department_id": people["dept"]}).status_code == 200
    r = c.post(f"/api/equipment/{tag}/assign", json={"employee_id": people["emp"]})
    assert r.status_code == 409
    assert f"already assigned to the Finance {people['tok']} department" in r.get_json()["message"]
    for status in ("Under maintenance", "Retired", "Lost"):
        t = device(status)
        r = c.post(f"/api/equipment/{t}/assign", json={"employee_id": people["emp"]})
        assert r.status_code == 409 and r.get_json()["error"] == "not_available"
        assert state(conn, t) == (status, "Good", 0, 0, 0)


# ---------------------------------------------------------------- TC-12 (FR-02) concurrency

THREADS = 10


@pytest.fixture
def live_server(test_db_name):
    app = make_app(test_db_name)
    srv = make_server("127.0.0.1", 0, app, threaded=True)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def _opener():
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def _post(opener, url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with opener.open(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_TC12_ten_concurrent_assigns_exactly_one_wins(live_server, make_user, conn, people, device):
    tag = device()
    staff = make_user("staff")
    openers = []
    for _ in range(THREADS):  # 10 independent signed-in sessions
        o = _opener()
        assert _post(o, live_server + "/api/login",
                     {"username": staff["username"], "password": staff["password"]})[0] == 200
        openers.append(o)

    barrier = threading.Barrier(THREADS)
    results = [None] * THREADS

    def worker(i):
        barrier.wait()  # release all 10 requests at the same instant
        results[i] = _post(openers[i], f"{live_server}/api/equipment/{tag}/assign",
                           {"employee_id": people["racers"][i]})

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(THREADS)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=90)

    codes = Counter(code for code, _ in results)
    winner = next(i for i, (code, _) in enumerate(results) if code == 200)
    active = q1(conn, "SELECT COUNT(*) AS n FROM assignment WHERE asset_tag = %s AND returned_at IS NULL", tag)["n"]
    total = q1(conn, "SELECT COUNT(*) AS n FROM assignment WHERE asset_tag = %s", tag)["n"]
    holder = q1(conn, "SELECT employee_id FROM assignment WHERE asset_tag = %s AND returned_at IS NULL", tag)
    hist = q1(conn, "SELECT COUNT(*) AS n FROM history_event WHERE asset_tag = %s AND event_type = 'assigned'", tag)["n"]
    status = q1(conn, "SELECT lifecycle_status FROM equipment WHERE asset_tag = %s", tag)["lifecycle_status"]
    conflict_msgs = {body["message"] for code, body in results if code == 409}

    print(f"\nTC-12 {tag}: {THREADS} concurrent assign requests -> "
          f"200 x{codes.get(200, 0)}, 409 x{codes.get(409, 0)}, other x{sum(codes.values()) - codes.get(200, 0) - codes.get(409, 0)}")
    print(f"TC-12 winner: thread {winner} (employee_id {people['racers'][winner]}); "
          f"assignment rows: {total}, active: {active}; 'assigned' history events: {hist}; status: {status}")
    print(f"TC-12 409 message: {sorted(conflict_msgs)[0] if conflict_msgs else '-'}")

    assert codes == Counter({200: 1, 409: 9})
    assert active == 1 and total == 1 and hist == 1 and status == "Assigned"
    assert holder["employee_id"] == people["racers"][winner]
    assert len(conflict_msgs) == 1 and "is already assigned to" in conflict_msgs.pop()


# ---------------------------------------------------------------- TC-13 (FR-02) return

def test_TC13_return_assigned_device(signed_in, conn, people, device):
    c, staff = signed_in("staff")
    tag = device("Assigned")
    r = c.post(f"/api/equipment/{tag}/return", json={"condition": "Fair"})
    assert r.status_code == 200, r.get_json()
    assert r.get_json()["lifecycle_status"] == "Available" and r.get_json()["holder"] is None
    assert state(conn, tag) == ("Available", "Fair", 1, 0, 1)
    a = q1(conn, "SELECT returned_at, returned_by FROM assignment WHERE asset_tag = %s", tag)
    assert a["returned_at"] is not None and a["returned_by"] == staff["username"]
    (etype, actor, d), = events(conn, tag)
    assert etype == "returned" and actor == staff["username"]
    assert d["changes"]["lifecycle_status"] == {"before": "Assigned", "after": "Available"}
    assert d["changes"]["holder"]["before"]["name"] == people["emp_name"]
    assert d["changes"]["condition"] == {"before": "Good", "after": "Fair"}

    # can be assigned again afterwards (returned row doesn't block the unique key)
    assert c.post(f"/api/equipment/{tag}/assign", json={"department_id": people["dept"]}).status_code == 200
    assert state(conn, tag) == ("Assigned", "Fair", 2, 1, 2)


def test_TC13_return_without_condition_keeps_it(signed_in, conn, device):
    c, _ = signed_in("admin")
    tag = device("Assigned")
    assert c.post(f"/api/equipment/{tag}/return", json={}).status_code == 200
    assert state(conn, tag) == ("Available", "Good", 1, 0, 1)
    assert "condition" not in events(conn, tag)[0][2]["changes"]


@pytest.mark.parametrize("status", ["Available", "Under maintenance", "Retired", "Lost"])
def test_TC13_return_of_unassigned_device_returns_409(signed_in, conn, device, status):
    c, _ = signed_in("staff")
    tag = device(status)
    r = c.post(f"/api/equipment/{tag}/return", json={})
    assert r.status_code == 409 and r.get_json()["error"] == "not_assigned"
    assert state(conn, tag) == (status, "Good", 0, 0, 0)


def test_TC13_invalid_condition_returns_400(signed_in, conn, device):
    c, _ = signed_in("staff")
    tag = device("Assigned")
    r = c.post(f"/api/equipment/{tag}/return", json={"condition": "Shiny"})
    assert r.status_code == 400 and list(r.get_json()["fields"]) == ["condition"]
    assert state(conn, tag) == ("Assigned", "Good", 1, 1, 0)


# ---------------------------------------------------------------- TC-14 (FR-04) transitions

@pytest.mark.parametrize("old,new", [(o, n) for o in STATUSES for n in STATUSES],
                         ids=[f"{o}->{n}" for o in STATUSES for n in STATUSES])
def test_TC14_status_transitions(signed_in, conn, device, old, new):
    c, staff = signed_in("staff")
    tag = device(old)
    before = state(conn, tag)
    r = c.post(f"/api/equipment/{tag}/status", json={"status": new, "note": "TC-14"})
    if (old, new) in ALLOWED_VIA_STATUS:
        assert r.status_code == 200, r.get_json()
        assert r.get_json()["lifecycle_status"] == new
        status, _, n_assign, n_active, n_hist = state(conn, tag)
        assert (status, n_hist) == (new, 1)
        (etype, _, d), = events(conn, tag)
        assert etype == "status_changed" and d["changes"]["lifecycle_status"] == {"before": old, "after": new}
        assert d["note"] == "TC-14"
        if old == "Assigned":  # Assigned -> Lost closes the active assignment
            assert (n_assign, n_active) == (1, 0)
            a = q1(conn, "SELECT returned_at, returned_by FROM assignment WHERE asset_tag = %s", tag)
            assert a["returned_at"] is not None and a["returned_by"] == staff["username"]
            assert d["changes"]["holder"]["after"] is None
    else:
        assert r.status_code == 409, r.get_json()
        assert r.get_json()["error"] == "invalid_transition"
        assert "Nothing was changed" in r.get_json()["message"]
        assert state(conn, tag) == before


def test_TC14_retired_is_final_for_every_endpoint(signed_in, conn, people, device):
    c, _ = signed_in("admin")
    tag = device("Retired")
    for new in STATUSES:
        assert c.post(f"/api/equipment/{tag}/status", json={"status": new}).status_code == 409
    assert c.post(f"/api/equipment/{tag}/assign", json={"employee_id": people["emp"]}).status_code == 409
    assert c.post(f"/api/equipment/{tag}/return", json={}).status_code == 409
    assert state(conn, tag) == ("Retired", "Good", 0, 0, 0)
    assert c.get(f"/api/equipment/{tag}").get_json()["allowed_status_changes"] == []


def test_TC14_every_status_is_reachable(signed_in, conn, people, device):
    """FR-04: all five statuses can be reached (Assigned via assign, back to Available via return)."""
    c, _ = signed_in("staff")
    tag = device()
    path = [("assign", {"employee_id": people["emp"]}, "Assigned"),
            ("status", {"status": "Lost"}, "Lost"),
            ("status", {"status": "Available"}, "Available"),
            ("status", {"status": "Under maintenance"}, "Under maintenance"),
            ("status", {"status": "Available"}, "Available"),
            ("assign", {"department_id": people["dept"]}, "Assigned"),
            ("return", {}, "Available"),
            ("status", {"status": "Retired"}, "Retired")]
    for action, body, expect in path:
        r = c.post(f"/api/equipment/{tag}/{action}", json=body)
        assert r.status_code == 200 and r.get_json()["lifecycle_status"] == expect, (action, body, r.get_json())
    assert state(conn, tag)[4] == len(path)


@pytest.mark.parametrize("body", [{}, {"status": "Broken"}, {"status": "Lost", "note": 5},
                                  {"status": "Lost", "note": "x" * 501}])
def test_TC14_invalid_status_body_returns_400(signed_in, conn, device, body):
    c, _ = signed_in("staff")
    tag = device()
    assert c.post(f"/api/equipment/{tag}/status", json=body).status_code == 400
    assert state(conn, tag) == ("Available", "Good", 0, 0, 0)


# ---------------------------------------------------------------- TC-16 (FR-07) one event per change

def test_TC16_each_success_writes_one_event_each_failure_none(signed_in, conn, people):
    c, staff = signed_in("staff")
    tag = f"{people['tok']}-H16"
    hist = lambda: q1(conn, "SELECT COUNT(*) AS n FROM history_event WHERE asset_tag = %s", tag)["n"]
    total = lambda: q1(conn, "SELECT COUNT(*) AS n FROM history_event")["n"]
    rec = {"asset_tag": tag, "device_type": "Phone", "serial_number": f"S-{tag}", "location_id": people["loc"],
           "condition": "New", "purchase_date": "2026-01-01", "warranty_end_date": "2028-01-01"}

    steps = [  # (method, path, body, expected status, expected new events)
        ("POST", "/api/equipment", rec, 201, 1),
        ("POST", "/api/equipment", rec, 409, 0),                                     # duplicate
        ("PUT", f"/api/equipment/{tag}", {**rec, "condition": "Good"}, 200, 1),
        ("PUT", f"/api/equipment/{tag}", {**rec, "condition": "Good"}, 200, 0),      # no actual change
        ("PUT", f"/api/equipment/{tag}", {**rec, "purchase_date": "bad"}, 400, 0),
        ("POST", f"/api/equipment/{tag}/return", {}, 409, 0),
        ("POST", f"/api/equipment/{tag}/assign", {"employee_id": 99999999}, 404, 0),
        ("POST", f"/api/equipment/{tag}/assign", {"employee_id": people["emp"]}, 200, 1),
        ("POST", f"/api/equipment/{tag}/assign", {"employee_id": people["emp"]}, 409, 0),
        ("POST", f"/api/equipment/{tag}/status", {"status": "Retired"}, 409, 0),
        ("POST", f"/api/equipment/{tag}/return", {"condition": "Fair"}, 200, 1),
        ("POST", f"/api/equipment/{tag}/status", {"status": "Under maintenance"}, 200, 1),
        ("POST", f"/api/equipment/{tag}/status", {"status": "Lost"}, 409, 0),
        ("POST", f"/api/equipment/{tag}/status", {"status": "Available"}, 200, 1),
        ("POST", f"/api/equipment/{tag}/status", {"status": "Retired"}, 200, 1),
        ("POST", f"/api/equipment/{tag}/status", {"status": "Available"}, 409, 0),
        ("PUT", f"/api/equipment/{tag}", {**rec, "condition": "Poor"}, 200, 1),      # details of a retired device
    ]
    for method, path, body, code, new_events in steps:
        h0, t0 = hist(), total()
        r = c.open(path, method=method, json=body)
        assert r.status_code == code, (method, path, body, r.get_json())
        assert hist() - h0 == new_events and total() - t0 == new_events, (method, path, body)

    assert [e[0] for e in events(conn, tag)] == ["created", "updated", "assigned", "returned", "status_changed",
                                                "status_changed", "status_changed", "updated"]
    assert all(actor == staff["username"] and d["actor"] == staff["username"] for _, actor, d in events(conn, tag))


# ---------------------------------------------------------------- TC-04 (Privacy) for the new event types

def test_TC04_viewer_history_hides_names_in_assign_return_and_lost(signed_in, people, device):
    staff, _ = signed_in("staff")
    viewer, _ = signed_in("viewer")
    tag = device()
    staff.post(f"/api/equipment/{tag}/assign", json={"employee_id": people["emp"]})
    staff.post(f"/api/equipment/{tag}/return", json={})
    staff.post(f"/api/equipment/{tag}/assign", json={"employee_id": people["emp"]})
    staff.post(f"/api/equipment/{tag}/status", json={"status": "Lost", "note": "left in taxi"})
    r = viewer.get(f"/api/equipment/{tag}")
    assert people["emp_name"] not in r.get_data(as_text=True)
    summaries = [h["details"]["summary"] for h in r.get_json()["history"]]
    assert summaries == ["Status changed from Assigned to Lost; assignment closed", "Assigned (name hidden)",
                         "Returned (name hidden)", "Assigned (name hidden)"]
    assert people["emp_name"] in staff.get(f"/api/equipment/{tag}").get_data(as_text=True)
