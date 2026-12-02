"""Phase 3: equipment create / edit / search / detail — TC-04, TC-05, TC-06, TC-07, TC-08, TC-09."""
import json
import random
import string

import pytest

import db
from equipment_model import HIDDEN_NAME


def _token():
    return "".join(random.choices(string.ascii_uppercase, k=5))


@pytest.fixture(scope="module")
def world(test_db_name):
    """A small, uniquely named set of rows: 2 departments, 2 locations, 2 employees, 58 devices.

    T-001 Laptop  @ North, assigned to employee Zelda <Tok>son (dept Alpha)
    T-002 Monitor @ South, assigned to department Beta
    T-003 Phone   @ North, Under maintenance
    T-004..T-058 Docking stations @ South, Available (for paging)
    """
    tok = _token()
    w = {"tok": tok, "emp1": f"Zelda {tok.capitalize()}son", "emp2": f"Yusuf {tok.capitalize()}berg"}
    c = db.connect(test_db_name, role="admin", autocommit=True)
    with c.cursor() as cur:
        for key, name in (("dept_a", f"Dept {tok} Alpha"), ("dept_b", f"Dept {tok} Beta")):
            cur.execute("INSERT INTO department (name) VALUES (%s)", (name,))
            w[key] = cur.lastrowid
        for key, name in (("north", f"Loc {tok} North"), ("south", f"Loc {tok} South")):
            cur.execute("INSERT INTO location (name) VALUES (%s)", (name,))
            w[key] = cur.lastrowid
        for key, name, dept in (("e1", w["emp1"], w["dept_a"]), ("e2", w["emp2"], w["dept_b"])):
            cur.execute("INSERT INTO employee (full_name, email, department_id) VALUES (%s, %s, %s)",
                        (name, f"{name.replace(' ', '.').lower()}@example.com", dept))
            w[key] = cur.lastrowid
        devices = [(f"{tok}-001", "Laptop", "Assigned", w["north"]),
                   (f"{tok}-002", "Monitor", "Assigned", w["south"]),
                   (f"{tok}-003", "Phone", "Under maintenance", w["north"])]
        devices += [(f"{tok}-{n:03d}", "Docking station", "Available", w["south"]) for n in range(4, 59)]
        cur.executemany("INSERT INTO equipment (asset_tag, serial_number, device_type, `condition`, purchase_date, "
                        "warranty_end_date, lifecycle_status, location_id) "
                        "VALUES (%s, %s, %s, 'Good', '2025-01-10', '2028-01-10', %s, %s)",
                        [(t, f"SN{t.replace('-', '')}", typ, st, loc) for t, typ, st, loc in devices])
        cur.execute("INSERT INTO assignment (asset_tag, employee_id, assigned_by) VALUES (%s, %s, 'tester')",
                    (f"{tok}-001", w["e1"]))
        cur.execute("INSERT INTO assignment (asset_tag, department_id, assigned_by) VALUES (%s, %s, 'tester')",
                    (f"{tok}-002", w["dept_b"]))
        events = [
            (f"{tok}-001", "created", {"actor": "tester", "summary": "Record created", "before": None}),
            (f"{tok}-001", "assigned", {"actor": "tester", "summary": f"Assigned to {w['emp1']}",
                                        "changes": {"lifecycle_status": {"before": "Available", "after": "Assigned"},
                                                    "holder": {"before": None, "after": {
                                                        "type": "employee", "id": w["e1"], "name": w["emp1"],
                                                        "department": f"Dept {tok} Alpha"}}}}),
        ]
        for i, (t, typ, d) in enumerate(events):
            cur.execute("INSERT INTO history_event (asset_tag, event_type, details, actor, created_at) "
                        "VALUES (%s, %s, %s, 'tester', NOW(6) - INTERVAL %s SECOND)", (t, typ, json.dumps(d), 10 - i))
    c.close()
    return w


