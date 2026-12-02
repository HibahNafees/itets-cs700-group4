#!/usr/bin/env bash
# docker compose with the MySQL secrets loaded from the vault (or env overrides) — see backend/vault.py.
# Secrets are only ever held in this process's environment; nothing is written to disk.
#
#   scripts/compose.sh up -d               # user in the docker group
#   USE_SUDO=1 scripts/compose.sh up -d    # docker needs sudo (as on devbox)
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-.venv/bin/python}"
_vault_env="$("$PY" backend/vault.py --compose-env)" || exit 1   # error already printed; eval would hide it
eval "$_vault_env"; unset _vault_env
VARS=MYSQL_ROOT_PASSWORD,DB_ADMIN_USER,DB_ADMIN_PASSWORD,DB_APP_USER,DB_APP_PASSWORD
if [[ "${USE_SUDO:-0}" == "1" ]]; then
  exec sudo --preserve-env="$VARS" docker compose "$@"
fi
exec docker compose "$@"
