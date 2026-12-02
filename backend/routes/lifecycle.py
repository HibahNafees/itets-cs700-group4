"""Assign, return and lifecycle status changes (admin, staff).

    POST /api/equipment/<tag>/assign   {employee_id} or {department_id}
    POST /api/equipment/<tag>/return   {condition?}
    POST /api/equipment/<tag>/status   {status, note?}

Each runs as ONE transaction that starts by locking the equipment row
(SELECT ... FOR UPDATE), so competing requests for the same device are
serialized: the second one sees the first one's result and gets 409.
Every success writes exactly one history_event in the same transaction;
every failure rolls back and writes nothing.
"""
import pymysql
from flask import Blueprint, g, jsonify

import db
from auth import login_required
from db import get_db
from equipment_model import CONDITIONS, STATUSES, to_json
from errors import ApiError, invalid_fields, json_body
from routes.equipment import _fetch, _history, can_see_names, norm_tag

bp = Blueprint("lifecycle", __name__, url_prefix="/api/equipment")

# Transitions allowed through POST /status. Available->Assigned happens only via /assign,
# Assigned->Available only via /return. Retired is final.
STATUS_TRANSITIONS = {
    "Available": ("Under maintenance", "Retired", "Lost"),
    "Assigned": ("Lost",),
    "Under maintenance": ("Available", "Retired"),
    "Lost": ("Available", "Retired"),
    "Retired": (),
}
MAX_NOTE = 500


def _locked_device(cur, tag):
    """Lock and return the equipment row with its active assignment + holder, or 404."""
    cur.execute("SELECT asset_tag, lifecycle_status, `condition` FROM equipment WHERE asset_tag = %s FOR UPDATE",
                (tag,))
    row = cur.fetchone()
    if not row:
        raise ApiError(404, "not_found", f"No equipment record with asset tag {tag}.")
    cur.execute("SELECT a.id, a.employee_id, a.department_id, p.full_name, "
                "COALESCE(ad.name, pd.name) AS dept_name, COALESCE(a.department_id, p.department_id) AS dept_id "
                "FROM assignment a LEFT JOIN employee p ON p.id = a.employee_id "
                "LEFT JOIN department ad ON ad.id = a.department_id "
                "LEFT JOIN department pd ON pd.id = p.department_id "
                "WHERE a.active_tag = %s FOR UPDATE OF a", (tag,))  # locking read: latest committed row
    row["assignment"] = cur.fetchone()
    return row


def _holder(a):
    """History holder object (see equipment_model docstring) for an assignment row."""
    if a["employee_id"]:
        return {"type": "employee", "id": a["employee_id"], "name": a["full_name"], "department": a["dept_name"]}
    return {"type": "department", "id": a["department_id"], "name": a["dept_name"]}


def _holder_phrase(a):
    return a["full_name"] if a["employee_id"] else f"the {a['dept_name']} department"


def _result(conn, cur, tag):
    row = _fetch(cur, tag)
    conn.commit()
    return jsonify(to_json(row, can_see_names()))


# ------------------------------------------------------------------ assign

@bp.post("/<tag>/assign")
@login_required("admin", "staff")
def assign(tag):
    tag = norm_tag(tag)
    body = json_body()
    targets = {k: body.get(k) for k in ("employee_id", "department_id") if body.get(k) is not None}
    if len(targets) != 1:
        invalid_fields({"employee_id": "Choose either an employee or a department (exactly one).",
                        "department_id": "Choose either an employee or a department (exactly one)."})
    (field, target_id), = targets.items()
    if isinstance(target_id, bool) or not isinstance(target_id, int) or target_id < 1:
        invalid_fields({field: "Choose an employee or department from the list."})

    conn = get_db()
    try:
        with conn.cursor() as cur:
            dev = _locked_device(cur, tag)                                   # 1. lock (or 404)
            if dev["lifecycle_status"] != "Available":                       # 2. 409 if not Available
                a = dev["assignment"]
                if dev["lifecycle_status"] == "Assigned" and a:
                    msg = (f"Cannot assign. {tag} is already assigned to {_holder_phrase(a)}. "
                           "Record a return first. Nothing was changed.")
                    raise ApiError(409, "already_assigned", msg, current_status="Assigned")
                raise ApiError(409, "not_available",
                               f"Cannot assign. {tag} is {dev['lifecycle_status']}; only Available devices can be "
                               "assigned. Nothing was changed.", current_status=dev["lifecycle_status"])

            if field == "employee_id":                                       # 3. target exists and is active
                cur.execute("SELECT p.id, p.full_name, p.active, d.name AS dept_name FROM employee p "
                            "JOIN department d ON d.id = p.department_id WHERE p.id = %s", (target_id,))
                emp = cur.fetchone()
                if not emp:
                    raise ApiError(404, "not_found", "That employee does not exist. Nothing was changed.")
                if not emp["active"]:
                    invalid_fields({"employee_id": f"{emp['full_name']} is no longer an active employee."})
                holder = {"type": "employee", "id": emp["id"], "name": emp["full_name"],
                          "department": emp["dept_name"]}
                cur.execute("INSERT INTO assignment (asset_tag, employee_id, assigned_by) VALUES (%s, %s, %s)",
                            (tag, target_id, g.user["username"]))           # 4. insert assignment
            else:
                cur.execute("SELECT id, name FROM department WHERE id = %s", (target_id,))
                dept = cur.fetchone()
                if not dept:
                    raise ApiError(404, "not_found", "That department does not exist. Nothing was changed.")
                holder = {"type": "department", "id": dept["id"], "name": dept["name"]}
                cur.execute("INSERT INTO assignment (asset_tag, department_id, assigned_by) VALUES (%s, %s, %s)",
                            (tag, target_id, g.user["username"]))

            cur.execute("UPDATE equipment SET lifecycle_status = 'Assigned', updated_at = NOW() "
                        "WHERE asset_tag = %s", (tag,))                      # 5. status
            _history(cur, tag, "assigned", {                                 # 6. history
                "actor": g.user["username"], "summary": f"Assigned to {holder['name']}",
                "changes": {"lifecycle_status": {"before": "Available", "after": "Assigned"},
                            "holder": {"before": None, "after": holder}}})
            return _result(conn, cur, tag)                                   # 7. commit
    except pymysql.err.IntegrityError as e:
        conn.rollback()
        if e.args[0] == db.ER_DUP_ENTRY and "one_active_assignment" in e.args[1]:   # backstop
            raise ApiError(409, "already_assigned",
                           f"Cannot assign. {tag} already has an active assignment. Nothing was changed.") from None
        raise