def tags(resp):
    return {i["asset_tag"] for i in resp.get_json()["items"]}


def valid_body(tag, location_id, serial=None, **over):
    body = {"asset_tag": tag, "device_type": "Laptop", "serial_number": serial or f"SER-{tag}",
            "location_id": location_id, "condition": "New", "purchase_date": "2026-01-15",
            "warranty_end_date": "2029-01-15"}
    body.update(over)
    return body


def count(conn, sql, *params):
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()["n"]


# ---------------------------------------------------------------- TC-09 (FR-03) search

def test_TC09_search_by_tag_serial_location_department_status_and_name(signed_in, world):
    c, _ = signed_in("staff")
    t = world["tok"]
    get = lambda **p: c.get("/api/equipment", query_string=p)

    assert tags(get(q=f"{t.lower()}-001")) == {f"{t}-001"}                       # tag, case-insensitive
    assert tags(get(q=f"SN{t}002")) == {f"{t}-002"}                              # serial
    assert tags(get(q=f"Loc {t} North")) == {f"{t}-001", f"{t}-003"}            # location name
    assert tags(get(q=f"Dept {t} Beta")) == {f"{t}-002"}                        # department holding it
    assert tags(get(q=f"Dept {t} Alpha")) == {f"{t}-001"}                       # holder employee's department
    assert tags(get(q=world["emp1"].split()[1])) == {f"{t}-001"}                # employee name (staff)

    # status text in q. The test DB may also hold the 1,200-device seed (TC-23/25/26 load it),
    # so this search can span several pages: read them all, not just page 1 (T-178).
    items, page = [], 1
    while True:
        body = get(q="Under maintenance", page=page).get_json()
        items += body["items"]
        if page >= body["pages"]:
            break
        page += 1
    assert len(items) == body["total"]
    assert f"{t}-003" in {i["asset_tag"] for i in items}
    assert {i["lifecycle_status"] for i in items} == {"Under maintenance"}


def test_TC09_filters_and_paging(signed_in, world):
    c, _ = signed_in("viewer")
    t = world["tok"]
    get = lambda **p: c.get("/api/equipment", query_string=p)

    assert tags(get(q=t, status="Under maintenance")) == {f"{t}-003"}
    assert tags(get(q=t, department_id=world["dept_b"])) == {f"{t}-002"}
    assert tags(get(q=t, department_id=world["dept_a"])) == {f"{t}-001"}
    assert tags(get(q=t, location_id=world["north"])) == {f"{t}-001", f"{t}-003"}

    p1 = get(q=t).get_json()
    assert (p1["total"], p1["page"], p1["page_size"], p1["pages"], len(p1["items"])) == (58, 1, 50, 2, 50)
    assert p1["total_all"] >= 58
    p2 = get(q=t, page=2).get_json()
    assert len(p2["items"]) == 8
    assert {i["asset_tag"] for i in p1["items"]}.isdisjoint({i["asset_tag"] for i in p2["items"]})
    assert get(q=t, page=3).get_json()["items"] == []


@pytest.mark.parametrize("params", [{"status": "Broken"}, {"page": "abc"}, {"department_id": "x"},
                                    {"location_id": "-1"}, {"q": "x" * 101}])
def test_TC09_invalid_search_parameters_return_400(signed_in, params):
    c, _ = signed_in("staff")
    r = c.get("/api/equipment", query_string=params)
    assert r.status_code == 400 and set(r.get_json()["fields"]) == set(params)


# ---------------------------------------------------------------- TC-04 (Privacy) viewer masking

