"""Phase 8: TC-26 (NFR-06) — data accuracy against the seed's reference list.

docs/reference_list.csv is written by backend/seed.py (asset tag, assigned user, department,
location, status for every device). 100 random tags are read back through the API as staff
and compared field by field.
"""
import csv
import json
import random
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REFERENCE = ROOT / "docs" / "reference_list.csv"
RESULTS = ROOT / "docs" / "results" / "tc26_reference.json"
SAMPLE, TARGET = 100, 95


def api_view(rec):
    h = rec["holder"]
    return {"assigned_user": h["name"] if h and h["type"] == "employee" else "",
            "department": (h or {}).get("department") or "",
            "location": rec["location"] or "",
            "status": rec["lifecycle_status"]}


def test_TC26_100_random_records_match_the_reference_list(seeded_db, signed_in):
    with open(REFERENCE, newline="", encoding="utf-8") as f:
        reference = {r["asset_tag"]: r for r in csv.DictReader(f)}
    assert len(reference) == 1200
    tags = random.Random(2026).sample(sorted(reference), SAMPLE)

    c, _ = signed_in("staff")
    mismatches = []
    for tag in tags:
        r = c.get(f"/api/equipment/{tag}")
        assert r.status_code == 200, tag
        got, want = api_view(r.get_json()), {k: reference[tag][k] for k in ("assigned_user", "department", "location", "status")}
        if got != want:
            mismatches.append({"asset_tag": tag, "expected": want, "api": got})

    matched = SAMPLE - len(mismatches)
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps({
        "test": "TC-26", "requirement": "NFR-06",
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sample_size": SAMPLE, "random_seed": 2026, "matched": matched, "target": TARGET,
        "fields_compared": ["assigned_user", "department", "location", "status"],
        "mismatches": mismatches, "sampled_tags": tags,
    }, indent=2) + "\n", encoding="utf-8")
    print(f"\nTC-26: {matched} of {SAMPLE} sampled records match the reference list (target >= {TARGET})")
    assert matched >= TARGET, mismatches
