#!/usr/bin/env bash
# Start the ITETS demo: MySQL (Docker), reseed the demo data, then the API and the
# frontend in the background. Stop everything with scripts/stop_demo.sh.
#
#   scripts/start_demo.sh             # reseed (resets all demo data) and start
#   scripts/start_demo.sh --no-reseed # keep the current data
#
# Logs and PID files go to .run/ (git-ignored). Demo passwords are never printed:
# they come from the vault / .env (see docs/ACCESS.md).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
PY="${PYTHON:-$ROOT/.venv/bin/python}"
RUN="$ROOT/.run"
API_PORT="${API_PORT:-5000}"
WEB_PORT="${ITETS_WEB_PORT:-5174}"
RESEED=1
[[ "${1:-}" == "--no-reseed" ]] && RESEED=0

# Every secret comes from the vault (Postgres 'firecontrol'); fail early and plainly if it is down.
if ! "$PY" backend/vault.py --check; then
  echo "Cannot start the demo: the secrets above are needed for MySQL, the API and the demo accounts." >&2
  exit 1
fi

mkdir -p "$RUN"
alive() { [[ -f "$RUN/$1.pid" ]] && kill -0 "$(cat "$RUN/$1.pid")" 2>/dev/null; }
if alive api || alive web; then
  echo "The demo is already running (scripts/stop_demo.sh to stop it)." >&2
  exit 1
fi

for port in "$API_PORT" "$WEB_PORT"; do
  if ss -ltn "sport = :$port" | grep -q LISTEN; then
    echo "Port $port is already in use by another process; stop it first." >&2
    exit 1
  fi
done

# docker needs sudo on some machines (devbox); compose.sh keeps the vault secrets across sudo
if docker info >/dev/null 2>&1; then SUDO=""; else SUDO="sudo"; export USE_SUDO=1; fi

echo "Starting MySQL…"
scripts/compose.sh up -d mysql >/dev/null
for _ in $(seq 1 60); do
  [[ "$($SUDO docker inspect --format '{{.State.Health.Status}}' itets-mysql 2>/dev/null)" == healthy ]] && break
  sleep 2
done
[[ "$($SUDO docker inspect --format '{{.State.Health.Status}}' itets-mysql)" == healthy ]] \
  || { echo "MySQL did not become healthy" >&2; exit 1; }

if (( RESEED )); then
  echo "Reseeding the demo data (1,200 synthetic devices)…"
  "$PY" backend/seed.py >"$RUN/seed.log" 2>&1 || { echo "seed failed, see .run/seed.log" >&2; exit 1; }
fi

echo "Starting the API on 127.0.0.1:$API_PORT and the frontend on 127.0.0.1:$WEB_PORT…"
# each server runs in its own session and writes its own PID (setsid may fork, so $! is not reliable)
launch() {  # name dir command...
  local name=$1 dir=$2; shift 2
  ( cd "$dir" && exec setsid bash -c 'echo $$ >"$0"; exec "$@"' "$RUN/$name.pid" "$@" ) >"$RUN/$name.log" 2>&1 < /dev/null &
}
API_PORT="$API_PORT" launch api "$ROOT" "$PY" backend/app.py
ITETS_API_URL="http://127.0.0.1:$API_PORT" ITETS_WEB_PORT="$WEB_PORT" launch web "$ROOT/frontend" node_modules/.bin/vite

up() { curl -s -o /dev/null -w '%{http_code}' "$1" 2>/dev/null | grep -qE "$2"; }
for _ in $(seq 1 60); do
  if up "http://127.0.0.1:$API_PORT/api/me" '^401$' && up "http://127.0.0.1:$WEB_PORT/" '^200$'; then
    echo
    echo "ITETS demo is running:  http://127.0.0.1:$WEB_PORT/"
    echo "Accounts: admin.demo, staff.demo, viewer.demo (passwords: see docs/ACCESS.md)"
    echo "Logs: .run/api.log, .run/web.log    Stop: scripts/stop_demo.sh"
    exit 0
  fi
  sleep 1
done
echo "The servers did not start in time; see .run/api.log and .run/web.log" >&2
scripts/stop_demo.sh --keep-db >/dev/null 2>&1 || true
exit 1
