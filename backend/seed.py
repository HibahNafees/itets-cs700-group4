"""Seed ITETS with deterministic, fully synthetic demo data.

    python backend/seed.py               # resets DB_NAME and loads demo data
    python backend/seed.py --database X  # same, into database X

WARNING: drops and recreates every table in the target database.

Everything is generated from a fixed random seed. Dates are relative to "today"
(so the 90-day warranty report always has content); set SEED_TODAY=YYYY-MM-DD in
.env to pin them as well. Inserts bypass API validation on purpose so that ~10%
"legacy imported" records can be incomplete.
"""
import argparse
import csv
import json
import os
import random
import secrets
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

from werkzeug.security import generate_password_hash

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db  # noqa: E402
import vault  # noqa: E402

RANDOM_SEED = 700  # CS 700
SEED_ACTOR = "seed"
REFERENCE_CSV = db.ROOT_DIR / "docs" / "reference_list.csv"

DEPARTMENTS = [
    ("Consulting", 120), ("Finance", 50), ("Human Resources", 25), ("Information Technology", 20),
    ("Legal", 35), ("Marketing", 40), ("Operations", 50), ("Sales", 60),
]  # (name, weight) — weights sum to 400 to roughly match headcount
LOCATIONS = [
    "HQ – Floor 2", "HQ – Floor 3", "HQ – Floor 4", "Riverside Office", "IT Storage Room", "Remote / Home Office",
]
FIRST_NAMES = """Maya Liam Ava Noah Sofia Ethan Isla Lucas Zara Mateo Chloe Omar Nina Felix Leah Jonah Priya
Hugo Elena Caleb Amara Rowan Talia Desmond Ines Marcus Freya Tobias Yara Silas Mira Andre Keira Dmitri Lena Rafael
Hana Victor Celia Jasper""".split()
LAST_NAMES = """Ortiz Brennan Okafor Lindqvist Haddad Moreau Tanaka Novak Castellano Abernathy Quint Varga Delacroix
Mbeki Fairweather Kowalczyk Arrowood Santangelo Whitlock Nakashima Petrov Ellsworth Iyer Bellamy Torvik Galloway
Achterberg Rasmussen Valdivia Holloway Szabo Calloway Marchetti Oyelaran Sorensen Blackwood Duarte Kessler Lachance Pemberton""".split()

# (device_type, tag prefix, count, serial prefix)
DEVICE_TYPES = [
    ("Laptop", "LAP", 420, "LT"), ("Desktop", "DSK", 150, "DT"), ("Monitor", "MON", 330, "MN"),
    ("Phone", "PHN", 200, "PH"), ("Docking station", "DOC", 70, "DK"), ("Printer", "PRN", 30, "PR"),
]
STATUS_COUNTS = {  # of 1,200: 60% / 30% / 5% / 3% / 2%
    "Assigned": 720, "Available": 360, "Under maintenance": 60, "Retired": 36, "Lost": 24,
}
LEGACY_FRACTION = 0.10
LEGACY_FIELDS = ["warranty_end_date", "purchase_date", "serial_number", "location_id"]
DEMO_USERS = [("admin.demo", "admin", "itets-demo-admin"),   # (username, role, vault slug)
              ("staff.demo", "staff", "itets-demo-staff"),
              ("viewer.demo", "viewer", "itets-demo-viewer")]
MIN_PASSWORD_LENGTH = 10


def seed_today():
    raw = os.environ.get("SEED_TODAY", "").strip()
    return date.fromisoformat(raw) if raw else date.today()


def at(d, rng):
    """A datetime on day d during office hours."""
    return datetime.combine(d, time(rng.randint(8, 17), rng.randint(0, 59), rng.randint(0, 59)))


def jdump(obj):
    return json.dumps(obj, default=str, ensure_ascii=False)


