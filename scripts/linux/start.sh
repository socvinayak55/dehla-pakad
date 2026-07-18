#!/usr/bin/env bash
# Starts the Dehla Pakad server in the background and records its PID
# so stop.sh can find it later.
#
# Usage: scripts/linux/start.sh [port] [bind-host]
#   port        HTTP port to serve on (default 8000)
#   bind-host   Host/interface to bind to (default 0.0.0.0, i.e. reachable on the LAN)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
VENV_PYTHON="$ROOT_DIR/.venv/bin/python"
SERVER_SCRIPT="$ROOT_DIR/backend/server.py"
RUN_DIR="$ROOT_DIR/run"
LOG_DIR="$ROOT_DIR/logs"
PID_FILE="$RUN_DIR/server.pid"

PORT="${1:-8000}"
BIND_HOST="${2:-0.0.0.0}"

mkdir -p "$RUN_DIR" "$LOG_DIR"

if [ -f "$PID_FILE" ]; then
    EXISTING_PID="$(cat "$PID_FILE")"
    if [ -n "$EXISTING_PID" ] && kill -0 "$EXISTING_PID" 2>/dev/null; then
        echo "Dehla Pakad is already running (PID $EXISTING_PID)."
        echo "Stop it first with scripts/linux/stop.sh if you want to restart it."
        exit 0
    else
        rm -f "$PID_FILE"
    fi
fi

if [ ! -x "$VENV_PYTHON" ]; then
    echo "Virtual environment not found. Run scripts/linux/install.sh first." >&2
    exit 1
fi

OUT_LOG="$LOG_DIR/server.out.log"
ERR_LOG="$LOG_DIR/server.err.log"

cd "$ROOT_DIR/backend"
nohup "$VENV_PYTHON" "$SERVER_SCRIPT" --host "$BIND_HOST" --port "$PORT" >"$OUT_LOG" 2>"$ERR_LOG" &
SERVER_PID=$!
echo "$SERVER_PID" > "$PID_FILE"

sleep 1
if ! kill -0 "$SERVER_PID" 2>/dev/null; then
    echo "Server failed to start. Last log lines:" >&2
    tail -n 20 "$ERR_LOG" >&2 || true
    rm -f "$PID_FILE"
    exit 1
fi

echo "Dehla Pakad started (PID $SERVER_PID)."
echo "Logs: $OUT_LOG  /  $ERR_LOG"
echo "Open http://localhost:$PORT in your browser (other players use your LAN IP)."
echo "Stop it with:  scripts/linux/stop.sh"