# ------------------------------------------------------------------ return

@bp.post("/<tag>/return")
@login_required("admin", "staff")
def return_device(tag):
    tag = norm_tag(tag)
    body = json_body()
    condition = body.get("condition")
    if condition is not None and condition not in CONDITIONS:
        invalid_fields({"condition": "Condition must be New, Good, Fair or Poor."})

    conn = get_db()
    with conn.cursor() as cur:
        dev = _locked_device(cur, tag)
        a = dev["assignment"]
        if dev["lifecycle_status"] != "Assigned" or not a:
            raise ApiError(409, "not_assigned",
                           f"Cannot return. {tag} is {dev['lifecycle_status']}, not assigned. Nothing was changed.",
                           current_status=dev["lifecycle_status"])
        cur.execute("UPDATE assignment SET returned_at = NOW(), returned_by = %s WHERE id = %s",
                    (g.user["username"], a["id"]))
        changes = {"lifecycle_status": {"before": "Assigned", "after": "Available"},
                   "holder": {"before": _holder(a), "after": None}}
        if condition and condition != dev["condition"]:
            changes["condition"] = {"before": dev["condition"], "after": condition}
        cur.execute("UPDATE equipment SET lifecycle_status = 'Available', `condition` = COALESCE(%s, `condition`), "
                    "updated_at = NOW() WHERE asset_tag = %s", (condition, tag))
        _history(cur, tag, "returned", {"actor": g.user["username"],
                                        "summary": f"Returned from {_holder(a)['name']}", "changes": changes})
        return _result(conn, cur, tag)


# ------------------------------------------------------------------ status

@bp.post("/<tag>/status")
@login_required("admin", "staff")
def change_status(tag):
    tag = norm_tag(tag)
    body = json_body()
    new, note = body.get("status"), body.get("note")
    errors = {}
    if new not in STATUSES:
        errors["status"] = "Status must be one of: " + ", ".join(STATUSES) + "."
    if note is not None and (not isinstance(note, str) or len(note) > MAX_NOTE):
        errors["note"] = f"Note must be text of at most {MAX_NOTE} characters."
    if errors:
        invalid_fields(errors)
    note = note.strip() if note else None

    conn = get_db()
    with conn.cursor() as cur:
        dev = _locked_device(cur, tag)
        old = dev["lifecycle_status"]
        allowed = STATUS_TRANSITIONS[old]
        if new not in allowed:
            if old == "Available" and new == "Assigned":
                hint = "Use Assign to assign a device."
            elif old == "Assigned" and new == "Available":
                hint = "Use Return to record a return."
            elif old == "Retired":
                hint = "Retired is final."
            else:
                hint = "Allowed from " + old + ": " + (", ".join(allowed) or "none") + "."
            raise ApiError(409, "invalid_transition",
                           f"Cannot change {tag} from {old} to {new}. {hint} Nothing was changed.",
                           current_status=old, allowed=list(allowed))

        changes = {"lifecycle_status": {"before": old, "after": new}}
        summary = f"Status changed from {old} to {new}"
        a = dev["assignment"]
        if old == "Assigned" and a:  # Assigned -> Lost closes the active assignment
            cur.execute("UPDATE assignment SET returned_at = NOW(), returned_by = %s WHERE id = %s",
                        (g.user["username"], a["id"]))
            changes["holder"] = {"before": _holder(a), "after": None}
            summary += "; assignment closed"
        cur.execute("UPDATE equipment SET lifecycle_status = %s, updated_at = NOW() WHERE asset_tag = %s",
                    (new, tag))
        _history(cur, tag, "status_changed", {"actor": g.user["username"], "summary": summary,
                                              "changes": changes, "note": note})
        return _result(conn, cur, tag)
