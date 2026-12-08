from __future__ import annotations

import os
import subprocess
import sys

from engine.config import BASE_DIR


def build() -> None:
    """Bundles WaveDesk into a standalone dist/WaveDesk.exe (no Python needed on target PC)."""
    try:
        __import__("PyInstaller")
    except ImportError:
        print("Installing pyinstaller...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])

    from create_shortcut import ensure_icon

    ico = ensure_icon()
    cacert = os.path.join(BASE_DIR, "playerokapi", "cacert.pem")
    frontend = os.path.join(BASE_DIR, "frontend")
    assets = os.path.join(BASE_DIR, "assets")

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "WaveDesk",
        f"--icon={ico}",
        f"--add-data={frontend};frontend",
        f"--add-data={assets};assets",
        f"--add-data={cacert};playerokapi",
        "--collect-all=curl_cffi",
        "--collect-all=tls_requests",
        "--collect-data=certifi",
        "--collect-submodules=playerokapi",
        "--hidden-import=socks",
        os.path.join(BASE_DIR, "app.py"),
    ]
    print("Running:", " ".join(cmd))
    subprocess.check_call(cmd, cwd=BASE_DIR)
    print("Build finished:", os.path.join(BASE_DIR, "dist", "WaveDesk.exe"))


if __name__ == "__main__":
    build()
