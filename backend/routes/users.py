"""Admin-only user management: GET/POST /api/users, PATCH /api/users/<id>.

Every account change is written to audit_log in the same transaction.
An admin can't disable or demote their own account (400).
"""
import re

import pymysql
from flask import Blueprint, g, jsonify
from werkzeug.security import generate_password_hash

import db
from auth import ROLES, audit, login_required
from db import get_db
from errors import ApiError, json_body

bp = Blueprint("users", __name__, url_prefix="/api/users")

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 200
USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,60}$")
USER_COLUMNS = "id, username, role, active, created_at"


def _public(u):
    return {"id": u["id"], "username": u["username"], "role": u["role"], "active": bool(u["active"]),
            "created_at": u["created_at"].isoformat() if u.get("created_at") else None}


def _invalid(fields):
    raise ApiError(400, "invalid_input", "Please fix: " + ", ".join(fields) + ".", fields=fields)


@bp.get("")
@login_required("admin")
def list_users():
    with get_db().cursor() as cur:
        cur.execute(f"SELECT {USER_COLUMNS} FROM app_user ORDER BY username")
        return jsonify({"users": [_public(u) for u in cur.fetchall()]})


@bp.post("")
@login_required("admin")
def create_user():
    body = json_body()
    username, password, role = body.get("username"), body.get("password"), body.get("role")
    fields = {}
    if not isinstance(username, str) or not USERNAME_RE.match(username.strip()):
        fields["username"] = "Username is required: 3–60 letters, digits, dots, dashes or underscores."
    if not isinstance(password, str) or not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        fields["password"] = f"Password is required and must be at least {MIN_PASSWORD_LENGTH} characters."
    if role not in ROLES:
        fields["role"] = "Role must be admin, staff or viewer."
    if fields:
        _invalid(fields)
    username = username.strip()

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO app_user (username, password_hash, role, active) VALUES (%s, %s, %s, TRUE)",
                        (username, generate_password_hash(password), role))
            new_id = cur.lastrowid
            audit(cur, g.user["username"], "user_created", f"{username} (role={role})")
            cur.execute(f"SELECT {USER_COLUMNS} FROM app_user WHERE id = %s", (new_id,))
            user = cur.fetchone()
        conn.commit()
    except pymysql.err.IntegrityError as e:
        conn.rollback()
        if e.args[0] == db.ER_DUP_ENTRY:
            raise ApiError(409, "duplicate_username",
                           f"The username {username} is already taken. Nothing was changed.") from None
        raise
    return jsonify(_public(user)), 201


@bp.patch("/<int:user_id>")
@login_required("admin")
def update_user(user_id):
    body = json_body()
    fields = {}
    if "role" in body and body["role"] not in ROLES:
        fields["role"] = "Role must be admin, staff or viewer."
    if "active" in body and not isinstance(body["active"], bool):
        fields["active"] = "Active must be true or false."
    if not ({"role", "active"} & body.keys()):
        fields["body"] = "Send a new role and/or active (true/false)."
    if fields:
        _invalid(fields)

    if user_id == g.user["id"] and (body.get("role", "admin") != "admin" or body.get("active", True) is False):
        raise ApiError(400, "cannot_change_self", "You can't disable or demote your own account.")

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute(f"SELECT {USER_COLUMNS} FROM app_user WHERE id = %s FOR UPDATE", (user_id,))
        user = cur.fetchone()
        if not user:
            raise ApiError(404, "not_found", "That user does not exist.")
        actor = g.user["username"]
        if "role" in body and body["role"] != user["role"]:
            cur.execute("UPDATE app_user SET role = %s WHERE id = %s", (body["role"], user_id))
            audit(cur, actor, "role_changed", f"{user['username']}: {user['role']} -> {body['role']}")
        if "active" in body and body["active"] != bool(user["active"]):
            cur.execute("UPDATE app_user SET active = %s WHERE id = %s", (body["active"], user_id))
            audit(cur, actor, "user_enabled" if body["active"] else "user_disabled", user["username"])
        cur.execute(f"SELECT {USER_COLUMNS} FROM app_user WHERE id = %s", (user_id,))
        user = cur.fetchone()
    conn.commit()
    return jsonify(_public(user))
