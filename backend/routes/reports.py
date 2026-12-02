"""Reports (all signed-in roles).

    GET /api/reports/inventory              counts by status, device type and holder department
    GET /api/reports/warranty?days=90       active devices whose warranty ends within N days (1-365)
    GET /api/reports/missing-fields         incomplete active (not Retired) records + completeness %

"Active" for the warranty report = not Retired and not Lost (brief TC-19).
"Active" for the missing-fields report = not Retired (brief §6).
Viewers get holder names masked like everywhere else.
"""
from flask import Blueprint, jsonify, request

from auth import login_required
from db import get_db
from equipment_model import SELECT_EQUIPMENT, STATUSES, iso, missing_fields, to_json
from errors import invalid_fields
from routes.equipment import can_see_names

bp = Blueprint("reports", __name__, url_prefix="/api/reports")

NOT_RECORDED = "(not recorded)"
NOT_ASSIGNED = "Not assigned"


@bp.get("/inventory")
@login_required()
def inventory():
    with get_db().cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM equipment")
        total = cur.fetchone()["n"]
        cur.execute("SELECT lifecycle_status AS status, COUNT(*) AS n FROM equipment GROUP BY lifecycle_status")
        by_status = {r["status"]: r["n"] for r in cur.fetchall()}
        cur.execute("SELECT device_type, COUNT(*) AS n FROM equipment GROUP BY device_type ORDER BY device_type")
        by_type = [{"device_type": r["device_type"] or NOT_RECORDED, "count": r["n"]} for r in cur.fetchall()]
        # department = the department a device is assigned to, or its assigned employee's department
        cur.execute("""
            SELECT d.id AS department_id, d.name AS department, COUNT(h.asset_tag) AS n
            FROM department d
            LEFT JOIN (SELECT a.asset_tag, COALESCE(a.department_id, p.department_id) AS dept_id
                       FROM assignment a LEFT JOIN employee p ON p.id = a.employee_id
                       WHERE a.returned_at IS NULL) h ON h.dept_id = d.id
            GROUP BY d.id, d.name ORDER BY d.name""")
        by_dept = [{"department_id": r["department_id"], "department": r["department"], "count": r["n"]}
                   for r in cur.fetchall()]
    assigned_total = sum(d["count"] for d in by_dept)
    by_dept.append({"department_id": None, "department": NOT_ASSIGNED, "count": total - assigned_total})
    return jsonify({
        "total": total,
        "by_status": [{"status": s, "count": by_status.get(s, 0)} for s in STATUSES],
        "by_device_type": by_type,
        "by_department": by_dept,
    })


@bp.get("/warranty")
@login_required()
def warranty():
    raw = request.args.get("days", "90").strip()
    if not raw.isdigit() or not 1 <= int(raw) <= 365:
        invalid_fields({"days": "Days must be a whole number from 1 to 365."})
    days = int(raw)
    with get_db().cursor() as cur:
        cur.execute("SELECT CURDATE() AS today")
        today = cur.fetchone()["today"]
        cur.execute(SELECT_EQUIPMENT +
                    " WHERE e.lifecycle_status NOT IN ('Retired', 'Lost')"
                    " AND e.warranty_end_date BETWEEN CURDATE() AND CURDATE() + INTERVAL %s DAY"
                    " ORDER BY e.warranty_end_date, e.asset_tag", (days,))
        rows = cur.fetchall()
    names = can_see_names()
    items = [{**to_json(r, names), "days_left": (r["warranty_end_date"] - today).days} for r in rows]
    return jsonify({"days": days, "today": iso(today), "count": len(items), "items": items})


@bp.get("/missing-fields")
@login_required()
def missing():
    with get_db().cursor() as cur:
        cur.execute(SELECT_EQUIPMENT + " WHERE e.lifecycle_status <> 'Retired' ORDER BY e.asset_tag")
        rows = cur.fetchall()
    names = can_see_names()
    incomplete = []
    for r in rows:
        gaps = missing_fields(r)
        if gaps:
            rec = to_json(r, names)
            incomplete.append({k: rec[k] for k in ("asset_tag", "device_type", "lifecycle_status", "location",
                                                   "holder")} | {"missing_fields": gaps})
    active = len(rows)
    complete = active - len(incomplete)
    return jsonify({
        "active_count": active,
        "complete_count": complete,
        "incomplete_count": len(incomplete),
        "completeness_pct": round(complete * 100 / active, 1) if active else 100.0,
        "items": incomplete,
    })
