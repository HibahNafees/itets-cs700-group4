"""Database access for ITETS: connection settings from .env, connections, schema loading.

All SQL in this project is parameterized (PyMySQL %s placeholders). Nothing here
builds SQL from user input.
"""
import os
import re
from pathlib import Path

import pymysql
import pymysql.cursors
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent
SCHEMA_FILE = BACKEND_DIR / "schema.sql"

load_dotenv(ROOT_DIR / ".env")

# MySQL error codes used across the app and tests
ER_DUP_ENTRY = 1062            # UNIQUE key violated
ER_SIGNAL_EXCEPTION = 1644     # SIGNAL SQLSTATE '45000' from a trigger
ER_CHECK_CONSTRAINT = 3819     # CHECK constraint violated


def db_settings(database=None):
    """Connection kwargs from the environment. `database` overrides DB_NAME."""
    return {
        "host": os.environ.get("DB_HOST", "127.0.0.1"),
        "port": int(os.environ.get("DB_PORT", "3307")),
        "user": os.environ.get("DB_USER", "itets"),
        "password": os.environ.get("DB_PASSWORD", ""),
        "database": database or os.environ.get("DB_NAME", "itets"),
    }


def connect(database=None, autocommit=False):
    """Open a new connection. Rows come back as dicts. Sessions run in UTC."""
    return pymysql.connect(
        **db_settings(database),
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
    """Drop and recreate all tables in `database` (default DB_NAME)."""
    conn = connect(database)
    try:
        run_sql_file(conn)
    finally:
        conn.close()
