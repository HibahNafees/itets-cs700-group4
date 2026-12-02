#!/usr/bin/env bash
# Stop the ITETS demo started by scripts/start_demo.sh.
#
#   scripts/stop_demo.sh            # stop the frontend, the API and the MySQL container
#   scripts/stop_demo.sh --keep-db  # leave MySQL running (e.g. to run the tests)
#
# Stopping MySQL keeps its data volume; nothing is deleted.
set -euo pipefail
cd "$(dirname "$0")/.."
RUN="$PWD/.run"

stop() {
  local name=$1 pidfile="$RUN/$1.pid"
  [[ -f "$pidfile" ]] || { echo "$name: not running"; return; }
  local pid; pid=$(cat "$pidfile")
  if kill -0 "$pid" 2>/dev/null; then
    kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true  # whole process group (setsid)
    for _ in $(seq 1 20); do kill -0 "$pid" 2>/dev/null || break; sleep 0.25; done
    kill -0 "$pid" 2>/dev/null && kill -KILL -- "-$pid" 2>/dev/null || true
    echo "$name: stopped"
  else
    echo "$name: not running"
  fi
  rm -f "$pidfile"
}

stop web
stop api

if [[ "${1:-}" != "--keep-db" ]]; then
  if docker info >/dev/null 2>&1; then :; else export USE_SUDO=1; fi
  scripts/compose.sh stop mysql >/dev/null 2>&1 && echo "mysql: stopped"
fi
