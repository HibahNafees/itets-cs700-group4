"""Equipment records: search, detail, create, edit.

    GET  /api/equipment?q=&status=&department_id=&location_id=&page=   all signed-in
    GET  /api/equipment/<tag>                                           all signed-in
    POST /api/equipment                                                 admin, staff
    PUT  /api/equipment/<tag>                                           admin, staff

Viewers never receive an employee name: holders are masked and `q` does not search names.
Every successful create/edit writes exactly one history_event in the same transaction.
"""
import json
import re
from datetime import date

import pymysql
from flask import Blueprint, g, jsonify, request

import db
from auth import login_required
from db import get_db
from equipment_model import CONDITIONS, SELECT_EQUIPMENT, STATUSES, history_json, snapshot, to_json
from errors import ApiError, invalid_fields, json_body

bp = Blueprint("equipment", __name__, url_prefix="/api/equipment")

PAGE_SIZE = 50
MAX_Q = 100
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TAG_RE = re.compile(r"^[A-Z0-9][A-Z0-9-]{0,19}$")
EDITABLE = ("device_type", "serial_number", "condition", "purchase_date", "warranty_end_date", "location_id")
REQUIRED_ON_CREATE = ("asset_tag",) + EDITABLE
LABELS = {"asset_tag": "Asset tag", "device_type": "Device type", "serial_number": "Serial number",
          "condition": "Condition", "purchase_date": "Purchase date", "warranty_end_date": "Warranty end date",
          "location_id": "Location", "lifecycle_status": "Lifecycle status"}


def can_see_names():
    return g.user["role"] in ("admin", "staff")


def norm_tag(tag):
    return tag.strip().upper()


# ------------------------------------------------------------------ validation

def _parse_date(value):
    if not isinstance(value, str) or not DATE_RE.match(value.strip()):
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:  # e.g. 2025-02-30
        return None


def validate(body, fields, cur):
    """Return clean values for `fields` (all required) or raise 400 naming every bad field."""
    clean, errors = {}, {}
    for f in fields:
        v = body.get(f)
        if v is None or (isinstance(v, str) and not v.strip()):
            errors[f] = f"{LABELS[f]} is required."
            continue
        if f == "asset_tag":
            if not isinstance(v, str) or not TAG_RE.match(norm_tag(v)):
                errors[f] = "Asset tag must be 1–20 letters, digits or dashes (e.g. LAP-0142)."
            else:
                clean[f] = norm_tag(v)
        elif f in ("device_type", "serial_number"):
            limit = 40 if f == "device_type" else 50
            if not isinstance(v, str) or len(v.strip()) > limit or any(ord(c) < 32 for c in v):
                errors[f] = f"{LABELS[f]} must be text of at most {limit} characters."
            else:
                clean[f] = v.strip()
        elif f == "condition":
            if v not in CONDITIONS:
                errors[f] = "Condition must be New, Good, Fair or Poor."
            else:
                clean[f] = v
        elif f in ("purchase_date", "warranty_end_date"):
            d = _parse_date(v)
            if d is None:
                errors[f] = f"{LABELS[f]} must be a real date in the form YYYY-MM-DD."
            else:
                clean[f] = d
        elif f == "location_id":
            if isinstance(v, bool) or not isinstance(v, int):
                errors[f] = "Location must be chosen from the list."
            else:
                cur.execute("SELECT name FROM location WHERE id = %s", (v,))
                loc = cur.fetchone()
                if not loc:
                    errors[f] = "That location does not exist."
                else:
                    clean[f] = v
                    clean["_location_name"] = loc["name"]
    if "purchase_date" in clean and "warranty_end_date" in clean \
            and clean["warranty_end_date"] < clean["purchase_date"]:
        errors["warranty_end_date"] = "Warranty end date can't be before the purchase date."
    if errors:
        invalid_fields(errors)
    return clean


def _duplicate(e, tag, serial):
    """Turn a duplicate-key IntegrityError into a 409 (or re-raise)."""
    if e.args[0] != db.ER_DUP_ENTRY:
        raise e
    if "uq_equipment_serial" in e.args[1]:
        raise ApiError(409, "duplicate_serial_number",
                       f"Serial number {serial} is already recorded on another device. Nothing was changed.") from None
    raise ApiError(409, "duplicate_asset_tag", f"Asset tag {tag} already exists. Nothing was changed.") from None


def _history(cur, tag, event_type, details):
    cur.execute("INSERT INTO history_event (asset_tag, event_type, details, actor) VALUES (%s, %s, %s, %s)",
                (tag, event_type, json.dumps(details, default=str), g.user["username"]))


def _fetch(cur, tag):
    cur.execute(SELECT_EQUIPMENT + " WHERE e.asset_tag = %s", (tag,))
    return cur.fetchone()


# ------------------------------------------------------------------ search

def _int_arg(name):
    raw = request.args.get(name, "").strip()
    if not raw:
        return None
    if not raw.isdigit():
        invalid_fields({name: f"{name} must be a positive whole number."})
    return int(raw)


def _like(text):
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