def test_TC04_viewer_never_receives_employee_names(signed_in, world):
    c, _ = signed_in("viewer")
    t = world["tok"]
    names = (world["emp1"], world["emp2"], world["emp1"].split()[1])

    search = c.get("/api/equipment", query_string={"q": t})
    detail = c.get(f"/api/equipment/{t}-001")
    for r in (search, detail):
        assert r.status_code == 200
        body = r.get_data(as_text=True)
        assert not any(n in body for n in names), "employee name leaked to viewer"

    d = detail.get_json()
    assert d["holder"]["name"] == HIDDEN_NAME and "id" not in d["holder"]
    assert d["holder"]["department"] == f"Dept {t} Alpha"                    # department still shown
    assigned = next(h for h in d["history"] if h["event_type"] == "assigned")
    assert assigned["details"]["summary"] == HIDDEN_NAME
    assert assigned["details"]["changes"]["holder"]["after"] == {
        "type": "employee", "name": HIDDEN_NAME, "department": f"Dept {t} Alpha"}

    item = next(i for i in search.get_json()["items"] if i["asset_tag"] == f"{t}-001")
    assert item["holder"]["name"] == HIDDEN_NAME
    # department-held devices still name the department
    item2 = next(i for i in search.get_json()["items"] if i["asset_tag"] == f"{t}-002")
    assert item2["holder"]["name"] == f"Dept {t} Beta"


def test_TC04_viewer_search_by_employee_name_has_no_name_matches(signed_in, world):
    viewer, _ = signed_in("viewer")
    staff, _ = signed_in("staff")
    surname = world["emp1"].split()[1]
    assert viewer.get("/api/equipment", query_string={"q": surname}).get_json()["total"] == 0
    assert staff.get("/api/equipment", query_string={"q": surname}).get_json()["total"] == 1


def test_TC04_staff_sees_names_and_viewer_cannot_list_employees(signed_in, world):
    staff, _ = signed_in("staff")
    viewer, _ = signed_in("viewer")
    d = staff.get(f"/api/equipment/{world['tok']}-001").get_json()
    assert d["holder"]["name"] == world["emp1"] and d["holder"]["id"] == world["e1"]
    assert [h["event_type"] for h in d["history"]] == ["assigned", "created"]        # newest first
    assert viewer.get("/api/employees").status_code == 403
    assert viewer.get("/api/departments").status_code == 200
    assert viewer.get("/api/locations").status_code == 200
    emps = staff.get("/api/employees").get_json()["employees"]
    assert any(e["full_name"] == world["emp1"] for e in emps) and all("email" not in e for e in emps)


# ---------------------------------------------------------------- TC-05 (FR-01) create + edit

def test_TC05_create_with_all_fields(signed_in, world, conn):
    c, staff = signed_in("staff")
    tag = f"{world['tok']}-n05"
    r = c.post("/api/equipment", json=valid_body(tag.lower(), world["north"]))
    assert r.status_code == 201, r.get_json()
    rec = r.get_json()
    assert rec["asset_tag"] == tag.upper() and rec["lifecycle_status"] == "Available"
    assert rec["location"] == f"Loc {world['tok']} North" and rec["missing_fields"] == []
    assert count(conn, "SELECT COUNT(*) AS n FROM history_event WHERE asset_tag = %s", tag.upper()) == 1
    d = c.get(f"/api/equipment/{tag}").get_json()
    assert [(h["event_type"], h["actor"]) for h in d["history"]] == [("created", staff["username"])]
    assert d["history"][0]["details"]["after"]["serial_number"] == f"SER-{tag.lower()}"


def test_TC05_create_cannot_start_in_another_status(signed_in, world, conn):
    c, _ = signed_in("staff")
    tag = f"{world['tok']}-n05B"
    r = c.post("/api/equipment", json=valid_body(tag, world["north"], lifecycle_status="Assigned"))
    assert r.status_code == 400 and "lifecycle_status" in r.get_json()["fields"]
    assert count(conn, "SELECT COUNT(*) AS n FROM equipment WHERE asset_tag = %s", tag) == 0


