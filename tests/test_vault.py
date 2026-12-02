"""Regression test for T-177: a down vault must be reported as unreachable, not as a missing secret."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECRET_VARS = ["MYSQL_ROOT_PASSWORD", "DB_ADMIN_USER", "DB_ADMIN_PASSWORD",
               "DB_APP_USER", "DB_APP_PASSWORD", "FLASK_SECRET_KEY"]


def _check(env_extra):
    env = {k: v for k, v in os.environ.items() if k not in SECRET_VARS}
    env.update(env_extra)
    return subprocess.run([sys.executable, str(ROOT / "backend" / "vault.py"), "--check"],
                          capture_output=True, text=True, env=env, timeout=30)


def test_vault_unreachable_gives_clear_error():
    r = _check({"VAULT_DB": "itets_no_such_vault_db"})
    assert r.returncode != 0
    assert "unreachable" in r.stderr
    assert "Is Postgres running?" in r.stderr
    assert "Traceback" not in r.stderr


def test_env_overrides_work_without_vault():
    r = _check({"VAULT_DB": "itets_no_such_vault_db", **{k: "x" for k in SECRET_VARS}})
    assert r.returncode == 0, r.stderr
