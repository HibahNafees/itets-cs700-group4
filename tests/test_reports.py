"""Phase 5: reports — TC-18 inventory, TC-19 warranty, TC-20 missing fields.

Each test starts from an EMPTY database (fresh_db) and builds a small hand-designed
fixture, so every expected number below is written out by hand, not computed by the
code under test.
"""
from datetime import timedelta

import pytest

from equipment_model import HIDDEN_NAME

FULL = object()  # marker: "use a normal value"


@pytest.fixture
def org(fresh_db, conn):
    """Departments Finance + Legal, location HQ, employee Ana Quill (Finance)."""
    o = {}
    with conn.cursor() as cur:
        for key, name in (("finance", "Finance"), ("legal", "Legal")):
            cur.execute("INSERT INTO department (name) VALUES (%s)", (name,))
            o[key] = cur.lastrowid
        cur.execute("INSERT INTO location (name) VALUES ('HQ')")
        o["hq"] = cur.lastrowid
        cur.execute("INSERT INTO employee (full_name, email, department_id) VALUES "
                    "('Ana Quill', 'ana.quill@example.com', %s)", (o["finance"],))
        o["ana"] = cur.lastrowid
        cur.execute("SELECT CURDATE() AS d")
        o["today"] = cur.fetchone()["d"]
    return o


def add(conn, org, tag, status="Available", device_type="Laptop", serial=FULL, location=FULL, condition="Good",
        purchase=FULL, warranty=FULL, holder=None):
    """Insert one device directly (like an import). holder: None, 'ana' or 'legal'."""
    today = org["today"]
    vals = (tag, f"SN-{tag}" if serial is FULL else serial, device_type, condition,
            today - timedelta(days=400) if purchase is FULL else purchase,
            today + timedelta(days=700) if warranty is FULL else warranty,
            status, org["hq"] if location is FULL else location)
    with conn.cursor() as cur:
        cur.execute("INSERT INTO equipment (asset_tag, serial_number, device_type, `condition`, purchase_date, "
                    "warranty_end_date, lifecycle_status, location_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", vals)
        if holder == "ana":
            cur.execute("INSERT INTO assignment (asset_tag, employee_id, assigned_by) VALUES (%s, %s, 't')",
                        (tag, org["ana"]))
        elif holder == "legal":
            cur.execute("INSERT INTO assignment (asset_tag, department_id, assigned_by) VALUES (%s, %s, 't')",
                        (tag, org["legal"]))


# ---------------------------------------------------------------- TC-18 (FR-05) inventory

def test_TC18_inventory_counts_add_up_to_total(org, conn, signed_in):
    add(conn, org, "LAP-1")
    add(conn, org, "LAP-2", "Assigned", holder="ana")
    add(conn, org, "LAP-3", "Assigned", holder="legal")
    add(conn, org, "MON-1", "Under maintenance", "Monitor")
    add(conn, org, "MON-2", "Retired", "Monitor")
    add(conn, org, "PHN-1", "Lost", "Phone")
    add(conn, org, "PHN-2", "Available", "Phone")
    add(conn, org, "OLD-1", "Available", None)                 # legacy record without a device type
    c, _ = signed_in("viewer")
    r = c.get("/api/reports/inventory").get_json()

    assert r["total"] == 8
    assert r["by_status"] == [{"status": "Available", "count": 3}, {"status": "Assigned", "count": 2},
                              {"status": "Under maintenance", "count": 1}, {"status": "Retired", "count": 1},
                              {"status": "Lost", "count": 1}]
    assert {d["device_type"]: d["count"] for d in r["by_device_type"]} == {
        "Laptop": 3, "Monitor": 2, "Phone": 2, "(not recorded)": 1}
    assert {d["department"]: d["count"] for d in r["by_department"]} == {
        "Finance": 1, "Legal": 1, "Not assigned": 6}
    for key in ("by_status", "by_device_type", "by_department"):
        assert sum(x["count"] for x in r[key]) == r["total"], key


def test_TC18_inventory_follows_api_changes(org, conn, signed_in):
    add(conn, org, "LAP-9")
    c, _ = signed_in("staff")
    count = lambda status: next(s["count"] for s in c.get("/api/reports/inventory").get_json()["by_status"]
                                if s["status"] == status)
    assert (count("Available"), count("Assigned")) == (1, 0)
    assert c.post("/api/equipment/LAP-9/assign", json={"employee_id": org["ana"]}).status_code == 200
    assert (count("Available"), count("Assigned")) == (0, 1)
    r = c.get("/api/reports/inventory").get_json()
    assert sum(s["count"] for s in r["by_status"]) == r["total"] == 1


# ---------------------------------------------------------------- TC-19 (FR-08) warranty

@pytest.fixture
def warranty_world(org, conn):
    t = org["today"]
    d = lambda n: t + timedelta(days=n)
    add(conn, org, "W-PAST", warranty=d(-1), purchase=d(-800))       # already expired: out
    add(conn, org, "W-TODAY", warranty=d(0), purchase=d(-800))       # ends today: in
    add(conn, org, "W-30", "Assigned", warranty=d(30), purchase=d(-800), holder="ana")
    add(conn, org, "W-31", "Under maintenance", warranty=d(31), purchase=d(-800))
    add(conn, org, "W-90", warranty=d(90), purchase=d(-800))
    add(conn, org, "W-91", warranty=d(91), purchase=d(-800))
    add(conn, org, "W-RET", "Retired", warranty=d(10), purchase=d(-800))   # excluded status
    add(conn, org, "W-LOST", "Lost", warranty=d(10), purchase=d(-800))     # excluded status
    add(conn, org, "W-NULL", warranty=None)                                  # no date: out
    return org


