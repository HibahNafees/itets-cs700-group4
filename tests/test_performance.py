"""Phase 6: TC-23 (NFR-04) — search response time over the 1,200-record seed.

Seeds the TEST database with backend/seed.py (same data as the demo), starts the app on
a real threaded HTTP server, and times 20 different searches end to end over HTTP.
The numbers are printed and written to docs/results/tc23_search_timing.json for the
test report.
"""
import json
import platform
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

import pytest

import seed
from conftest import http_opener, http_post, http_request

RESULTS = Path(__file__).resolve().parent.parent / "docs" / "results" / "tc23_search_timing.json"
LIMIT_S = 3.0


@pytest.fixture
def seeded_db(test_db_name, capsys):
    seed.main(["--database", test_db_name, "--no-reference-csv"])
    capsys.readouterr()  # keep the seed's summary out of the test output
    return test_db_name


def queries(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT serial_number FROM equipment WHERE asset_tag = 'LAP-0142'")
        serial = cur.fetchone()["serial_number"]
        cur.execute("SELECT p.full_name FROM assignment a JOIN employee p ON p.id = a.employee_id "
                    "WHERE a.returned_at IS NULL ORDER BY a.id LIMIT 1")
        name = cur.fetchone()["full_name"]
        cur.execute("SELECT id FROM department WHERE name = 'Finance'")
        finance = cur.fetchone()["id"]
        cur.execute("SELECT id FROM location WHERE name = 'Riverside Office'")
        riverside = cur.fetchone()["id"]
    surname = name.split()[-1]
    return [  # (label, role, params)
        ("exact tag", "staff", {"q": "LAP-0142"}),
        ("tag prefix", "staff", {"q": "LAP"}),
        ("serial fragment", "staff", {"q": serial[:7]}),
        ("device type", "staff", {"q": "Monitor"}),
        ("department name", "staff", {"q": "Finance"}),
        ("location fragment", "staff", {"q": "HQ"}),
        ("location name", "staff", {"q": "Riverside Office"}),
        ("status text", "staff", {"q": "Under maintenance"}),
        ("status text 2", "staff", {"q": "Lost"}),
        ("employee surname", "staff", {"q": surname}),
        ("employee full name", "staff", {"q": name}),
        ("status filter", "staff", {"status": "Assigned"}),
        ("status filter, page 5", "staff", {"status": "Available", "page": 5}),
        ("department filter", "staff", {"department_id": finance}),
        ("location filter", "staff", {"location_id": riverside}),
        ("combined q + filters", "staff", {"q": "Laptop", "status": "Assigned", "department_id": finance}),
        ("no match", "staff", {"q": "zzzz-no-such-thing"}),
        ("injection string", "staff", {"q": "' OR 1=1 -- "}),
        ("last page, no filter", "staff", {"page": 24}),
        ("broad single letter (viewer)", "viewer", {"q": "a"}),
    ]


def test_TC23_search_performance_on_1200_records(seeded_db, live_server, make_user, conn):
    sessions = {}
    for role in ("staff", "viewer"):
        user = make_user(role)
        o = http_opener()
        assert http_post(o, live_server + "/api/login", {"username": user["username"],
                                                          "password": user["password"]})[0] == 200
        sessions[role] = o
    code, body = http_request(sessions["staff"], live_server + "/api/equipment")
    assert code == 200 and body["total_all"] == 1200            # the full seed is loaded

    rows = []
    for label, role, params in queries(conn):
        url = f"{live_server}/api/equipment?{urlencode(params)}"
        t0 = time.perf_counter()
        code, body = http_request(sessions[role], url)
        ms = (time.perf_counter() - t0) * 1000
        assert code == 200, (label, body)
        rows.append({"label": label, "role": role, "params": params, "ms": round(ms, 1),
                     "total": body["total"], "returned": len(body["items"])})

    times = [r["ms"] for r in rows]
    result = {
        "test": "TC-23", "requirement": "NFR-04",
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "records": 1200, "queries": len(rows), "limit_ms": LIMIT_S * 1000,
        "median_ms": round(statistics.median(times), 1), "max_ms": round(max(times), 1),
        "min_ms": round(min(times), 1),
        "method": "end-to-end HTTP over localhost to a threaded Werkzeug server; one request per query; "
                  "time includes auth check, count query, page query and JSON encoding",
        "environment": {"python": platform.python_version(), "os": platform.platform()},
        "results": rows,
    }
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    print(f"\nTC-23: {len(rows)} searches over 1,200 records (limit {LIMIT_S:.0f} s each)")
    for r in rows:
        print(f"  {r['ms']:7.1f} ms  {r['total']:5d} hits  [{r['role']}] {r['label']}: {r['params']}")
    print(f"TC-23 median {result['median_ms']} ms, max {result['max_ms']} ms, min {result['min_ms']} ms "
          f"-> written to {RESULTS.relative_to(RESULTS.parent.parent.parent)}")

    assert len(rows) == 20 and len({json.dumps(r["params"], sort_keys=True) for r in rows}) == 20
    assert max(times) < LIMIT_S * 1000
