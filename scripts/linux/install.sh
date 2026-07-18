#!/usr/bin/env bash
# Installs Dehla Pakad's Python dependencies into a local virtual
# environment (.venv at the project root). Safe to re-run.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
VENV_DIR="$ROOT_DIR/.venv"
REQUIREMENTS="$ROOT_DIR/backend/requirements.txt"

echo "Dehla Pakad - install (Linux)"

PYTHON_BIN=""
for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
        PYTHON_BIN="$candidate"
        break
    fi
done

if [ -z "$PYTHON_BIN" ]; then
    echo "Python 3.9+ was not found on PATH. Install it (e.g. 'sudo apt install python3 python3-venv') and re-run this script." >&2
    exit 1
fi

echo "Using $("$PYTHON_BIN" --version) at $(command -v "$PYTHON_BIN")"

if [ ! -d "$VENV_DIR" ]; then
    echo "Creating virtual environment at $VENV_DIR ..."
    if ! "$PYTHON_BIN" -m venv "$VENV_DIR"; then
        echo "Failed to create a virtual environment. On Debian/Ubuntu you may need: sudo apt install python3-venv" >&2
        exit 1
    fi
else
    echo "Virtual environment already exists at $VENV_DIR, reusing it."
fi

VENV_PYTHON="$VENV_DIR/bin/python"
if [ ! -x "$VENV_PYTHON" ]; then
    echo "Virtual environment looks broken (no bin/python found). Delete $VENV_DIR and re-run this script." >&2
    exit 1
fi

echo "Upgrading pip..."
"$VENV_PYTHON" -m pip install --upgrade pip --quiet

echo "Installing backend dependencies from $REQUIREMENTS ..."
"$VENV_PYTHON" -m pip install -r "$REQUIREMENTS"

echo ""
echo "Install complete."
echo "Start the server with:  scripts/linux/start.sh"
