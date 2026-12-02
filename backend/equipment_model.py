"""Shared equipment query, JSON shaping, completeness and viewer masking.

History `details` format (written by seed.py and the API):
    {"actor": <username>, "summary": <sentence>, "before": {...}|None, "after": {...}|None,
     "changes": {field: {"before": x, "after": y}}, "note": ...}
A current or past holder is always an object {"type": "employee", "id", "name", "department"}
or {"type": "department", "id", "name"}. mask_details() relies on this to hide employee names.
"""
import json
from datetime import date, datetime

HIDDEN_NAME = "Assigned (name hidden)"
STATUSES = ("Available", "Assigned", "Under maintenance", "Retired", "Lost")
CONDITIONS = ("New", "Good", "Fair", "Poor")

# The nine required fields (record completeness), in display order.
NINE_FIELDS = ("asset_tag", "device_type", "serial_number", "holder", "location", "condition",
               "purchase_date", "warranty_end_date", "lifecycle_status")

# One row per device, with its location, active assignment and the holder's department.
# Department = the department the device is assigned to, or the assigned employee's department.
SELECT_EQUIPMENT = """
SELECT e.asset_tag, e.serial_number, e.device_type, e.`condition`, e.purchase_date, e.warranty_end_date,
       e.lifecycle_status, e.location_id, l.name AS location_name, e.created_at, e.updated_at,
       a.id AS assignment_id, a.employee_id, a.assigned_at, a.assigned_by,
       p.full_name AS employee_name, d.id AS holder_department_id, d.name AS holder_department_name
FROM equipment e
LEFT JOIN location l   ON l.id = e.location_id
LEFT JOIN assignment a ON a.active_tag = e.asset_tag
LEFT JOIN employee p   ON p.id = a.employee_id
LEFT JOIN department d ON d.id = COALESCE(a.department_id, p.department_id)
"""


def iso(v):
    return v.isoformat() if isinstance(v, (date, datetime)) else v


def holder_of(row, can_see_names):
    if not row.get("assignment_id"):
        return None
    if row["employee_id"]:
        h = {"type": "employee", "id": row["employee_id"], "name": row["employee_name"],
             "department_id": row["holder_department_id"], "department": row["holder_department_name"]}
        if not can_see_names:
            h = {"type": "employee", "name": HIDDEN_NAME,
                 "department_id": row["holder_department_id"], "department": row["holder_department_name"]}
    else:
        h = {"type": "department", "id": row["holder_department_id"], "name": row["holder_department_name"],
             "department_id": row["holder_department_id"], "department": row["holder_department_name"]}
    h["assigned_at"] = iso(row["assigned_at"])
    h["assigned_by"] = row["assigned_by"]
    return h


def missing_fields(row):
    """Names (from NINE_FIELDS) that are empty. The holder only counts when the status is Assigned."""
    present = {
        "asset_tag": row["asset_tag"], "device_type": row["device_type"], "serial_number": row["serial_number"],
        "holder": row.get("assignment_id") if row["lifecycle_status"] == "Assigned" else True,
        "location": row["location_id"], "condition": row["condition"], "purchase_date": row["purchase_date"],
        "warranty_end_date": row["warranty_end_date"], "lifecycle_status": row["lifecycle_status"],
    }
    return [f for f in NINE_FIELDS if present[f] in (None, "")]


def to_json(row, can_see_names):
    return {
        "asset_tag": row["asset_tag"], "serial_number": row["serial_number"], "device_type": row["device_type"],
        "condition": row["condition"], "purchase_date": iso(row["purchase_date"]),
        "warranty_end_date": iso(row["warranty_end_date"]), "lifecycle_status": row["lifecycle_status"],
        "location_id": row["location_id"], "location": row["location_name"],
        "holder": holder_of(row, can_see_names),
        "missing_fields": missing_fields(row),
        "created_at": iso(row["created_at"]), "updated_at": iso(row["updated_at"]),
    }


def snapshot(rec, location_name):
    """The record's own fields, as stored in history 'before'/'after'."""
    return {"asset_tag": rec["asset_tag"], "serial_number": rec["serial_number"], "device_type": rec["device_type"],
            "condition": rec["condition"], "purchase_date": iso(rec["purchase_date"]),
            "warranty_end_date": iso(rec["warranty_end_date"]), "lifecycle_status": rec["lifecycle_status"],
            "location": location_name}


def mask_details(details):
    """Viewer copy of history details: employee holders lose name and id, and their names are
    removed from every string in the event (e.g. the summary)."""
    names = set()

    def strip_holders(node):
        if isinstance(node, dict):
            if node.get("type") == "employee":
                if node.get("name") and node["name"] != HIDDEN_NAME:
                    names.add(node["name"])
                return {k: (HIDDEN_NAME if k == "name" else strip_holders(v))
                        for k, v in node.items() if k not in ("id", "employee_id", "email")}
            return {k: strip_holders(v) for k, v in node.items()}
        if isinstance(node, list):
            return [strip_holders(v) for v in node]
        return node

    def scrub(node):
        if isinstance(node, dict):
            return {k: scrub(v) for k, v in node.items()}
        if isinstance(node, list):
            return [scrub(v) for v in node]
        if isinstance(node, str):
            for n in sorted(names, key=len, reverse=True):
                node = node.replace(f"Assigned to {n}", HIDDEN_NAME)  # reads better than "Assigned to Assigned ..."
                node = node.replace(f"Returned from {n}", "Returned (name hidden)")
                node = node.replace(n, HIDDEN_NAME)
        return node

    return scrub(strip_holders(details))


def history_json(row, can_see_names):
    details = row["details"]
    if isinstance(details, (str, bytes)):
        details = json.loads(details)
    if not can_see_names:
        details = mask_details(details)
    return {"id": row["id"], "event_type": row["event_type"], "actor": row["actor"],
            "created_at": iso(row["created_at"]), "details": details}