def test_TC05_edit_writes_one_history_event(signed_in, world, conn):
    c, staff = signed_in("staff")
    tag = f"{world['tok']}-e05"
    assert c.post("/api/equipment", json=valid_body(tag, world["north"])).status_code == 201
    body = valid_body(tag, world["south"], condition="Fair", lifecycle_status="Available")
    r = c.put(f"/api/equipment/{tag}", json=body)
    assert r.status_code == 200, r.get_json()
    assert r.get_json()["location"] == f"Loc {world['tok']} South" and r.get_json()["condition"] == "Fair"
    hist = c.get(f"/api/equipment/{tag}").get_json()["history"]
    assert [h["event_type"] for h in hist] == ["updated", "created"]
    assert hist[0]["details"]["changes"] == {
        "condition": {"before": "New", "after": "Fair"},
        "location": {"before": f"Loc {world['tok']} North", "after": f"Loc {world['tok']} South"}}
    assert hist[0]["actor"] == staff["username"]

    # same values again: success, but nothing changed so no history event
    assert c.put(f"/api/equipment/{tag}", json=body).status_code == 200
    assert count(conn, "SELECT COUNT(*) AS n FROM history_event WHERE asset_tag = %s", tag) == 2


def test_TC05_edit_rules(signed_in, world, conn):
    c, _ = signed_in("admin")
    tag = f"{world['tok']}-e05B"
    assert c.post("/api/equipment", json=valid_body(tag, world["north"])).status_code == 201

    r = c.put(f"/api/equipment/{tag}", json=valid_body("OTHER-1", world["north"]))
    assert r.status_code == 400 and "asset_tag" in r.get_json()["fields"]
    r = c.put(f"/api/equipment/{tag}", json=valid_body(tag, world["north"], lifecycle_status="Retired"))
    assert r.status_code == 400 and "lifecycle_status" in r.get_json()["fields"]
    r = c.put(f"/api/equipment/{tag}", json=valid_body(tag, world["north"], purchase_date="2026-13-01"))
    assert r.status_code == 400 and "purchase_date" in r.get_json()["fields"]
    body = valid_body(tag, world["north"])
    del body["serial_number"]
    r = c.put(f"/api/equipment/{tag}", json=body)
    assert r.status_code == 400 and "serial_number" in r.get_json()["fields"]
    r = c.put(f"/api/equipment/{tag}", json=valid_body(tag, world["north"], serial=f"SN{world['tok']}001"))
    assert r.status_code == 409 and r.get_json()["error"] == "duplicate_serial_number"
    assert c.put("/api/equipment/NOPE-9999", json=valid_body("NOPE-9999", world["north"])).status_code == 404
    assert count(conn, "SELECT COUNT(*) AS n FROM history_event WHERE asset_tag = %s", tag) == 1  # only 'created'


def test_TC05_edit_completes_a_legacy_record(signed_in, world, conn):
    c, _ = signed_in("staff")
    tag = f"{world['tok']}-L05"
    with conn.cursor() as cur:  # imported legacy record: no serial, no warranty date
        cur.execute("INSERT INTO equipment (asset_tag, device_type, `condition`, purchase_date, lifecycle_status, "
                    "location_id) VALUES (%s, 'Printer', 'Good', '2024-03-01', 'Available', %s)", (tag, world["north"]))
    before = c.get(f"/api/equipment/{tag}").get_json()
    assert before["missing_fields"] == ["serial_number", "warranty_end_date"]
    r = c.put(f"/api/equipment/{tag}", json=valid_body(tag, world["north"], device_type="Printer",
                                                       condition="Good", purchase_date="2024-03-01"))
    assert r.status_code == 200 and r.get_json()["missing_fields"] == []


# ---------------------------------------------------------------- TC-06 (FR-01) each required field missing

REQUIRED = ["asset_tag", "device_type", "serial_number", "location_id", "condition", "purchase_date",
            "warranty_end_date"]


