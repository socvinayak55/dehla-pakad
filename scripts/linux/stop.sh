#!/usr/bin/env bash
# Stops a Dehla Pakad server previously started with start.sh.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
PID_FILE="$ROOT_DIR/run/server.pid"

if [ ! -f "$PID_FILE" ]; then
    echo "No PID file found - Dehla Pakad doesn't look like it's running (or wasn't started with start.sh)."
    exit 0
fi

TARGET_PID="$(cat "$PID_FILE")"
if [ -z "$TARGET_PID" ]; then
    echo "PID file is empty, removing it."
    rm -f "$PID_FILE"
    exit 0
fi

if ! kill -0 "$TARGET_PID" 2>/dev/null; then
    echo "Process $TARGET_PID is not running. Cleaning up stale PID file."
    rm -f "$PID_FILE"
    exit 0
fi

kill "$TARGET_PID"
for _ in 1 2 3 4 5; do
    kill -0 "$TARGET_PID" 2>/dev/null || break
    sleep 0.5
done
if kill -0 "$TARGET_PID" 2>/dev/null; then
    kill -9 "$TARGET_PID" 2>/dev/null || true
fi

rm -f "$PID_FILE"
echo "Dehla Pakad (PID $TARGET_PID) stopped."
