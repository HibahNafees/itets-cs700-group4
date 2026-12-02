"""ITETS Flask API.

    python backend/app.py          # dev server on 127.0.0.1:5000
"""
import os

from flask import Flask, request

import db
import vault
from errors import ApiError, register_error_handlers
from routes import auth_routes, equipment, lifecycle, lookups, reports, users


WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "default-src 'self'",
}


def _flag(name):
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=vault.secret("itets-flask-secret", "secret_key"),
        DB_NAME=db.default_database(),
        SESSION_IDLE_SECONDS=float(os.environ.get("SESSION_IDLE_SECONDS") or 15 * 60),
        SESSION_COOKIE_NAME="itets_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        SESSION_COOKIE_SECURE=_flag("SESSION_COOKIE_SECURE"),
        MAX_CONTENT_LENGTH=1 * 1024 * 1024,
    )
    if overrides:
        app.config.update(overrides)

    @app.before_request
    def require_json_for_writes():
        """Every write must be JSON (415 otherwise) — checked before routing and sign-in."""
        if request.method in WRITE_METHODS and request.mimetype != "application/json":
            raise ApiError(415, "unsupported_media_type",
                           "Send the request body as JSON (Content-Type: application/json).")

    @app.after_request
    def security_headers(resp):
        """Added to every response, including errors."""
        for name, value in SECURITY_HEADERS.items():
            resp.headers[name] = value
        return resp

    app.teardown_appcontext(db.close_db)
    register_error_handlers(app)
    app.register_blueprint(auth_routes.bp)
    app.register_blueprint(users.bp)
    app.register_blueprint(equipment.bp)
    app.register_blueprint(lookups.bp)
    app.register_blueprint(lifecycle.bp)
    app.register_blueprint(reports.bp)
    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("API_PORT", "5000")))
