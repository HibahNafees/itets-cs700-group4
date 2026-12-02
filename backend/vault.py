"""Secret lookup for ITETS.

On devbox every secret lives in the firecontrol vault (Postgres table
public.ai_providers, rows with app='itets'), read through `psql` with peer auth.
Nothing secret is stored in .env or in git.

Off devbox (a teammate's laptop without the vault) each secret can instead come
from an environment variable. If that variable is set and non-empty it wins;
otherwise the vault is used.

    python backend/vault.py --compose-env   # prints `export ...` lines for scripts/compose.sh
"""
import json
import os
import shlex
import shutil
import subprocess
import sys
from functools import lru_cache

VAULT_DB = os.environ.get("VAULT_DB", "firecontrol")

# slug -> {auth key: env var override}
SECRETS = {
    "itets-mysql-root":   {"password": "MYSQL_ROOT_PASSWORD"},
    "itets-mysql-admin":  {"username": "DB_ADMIN_USER", "password": "DB_ADMIN_PASSWORD"},
    "itets-mysql-app":    {"username": "DB_APP_USER", "password": "DB_APP_PASSWORD"},
    "itets-flask-secret": {"secret_key": "FLASK_SECRET_KEY"},
    "itets-demo-admin":   {"password": "DEMO_ADMIN_PASSWORD"},
    "itets-demo-staff":   {"password": "DEMO_STAFF_PASSWORD"},
    "itets-demo-viewer":  {"password": "DEMO_VIEWER_PASSWORD"},
}


class SecretUnavailable(RuntimeError):
    pass


@lru_cache(maxsize=None)
def _vault_row(slug):
    """The `auth` JSON of an active vault row, or None if the vault is unreachable or has no such row."""
    psql = shutil.which("psql")
    if not psql:
        return None
    try:
        out = subprocess.run(
            [psql, "-X", "-At", "-v", "ON_ERROR_STOP=1", "-v", f"slug={slug}", "-d", VAULT_DB],
            input="SELECT auth FROM ai_providers WHERE slug = :'slug' AND is_active;\n",
            capture_output=True, text=True, timeout=10, check=True,
        ).stdout.strip()
    except (subprocess.SubprocessError, OSError):
        return None
    return json.loads(out) if out else None


def secret(slug, key, required=True):
    """Return one secret value: env override first, then the vault."""
    env_var = SECRETS.get(slug, {}).get(key)
    if env_var and os.environ.get(env_var):
        return os.environ[env_var]
    row = _vault_row(slug)
    if row and row.get(key):
        return row[key]
    if required:
        hint = f" or set {env_var}" if env_var else ""
        raise SecretUnavailable(f"Secret '{slug}.{key}' not found: add it to the vault (ai_providers){hint}.")
    return None


def _compose_env():
    """Shell export lines for docker compose (consumed by scripts/compose.sh via eval; never printed to a terminal)."""
    pairs = {
        "MYSQL_ROOT_PASSWORD": secret("itets-mysql-root", "password"),
        "DB_ADMIN_USER": secret("itets-mysql-admin", "username"),
        "DB_ADMIN_PASSWORD": secret("itets-mysql-admin", "password"),
        "DB_APP_USER": secret("itets-mysql-app", "username"),
        "DB_APP_PASSWORD": secret("itets-mysql-app", "password"),
    }
    return "\n".join(f"export {k}={shlex.quote(v)}" for k, v in pairs.items())


if __name__ == "__main__":
    if sys.argv[1:] == ["--compose-env"]:
        if sys.stdout.isatty():
            sys.exit("Refusing to print secrets to a terminal; use scripts/compose.sh.")
        print(_compose_env())
    else:
        sys.exit(__doc__)
