"""Database access for ITETS: connection settings, connections, schema loading.

Two MySQL accounts are used:
  * app   (itets_app) — SELECT/INSERT/UPDATE/DELETE only. The API always uses this.
  * admin (itets)     — full rights on the schema. Used ONLY for schema setup and seeding.

Credentials come from the vault (see vault.py). Non-secret settings come from .env.
All SQL in this project is parameterized (PyMySQL %s placeholders).
"""
import os
import re
from pathlib import Path

import pymysql
import pymysql.cursors
from dotenv import load_dotenv

import vault

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent
SCHEMA_FILE = BACKEND_DIR / "schema.sql"

load_dotenv(ROOT_DIR / ".env")

# MySQL error codes used across the app and tests
ER_TABLEACCESS_DENIED = 1142   # command denied to user for table
ER_DUP_ENTRY = 1062            # UNIQUE key violated
ER_SIGNAL_EXCEPTION = 1644     # SIGNAL SQLSTATE '45000' from a trigger
ER_CHECK_CONSTRAINT = 3819     # CHECK constraint violated

ROLE_SLUGS = {"app": "itets-mysql-app", "admin": "itets-mysql-admin"}


def _env(name, default):
    return os.environ.get(name) or default


def default_database():
    return _env("DB_NAME", "itets")


def db_settings(database=None, role="app"):
    """Connection kwargs. `role` is 'app' (API) or 'admin' (schema/seed)."""
    slug = ROLE_SLUGS[role]
    return {
        "host": _env("DB_HOST", "127.0.0.1"),
        "port": int(_env("DB_PORT", "3307")),
        "user": vault.secret(slug, "username"),
        "password": vault.secret(slug, "password"),
        "database": database or default_database(),
    }


def connect(database=None, role="app", autocommit=False):
    """Open a new connection. Rows come back as dicts. Sessions run in UTC."""
    return pymysql.connect(
        **db_settings(database, role),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=autocommit,
        init_command="SET time_zone = '+00:00'",
    )


def split_sql(text):
    """Split a schema file into statements on ';' at end of line.

    schema.sql deliberately avoids DELIMITER blocks and ';' inside string
    literals that end a line, so this simple split is safe for it.
    """
    text = re.sub(r"^\s*--.*$", "", text, flags=re.MULTILINE)
    parts = re.split(r";\s*$", text, flags=re.MULTILINE)
    return [p.strip() for p in parts if p.strip()]


def run_sql_file(conn, path=SCHEMA_FILE):
    """Execute every statement in an SQL file (used to (re)create the schema)."""
    with conn.cursor() as cur:
        for stmt in split_sql(Path(path).read_text(encoding="utf-8")):
            cur.execute(stmt)
    conn.commit()


def reset_schema(database=None):
    """Drop and recreate all tables in `database` (default DB_NAME). Uses the admin account."""
    conn = connect(database, role="admin")
    try:
        run_sql_file(conn)
    finally:
        conn.close()


# ---- per-request connection for the Flask app (always the restricted app account)

def get_db():
    from flask import current_app, g
    if "db" not in g:
        g.db = connect(current_app.config["DB_NAME"], role="app")
    return g.db


def close_db(_exc=None):
    from flask import g
    conn = g.pop("db", None)
    if conn is not None:
        try:
            conn.rollback()  # anything not explicitly committed is discarded
        finally:
            conn.close()
