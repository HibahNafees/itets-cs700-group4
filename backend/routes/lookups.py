"""Dropdown data: GET /api/departments, /api/locations (all signed-in), /api/employees (admin, staff).

Viewers get departments and locations only. Employees are returned without email.
"""
from flask import Blueprint, jsonify

from auth import login_required
from db import get_db

bp = Blueprint("lookups", __name__, url_prefix="/api")


def _rows(sql):
    with get_db().cursor() as cur:
        cur.execute(sql)
        return cur.fetchall()


@bp.get("/departments")
@login_required()
def departments():
    return jsonify({"departments": _rows("SELECT id, name FROM department ORDER BY name")})


@bp.get("/locations")
@login_required()
def locations():
    return jsonify({"locations": _rows("SELECT id, name FROM location ORDER BY name")})


@bp.get("/employees")
@login_required("admin", "staff")
def employees():
    rows = _rows("SELECT p.id, p.full_name, p.department_id, d.name AS department FROM employee p "
                 "JOIN department d ON d.id = p.department_id WHERE p.active ORDER BY p.full_name")
    return jsonify({"employees": rows})
