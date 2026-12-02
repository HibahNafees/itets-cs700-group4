"""POST /api/login, POST /api/logout, GET /api/me."""
import secrets

from flask import Blueprint, g, jsonify, session
from werkzeug.security import check_password_hash, generate_password_hash

from auth import audit, login_required, start_session
from db import get_db
from errors import ApiError, json_body

bp = Blueprint("auth", __name__, url_prefix="/api")

GENERIC_LOGIN_ERROR = "Invalid username or password."
# Checked when the username doesn't exist, so unknown users take as long as wrong passwords.
_DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(16))


@bp.post("/login")
def login():
    body = json_body()
    username, password = body.get("username"), body.get("password")
    if not isinstance(username, str) or not isinstance(password, str) or not username.strip() or not password:
        raise ApiError(400, "invalid_input", "Enter both a username and a password.")
    username = username.strip()

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT id, username, password_hash, role, active FROM app_user WHERE username = %s",
                    (username,))
        user = cur.fetchone()
        password_ok = check_password_hash(user["password_hash"] if user else _DUMMY_HASH, password)

        if user and password_ok and user["active"]:
            audit(cur, user["username"], "login_success", user["username"])
            conn.commit()
            start_session(user)
            return jsonify({"id": user["id"], "username": user["username"], "role": user["role"]})

        reason = "unknown_user" if not user else ("bad_password" if not password_ok else "account_disabled")
        audit(cur, username, "login_failure", f"reason={reason}")
        conn.commit()
    session.clear()
    raise ApiError(401, "invalid_credentials", GENERIC_LOGIN_ERROR)


@bp.post("/logout")
@login_required()
def logout():
    session.clear()
    return jsonify({"ok": True})


@bp.get("/me")
@login_required()
def me():
    return jsonify(g.user)