def build(rng, today):
    """Generate all rows in memory. Returns a dict of lists ready for executemany."""
    departments = [(i + 1, name) for i, (name, _) in enumerate(DEPARTMENTS)]
    dept_weights = [w for _, w in DEPARTMENTS]
    locations = [(i + 1, name) for i, name in enumerate(LOCATIONS)]
    loc_ids = [lid for lid, _ in locations]
    storage_id = LOCATIONS.index("IT Storage Room") + 1

    # 400 employees, unique invented first/last combinations, @example.com work emails
    pairs = rng.sample([(f, l) for f in FIRST_NAMES for l in LAST_NAMES], 400)
    employees = []
    for i, (first, last) in enumerate(pairs, start=1):
        dept_id = rng.choices([d for d, _ in departments], weights=dept_weights)[0]
        active = rng.random() > 0.02  # a few leavers
        employees.append((i, f"{first} {last}", f"{first.lower()}.{last.lower()}@example.com", dept_id, active))
    active_emps = [e for e in employees if e[4]]
    dept_name = dict(departments)
    loc_name = dict(locations)

    statuses = [s for s, n in STATUS_COUNTS.items() for _ in range(n)]
    rng.shuffle(statuses)
    tags = [(dtype, f"{prefix}-{n:04d}", sprefix)
            for dtype, prefix, count, sprefix in DEVICE_TYPES for n in range(1, count + 1)]
    assert len(tags) == len(statuses) == 1200
    legacy_tags = set(rng.sample([t for _, t, _ in tags], int(len(tags) * LEGACY_FRACTION)))

    # latest timestamp any seeded event may have: end of yesterday's office day (never in the future)
    cutoff = datetime.combine(today - timedelta(days=1), time(17, 0))
    equipment, assignments, history, reference = [], [], [], []
    serials = set()
    for (dtype, tag, sprefix), status in zip(tags, statuses):
        while True:
            serial = sprefix + "".join(rng.choices("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789", k=10))
            if serial not in serials:
                serials.add(serial)
                break
        # warranty end spread from 2 years ago to 3 years ahead
        warranty_end = today + timedelta(days=rng.randint(-730, 1095))
        purchase = warranty_end - timedelta(days=365 * rng.choice([1, 2, 3]))
        if purchase >= today:
            purchase = today - timedelta(days=rng.randint(14, 120))
        if status == "Retired":
            condition = rng.choice(["Fair", "Poor", "Poor"])
        else:
            condition = rng.choices(["New", "Good", "Fair", "Poor"], weights=[15, 55, 22, 8])[0]
        location_id = storage_id if status == "Under maintenance" else rng.choice(loc_ids)

        row = {"asset_tag": tag, "serial_number": serial, "device_type": dtype, "condition": condition,
               "purchase_date": purchase, "warranty_end_date": warranty_end,
               "lifecycle_status": status, "location_id": location_id}
        legacy = tag in legacy_tags
        if legacy:
            for field in rng.sample(LEGACY_FIELDS, rng.choice([1, 2])):
                row[field] = None

        created = at((row["purchase_date"] or purchase) + timedelta(days=rng.randint(1, 10)), rng)
        created = min(created, cutoff - timedelta(hours=2))
        last_change = created

        def snapshot(r):
            return {k: r[k] for k in ("asset_tag", "serial_number", "device_type", "condition", "purchase_date",
                                      "warranty_end_date", "lifecycle_status")} | \
                   {"location": loc_name.get(r["location_id"])}

        if legacy:
            missing = [f for f in LEGACY_FIELDS if row[f] is None]
            history.append((tag, "imported", jdump({
                "actor": SEED_ACTOR, "summary": "Imported from spreadsheet",
                "note": "imported from spreadsheet", "missing_fields": missing,
                "before": None, "after": snapshot(row)}), SEED_ACTOR, created))
        else:
            history.append((tag, "created", jdump({
                "actor": SEED_ACTOR, "summary": "Record created",
                "before": None, "after": snapshot(row | {"lifecycle_status": "Available"})}), SEED_ACTOR, created))
            if status in ("Under maintenance", "Retired", "Lost"):
                last_change = min(cutoff, created + timedelta(days=rng.randint(1, max(1, (cutoff - created).days))))
                history.append((tag, "status_changed", jdump({
                    "actor": SEED_ACTOR, "summary": f"Status changed from Available to {status}",
                    "changes": {"lifecycle_status": {"before": "Available", "after": status}},
                    "note": "Seeded status"}), SEED_ACTOR, last_change))

        assigned_name, assigned_dept = "", ""
        if status == "Assigned":
            assigned_at = created + timedelta(hours=rng.randint(2, 24 * 60))
            assigned_at = min(assigned_at, cutoff)
            last_change = assigned_at
            if dtype == "Printer" or rng.random() < 0.08:
                dept_id = rng.choices([d for d, _ in departments], weights=dept_weights)[0]
                assignments.append((tag, None, dept_id, assigned_at, "staff.demo"))
                holder = {"type": "department", "id": dept_id, "name": dept_name[dept_id]}
                assigned_dept = dept_name[dept_id]
            else:
                emp = rng.choice(active_emps)
                assignments.append((tag, emp[0], None, assigned_at, "staff.demo"))
                holder = {"type": "employee", "id": emp[0], "name": emp[1], "department": dept_name[emp[3]]}
                assigned_name, assigned_dept = emp[1], dept_name[emp[3]]
            history.append((tag, "assigned", jdump({
                "actor": "staff.demo", "summary": f"Assigned to {holder['name']}",
                "changes": {"lifecycle_status": {"before": "Available", "after": "Assigned"},
                            "holder": {"before": None, "after": holder}}}), "staff.demo", assigned_at))

        equipment.append((tag, row["serial_number"], dtype, condition, row["purchase_date"],
                          row["warranty_end_date"], status, row["location_id"], created, last_change))
        reference.append({"asset_tag": tag, "assigned_user": assigned_name, "department": assigned_dept,
                          "location": loc_name.get(row["location_id"], ""), "status": status})

    return {"departments": departments, "locations": locations, "employees": employees,
            "equipment": equipment, "assignments": assignments, "history": history,
            "reference": reference, "legacy_count": len(legacy_tags)}