@pytest.mark.parametrize("how", ["absent", "empty", "null"])
@pytest.mark.parametrize("field", REQUIRED)
def test_TC06_missing_required_field_returns_400_and_saves_nothing(signed_in, world, conn, field, how):
    c, _ = signed_in("staff")
    tag = f"{world['tok']}-M{REQUIRED.index(field)}{how[0]}".upper()
    body = valid_body(tag, world["north"])
    if how == "absent":
        del body[field]
    else:
        body[field] = "" if how == "empty" else None
    before = count(conn, "SELECT COUNT(*) AS n FROM equipment")
    r = c.post("/api/equipment", json=body)
    assert r.status_code == 400
    err = r.get_json()
    assert err["error"] == "invalid_input" and list(err["fields"]) == [field] and field in err["message"]
    assert count(conn, "SELECT COUNT(*) AS n FROM equipment") == before
    assert count(conn, "SELECT COUNT(*) AS n FROM history_event WHERE asset_tag = %s", tag) == 0


def test_TC06_all_fields_missing_are_all_named(signed_in):
    c, _ = signed_in("staff")
    r = c.post("/api/equipment", json={})
    assert r.status_code == 400 and set(r.get_json()["fields"]) == set(REQUIRED)


# ---------------------------------------------------------------- TC-07 (FR-06) duplicates

def test_TC07_duplicate_tag_and_serial_return_409(signed_in, world, conn):
    c, _ = signed_in("staff")
    tag = f"{world['tok']}-D07"
    assert c.post("/api/equipment", json=valid_body(tag, world["north"], serial="DUP-SERIAL-" + world["tok"])).status_code == 201
    n_equipment = count(conn, "SELECT COUNT(*) AS n FROM equipment")
    n_history = count(conn, "SELECT COUNT(*) AS n FROM history_event")

    for dup_tag in (tag, tag.lower(), f"  {tag} "):
        r = c.post("/api/equipment", json=valid_body(dup_tag, world["north"], serial="OTHER-" + world["tok"]))
        assert r.status_code == 409 and r.get_json()["error"] == "duplicate_asset_tag", dup_tag
    r = c.post("/api/equipment", json=valid_body(f"{world['tok']}-D07B", world["north"],
                                                serial="DUP-SERIAL-" + world["tok"]))
    assert r.status_code == 409 and r.get_json()["error"] == "duplicate_serial_number"
    assert "Nothing was changed" in r.get_json()["message"]

    assert count(conn, "SELECT COUNT(*) AS n FROM equipment") == n_equipment
    assert count(conn, "SELECT COUNT(*) AS n FROM history_event") == n_history


# ---------------------------------------------------------------- TC-08 (FR-01) dates

@pytest.mark.parametrize("field", ["purchase_date", "warranty_end_date"])
@pytest.mark.parametrize("bad", ["2026/01/15", "15-01-2026", "2026-1-5", "2026-02-30", "yesterday", 20260115])
def test_TC08_invalid_date_format_returns_400(signed_in, world, conn, field, bad):
    c, _ = signed_in("staff")
    tag = f"{world['tok']}-BADDATE"
    r = c.post("/api/equipment", json=valid_body(tag, world["north"], **{field: bad}))
    assert r.status_code == 400 and list(r.get_json()["fields"]) == [field]
    assert count(conn, "SELECT COUNT(*) AS n FROM equipment WHERE asset_tag = %s", tag) == 0


def test_TC08_warranty_before_purchase_returns_400(signed_in, world, conn):
    c, _ = signed_in("staff")
    tag = f"{world['tok']}-W08"
    r = c.post("/api/equipment", json=valid_body(tag, world["north"], purchase_date="2026-05-01",
                                                warranty_end_date="2026-04-30"))
    assert r.status_code == 400 and list(r.get_json()["fields"]) == ["warranty_end_date"]
    assert count(conn, "SELECT COUNT(*) AS n FROM equipment WHERE asset_tag = %s", tag) == 0
    # same day is allowed
    r = c.post("/api/equipment", json=valid_body(tag, world["north"], purchase_date="2026-05-01",
                                                warranty_end_date="2026-05-01"))
    assert r.status_code == 201
