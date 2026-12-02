# Sourced by the DB scripts: loads .env (non-secret settings) and the admin MySQL
# credentials from the vault (backend/vault.py). The password is only ever passed
# to mysql/mysqldump through MYSQL_PWD, never on a command line.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PYTHON:-$ROOT/.venv/bin/python}"
if [[ -f "$ROOT/.env" ]]; then set -a; . "$ROOT/.env"; set +a; fi
_vault_env="$("$PY" "$ROOT/backend/vault.py" --compose-env)" || exit 1   # error already printed; eval would hide it
eval "$_vault_env"; unset _vault_env
DB_HOST="${DB_HOST:-127.0.0.1}"
DB_PORT="${DB_PORT:-3307}"
DB_NAME="${DB_NAME:-itets}"
TEST_DB_NAME="${TEST_DB_NAME:-itets_test}"

my()     { MYSQL_PWD="$DB_ADMIN_PASSWORD" mysql --protocol=TCP -h "$DB_HOST" -P "$DB_PORT" -u "$DB_ADMIN_USER" "$@"; }
mydump() { MYSQL_PWD="$DB_ADMIN_PASSWORD" mysqldump --protocol=TCP -h "$DB_HOST" -P "$DB_PORT" -u "$DB_ADMIN_USER" "$@"; }