@pytest.mark.parametrize("days,expected", [
    (None, ["W-TODAY", "W-30", "W-31", "W-90"]),          # default is 90
    (1, ["W-TODAY"]),
    (30, ["W-TODAY", "W-30"]),
    (90, ["W-TODAY", "W-30", "W-31", "W-90"]),
    (365, ["W-TODAY", "W-30", "W-31", "W-90", "W-91"]),
])
def test_TC19_warranty_report_includes_exactly_devices_ending_within_n_days(warranty_world, signed_in, days, expected):
    c, _ = signed_in("staff")
    r = c.get("/api/reports/warranty", query_string={} if days is None else {"days": days})
    assert r.status_code == 200
    body = r.get_json()
    assert body["days"] == (days or 90) and body["count"] == len(expected)
    assert [i["asset_tag"] for i in body["items"]] == expected             # soonest first
    left = {"W-TODAY": 0, "W-30": 30, "W-31": 31, "W-90": 90, "W-91": 91}
    assert all(i["days_left"] == left[i["asset_tag"]] for i in body["items"])


@pytest.mark.parametrize("days", ["0", "366", "-5", "abc", "1.5", "", "9999999999"])
def test_TC19_days_outside_1_to_365_returns_400(signed_in, days):
    c, _ = signed_in("viewer")
    r = c.get("/api/reports/warranty", query_string={"days": days})
    assert r.status_code == 400 and list(r.get_json()["fields"]) == ["days"]


def test_TC19_viewer_sees_masked_holder(warranty_world, signed_in):
    c, _ = signed_in("viewer")
    r = c.get("/api/reports/warranty", query_string={"days": 30})
    assert "Ana Quill" not in r.get_data(as_text=True)
    w30 = next(i for i in r.get_json()["items"] if i["asset_tag"] == "W-30")
    assert w30["holder"]["name"] == HIDDEN_NAME and w30["holder"]["department"] == "Finance"


# ---------------------------------------------------------------- TC-20 (FR-09) missing fields

def test_TC20_missing_fields_report_and_completeness_pct(org, conn, signed_in):
    # 11 active (not Retired) records, 6 of them complete; 2 Retired records are ignored.
    add(conn, org, "A01")                                                    # complete
    add(conn, org, "A02", "Assigned", holder="ana")                         # complete
    add(conn, org, "A03", "Assigned", holder="legal")                       # complete
    add(conn, org, "A04", "Lost")                                            # complete (Lost is still active)
    add(conn, org, "A05", "Under maintenance")                               # complete
    add(conn, org, "A06")                                                    # complete
    add(conn, org, "B01", serial=None)                                       # missing serial
    add(conn, org, "B02", purchase=None, warranty=None)                      # missing both dates
    add(conn, org, "B03", "Assigned")                                        # Assigned but no holder
    add(conn, org, "B04", "Under maintenance", location=None)                 # missing location
    add(conn, org, "B05", device_type=None, condition=None)                  # missing type + condition
    add(conn, org, "R01", "Retired", serial=None)                            # incomplete but Retired: ignored
    add(conn, org, "R02", "Retired")                                         # Retired: not in denominator

    c, _ = signed_in("viewer")
    r = c.get("/api/reports/missing-fields").get_json()

    # hand calculation: complete / active = 6 / 11 = 54.5454...% -> 54.5
    assert (r["active_count"], r["complete_count"], r["incomplete_count"]) == (11, 6, 5)
    assert r["completeness_pct"] == 54.5
    assert {i["asset_tag"]: i["missing_fields"] for i in r["items"]} == {
        "B01": ["serial_number"],
        "B02": ["purchase_date", "warranty_end_date"],
        "B03": ["holder"],
        "B04": ["location"],
        "B05": ["device_type", "condition"],
    }


def test_TC20_fixing_a_record_raises_completeness(org, conn, signed_in):
    add(conn, org, "C01")
    add(conn, org, "C02", serial=None)
    c, _ = signed_in("staff")
    before = c.get("/api/reports/missing-fields").get_json()
    assert (before["completeness_pct"], [i["asset_tag"] for i in before["items"]]) == (50.0, ["C02"])
    rec = c.get("/api/equipment/C02").get_json()
    body = {k: rec[k] for k in ("device_type", "condition", "purchase_date", "warranty_end_date", "location_id")}
    assert c.put("/api/equipment/C02", json={**body, "serial_number": "SN-C02-FIXED"}).status_code == 200
    after = c.get("/api/reports/missing-fields").get_json()
    assert (after["completeness_pct"], after["items"]) == (100.0, [])


def test_TC20_empty_inventory_is_100_percent(fresh_db, signed_in):
    c, _ = signed_in("viewer")
    r = c.get("/api/reports/missing-fields").get_json()
    assert (r["active_count"], r["completeness_pct"], r["items"]) == (0, 100.0, [])
