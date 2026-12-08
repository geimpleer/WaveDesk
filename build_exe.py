from __future__ import annotations

import os
import subprocess
import sys

from engine.config import BASE_DIR


def build() -> None:
    """Bundles WaveDesk into dist/WaveDesk.exe using PyInstaller."""
    for pkg in ("PyInstaller", "webview"):
        try:
            __import__(pkg)
        except ImportError:
            pip_name = "pyinstaller" if pkg == "PyInstaller" else "pywebview"
            print(f"Installing {pip_name}...")
            subprocess.check_call([sys.executable, "-m", "pip", "install", pip_name])

    ico = os.path.join(BASE_DIR, "assets", "wavedesk.ico")
    cacert = os.path.join(BASE_DIR, "playerokapi", "cacert.pem")
    frontend = os.path.join(BASE_DIR, "frontend")
    assets = os.path.join(BASE_DIR, "assets")

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--windowed",
        "--name",
        "WaveDesk",
        f"--icon={ico}",
        f"--add-data={frontend};frontend",
        f"--add-data={assets};assets",
        f"--add-data={cacert};playerokapi",
        os.path.join(BASE_DIR, "app.py"),
    ]
    print("Running:", " ".join(cmd))
    subprocess.check_call(cmd, cwd=BASE_DIR)
    print("Build finished:", os.path.join(BASE_DIR, "dist", "WaveDesk.exe"))


if __name__ == "__main__":
    build()
