#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

echo "[1/4] Checking Python 3.11+..."
if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 not found. Install Python 3.11+ (macOS: brew install python, Linux: apt/dnf install python3 python3-venv)."
  exit 1
fi

if ! python3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"; then
  echo "ERROR: Python 3.11+ is required. Found: $(python3 --version)"
  exit 1
fi

if [ ! -x "./venv/bin/python" ]; then
  echo "[2/4] Creating virtual environment (venv/)..."
  python3 -m venv venv
else
  echo "[2/4] Using existing virtual environment (venv/)..."
fi

echo "[3/4] Installing dependencies from requirements.txt..."
./venv/bin/python -m pip install --upgrade pip
./venv/bin/python -m pip install -r requirements.txt

echo "[4/4] Creating desktop/launcher shortcuts..."
if [ -f "./start_app.sh" ]; then
  chmod +x ./start_app.sh
fi
./venv/bin/python create_shortcut.py

echo ""
echo "WaveDesk installation complete!"
echo "Usage:"
echo "  ./start_app.sh          # Launch WaveDesk desktop window"
echo "  ./start_app.sh --demo   # Launch directly in Demo sandbox"
echo "  ./start_app.sh --lan    # Launch with LAN access for Android / iPhone"
