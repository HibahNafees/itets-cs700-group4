"""Sessions, role checks and the audit log.

* Session = Flask's signed cookie holding the user id and last-activity time
  (HttpOnly, SameSite=Strict, Secure when SESSION_COOKIE_SECURE is on).
* Idle timeout: SESSION_IDLE_SECONDS (default 900 = 15 min) since the last request.
* The user's role and active flag are re-read from the database on EVERY request,
  so disabling an account or changing a role takes effect immediately.
"""
import time
from functools import wraps

from flask import current_app, g, session

from db import get_db
from errors import ApiError

ROLES = ("admin", "staff", "viewer")
MSG_NOT_SIGNED_IN = "Please sign in."
MSG_EXPIRED = "Session expired, please sign in again."


def audit(cur, actor, action, target=None):
    """Append one audit_log row using the caller's cursor (same transaction as the change)."""
    cur.execute("INSERT INTO audit_log (actor, action, target) VALUES (%s, %s, %s)",
                (str(actor)[:60], action, None if target is None else str(target)[:255]))


def start_session(user):
    session.clear()
    session["uid"] = user["id"]
    session["last_seen"] = time.time()


def load_current_user():
    """Set g.user from the session, or raise 401."""
    uid = session.get("uid")
    if uid is None:
        raise ApiError(401, "not_signed_in", MSG_NOT_SIGNED_IN)
    now = time.time()
    if now - float(session.get("last_seen", 0)) > current_app.config["SESSION_IDLE_SECONDS"]:
        session.clear()
        raise ApiError(401, "session_expired", MSG_EXPIRED)
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT id, username, role, active FROM app_user WHERE id = %s", (uid,))
        user = cur.fetchone()
    # End this read-only transaction so the handler starts a fresh one. Otherwise the
    # REPEATABLE READ snapshot taken here would hide rows other requests commit while
    # the handler waits for a row lock (T-171).
    conn.rollback()
    if not user or not user["active"]:
        session.clear()
        raise ApiError(401, "not_signed_in", MSG_NOT_SIGNED_IN)
    session["last_seen"] = now  # sliding idle window
    g.user = {"id": user["id"], "username": user["username"], "role": user["role"]}
    return g.user


def login_required(*roles):
    """Require a signed-in, active user; if roles are given, also require one of them (else 403)."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = load_current_user()
            if roles and user["role"] not in roles:
                raise ApiError(403, "forbidden", f"Your role ({user['role']}) is not allowed to do this.")
            return view(*args, **kwargs)
        return wrapped
    return decorator
