#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [ -x "./venv/bin/python" ]; then
  PY_BIN="./venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PY_BIN="python3"
else
  echo "ERROR: python3 not found. Run ./install.sh first."
  exit 1
fi

exec "$PY_BIN" app.py "$@"