@bp.get("")
@login_required()
def search():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    department_id, location_id = _int_arg("department_id"), _int_arg("location_id")
    page = _int_arg("page") or 1
    if len(q) > MAX_Q:
        invalid_fields({"q": f"Search text must be at most {MAX_Q} characters."})
    if status and status not in STATUSES:
        invalid_fields({"status": "Status must be one of: " + ", ".join(STATUSES) + "."})

    # The WHERE clause is assembled only from the constant fragments below; all values are %s parameters.
    where, params = [], []
    if q:
        like = _like(q)
        cols = ["e.asset_tag", "e.serial_number", "e.device_type", "l.name", "d.name", "e.lifecycle_status"]
        if can_see_names():
            cols.append("p.full_name")
        where.append("(" + " OR ".join(f"{c} LIKE %s" for c in cols) + ")")
        params += [like] * len(cols)
    if status:
        where.append("e.lifecycle_status = %s")
        params.append(status)
    if department_id is not None:
        where.append("d.id = %s")
        params.append(department_id)
    if location_id is not None:
        where.append("e.location_id = %s")
        params.append(location_id)
    where_sql = (" WHERE " + " AND ".join(where)) if where else ""

    with get_db().cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM (" + SELECT_EQUIPMENT + where_sql + ") AS matches", params)
        total = cur.fetchone()["n"]
        cur.execute("SELECT COUNT(*) AS n FROM equipment")
        total_all = cur.fetchone()["n"]
        cur.execute(SELECT_EQUIPMENT + where_sql + " ORDER BY e.asset_tag LIMIT %s OFFSET %s",
                    params + [PAGE_SIZE, (page - 1) * PAGE_SIZE])
        rows = cur.fetchall()
    names = can_see_names()
    return jsonify({"items": [to_json(r, names) for r in rows], "total": total, "total_all": total_all,
                    "page": page, "page_size": PAGE_SIZE, "pages": max(1, -(-total // PAGE_SIZE))})


# ------------------------------------------------------------------ detail

@bp.get("/<tag>")
@login_required()
def detail(tag):
    tag = norm_tag(tag)
    names = can_see_names()
    with get_db().cursor() as cur:
        row = _fetch(cur, tag)
        if not row:
            raise ApiError(404, "not_found", f"No equipment record with asset tag {tag}.")
        cur.execute("SELECT id, event_type, details, actor, created_at FROM history_event "
                    "WHERE asset_tag = %s ORDER BY created_at DESC, id DESC", (tag,))
        history = [history_json(h, names) for h in cur.fetchall()]
    from routes.lifecycle import STATUS_TRANSITIONS
    return jsonify({**to_json(row, names), "history": history,
                    "allowed_status_changes": list(STATUS_TRANSITIONS[row["lifecycle_status"]])})


# ------------------------------------------------------------------ create

@bp.post("")
@login_required("admin", "staff")
def create():
    body = json_body()
    status = body.get("lifecycle_status")
    if status not in (None, "", "Available"):
        invalid_fields({"lifecycle_status": "A new record always starts as Available."})
    conn = get_db()
    try:
        with conn.cursor() as cur:
            c = validate(body, REQUIRED_ON_CREATE, cur)
            cur.execute("INSERT INTO equipment (asset_tag, serial_number, device_type, `condition`, purchase_date, "
                        "warranty_end_date, lifecycle_status, location_id) "
                        "VALUES (%s, %s, %s, %s, %s, %s, 'Available', %s)",
                        (c["asset_tag"], c["serial_number"], c["device_type"], c["condition"],
                         c["purchase_date"], c["warranty_end_date"], c["location_id"]))
            row = _fetch(cur, c["asset_tag"])
            _history(cur, c["asset_tag"], "created", {
                "actor": g.user["username"], "summary": "Record created",
                "before": None, "after": snapshot(row, row["location_name"])})
        conn.commit()
    except pymysql.err.IntegrityError as e:
        conn.rollback()
        _duplicate(e, norm_tag(str(body.get("asset_tag", ""))), str(body.get("serial_number", "")).strip())
    return jsonify(to_json(row, can_see_names())), 201


# ------------------------------------------------------------------ edit

@bp.put("/<tag>")
@login_required("admin", "staff")
def update(tag):
    tag = norm_tag(tag)
    body = json_body()
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM equipment WHERE asset_tag = %s FOR UPDATE", (tag,))
            current = cur.fetchone()
            if not current:
                raise ApiError(404, "not_found", f"No equipment record with asset tag {tag}.")
            locked = {}
            if "asset_tag" in body and norm_tag(str(body["asset_tag"])) != tag:
                locked["asset_tag"] = "The asset tag can't be changed."
            if "lifecycle_status" in body and body["lifecycle_status"] != current["lifecycle_status"]:
                locked["lifecycle_status"] = "Use Change status (or Assign/Return) to change the status."
            if locked:
                invalid_fields(locked)
            c = validate(body, EDITABLE, cur)

            changes = {}
            for f in EDITABLE:
                if c[f] != current[f]:
                    changes[f] = {"before": current[f], "after": c[f]}
            if "location_id" in changes:
                cur.execute("SELECT name FROM location WHERE id = %s", (current["location_id"],))
                old = cur.fetchone()
                changes["location"] = {"before": old["name"] if old else None, "after": c["_location_name"]}
                del changes["location_id"]
            if not changes:  # nothing changed: no update, no history event
                row = _fetch(cur, tag)
                conn.rollback()
                return jsonify(to_json(row, can_see_names()))

            cur.execute("UPDATE equipment SET device_type = %s, serial_number = %s, `condition` = %s, "
                        "purchase_date = %s, warranty_end_date = %s, location_id = %s WHERE asset_tag = %s",
                        (c["device_type"], c["serial_number"], c["condition"], c["purchase_date"],
                         c["warranty_end_date"], c["location_id"], tag))
            labels = [LABELS.get(f, f.replace("_", " ").capitalize()).lower() for f in changes]
            _history(cur, tag, "updated", {
                "actor": g.user["username"], "summary": "Updated " + ", ".join(labels),
                "changes": {f: {"before": v["before"], "after": v["after"]} for f, v in changes.items()}})
            row = _fetch(cur, tag)
        conn.commit()
    except pymysql.err.IntegrityError as e:
        conn.rollback()
        _duplicate(e, tag, str(body.get("serial_number", "")).strip())
    return jsonify(to_json(row, can_see_names()))