def demo_passwords():
    """Demo passwords from the vault (or env override); generate any that are missing."""
    result, generated = {}, []
    for username, role, slug in DEMO_USERS:
        pw = vault.secret(slug, "password", required=False)
        if not pw:
            pw = secrets.token_urlsafe(12)
            generated.append((username, slug, pw))
        elif len(pw) < MIN_PASSWORD_LENGTH:
            sys.exit(f"Password for {username} ({slug}) must be at least {MIN_PASSWORD_LENGTH} characters.")
        result[username] = pw
    return result, generated


def load(conn, data, passwords):
    with conn.cursor() as cur:
        cur.executemany("INSERT INTO department (id, name) VALUES (%s, %s)", data["departments"])
        cur.executemany("INSERT INTO location (id, name) VALUES (%s, %s)", data["locations"])
        cur.executemany("INSERT INTO employee (id, full_name, email, department_id, active) VALUES (%s, %s, %s, %s, %s)",
                        data["employees"])
        cur.executemany(
            "INSERT INTO equipment (asset_tag, serial_number, device_type, `condition`, purchase_date, "
            "warranty_end_date, lifecycle_status, location_id, created_at, updated_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)", data["equipment"])
        cur.executemany("INSERT INTO assignment (asset_tag, employee_id, department_id, assigned_at, assigned_by) "
                        "VALUES (%s, %s, %s, %s, %s)", data["assignments"])
        cur.executemany("INSERT INTO history_event (asset_tag, event_type, details, actor, created_at) "
                        "VALUES (%s, %s, %s, %s, %s)", data["history"])
        for username, role, _ in DEMO_USERS:
            cur.execute("INSERT INTO app_user (username, password_hash, role, active) VALUES (%s, %s, %s, TRUE)",
                        (username, generate_password_hash(passwords[username]), role))
            cur.execute("INSERT INTO audit_log (actor, action, target) VALUES (%s, %s, %s)",
                        (SEED_ACTOR, "user_created", f"{username} (role={role})"))
    conn.commit()


def write_reference_csv(rows, path=REFERENCE_CSV):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["asset_tag", "assigned_user", "department", "location", "status"])
        w.writeheader()
        w.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--database", help="target database (default: DB_NAME from .env)")
    ap.add_argument("--no-reference-csv", action="store_true", help="do not write docs/reference_list.csv")
    args = ap.parse_args(argv)

    today = seed_today()
    passwords, generated = demo_passwords()
    data = build(random.Random(RANDOM_SEED), today)

    db.reset_schema(args.database)
    conn = db.connect(args.database, role="admin")  # seeding uses the admin account
    try:
        load(conn, data, passwords)
    finally:
        conn.close()
    if not args.no_reference_csv:
        write_reference_csv(data["reference"])

    target = args.database or db.default_database()
    print(f"Seeded '{target}' (today={today}): {len(data['departments'])} departments, "
          f"{len(data['locations'])} locations, {len(data['employees'])} employees, "
          f"{len(data['equipment'])} devices ({data['legacy_count']} legacy imported), "
          f"{len(data['assignments'])} active assignments, {len(data['history'])} history events.")
    if not args.no_reference_csv:
        print(f"Wrote {REFERENCE_CSV.relative_to(db.ROOT_DIR)}")
    if generated:
        print("\nGenerated demo passwords (shown ONCE — store them in the vault to keep them across re-seeds):")
        for username, slug, pw in generated:
            print(f"  {username:12s} vault slug {slug}: {pw}")


if __name__ == "__main__":
    main()
