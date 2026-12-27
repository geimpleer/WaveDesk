from __future__ import annotations

import os
import subprocess
import sys

from engine.config import BASE_DIR


def _expected_output_paths() -> list[str]:
    dist_dir = os.path.join(BASE_DIR, "dist")
    if sys.platform == "win32":
        return [os.path.join(dist_dir, "WaveDesk.exe")]
    if sys.platform == "darwin":
        app_bundle = os.path.join(dist_dir, "WaveDesk.app")
        bin_path = os.path.join(dist_dir, "WaveDesk")
        if os.path.exists(app_bundle):
            return [app_bundle, bin_path] if os.path.exists(bin_path) else [app_bundle]
        return [bin_path]
    return [os.path.join(dist_dir, "WaveDesk")]


def build() -> None:
    """Bundles WaveDesk into a standalone executable (Windows .exe, macOS .app/binary, Linux binary)."""
    try:
        __import__("PyInstaller")
    except ImportError:
        print("Installing pyinstaller...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])

    from create_shortcut import ensure_icon

    ico = ensure_icon()
    png = os.path.join(BASE_DIR, "assets", "wavedesk.png")
    icon_arg = ico if sys.platform == "win32" else (png if os.path.isfile(png) else ico)

    cacert = os.path.join(BASE_DIR, "playerokapi", "cacert.pem")
    frontend = os.path.join(BASE_DIR, "frontend")
    assets = os.path.join(BASE_DIR, "assets")
    spec_dir = os.path.join(BASE_DIR, "build")
    os.makedirs(spec_dir, exist_ok=True)
    sep = os.pathsep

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
        f"--specpath={spec_dir}",
        f"--icon={icon_arg}",
        f"--add-data={frontend}{sep}frontend",
        f"--add-data={assets}{sep}assets",
    ]
    if os.path.isfile(cacert):
        cmd.append(f"--add-data={cacert}{sep}playerokapi")

    cmd.extend([
        "--collect-all=curl_cffi",
        "--collect-all=tls_requests",
        "--collect-data=certifi",
        "--collect-submodules=backend",
        "--collect-submodules=engine",
        "--collect-submodules=marketplaces",
        "--collect-submodules=playerokapi",
        "--hidden-import=bs4",
        "--hidden-import=lxml",
        "--hidden-import=socks",
        os.path.join(BASE_DIR, "app.py"),
    ])
    print("Running:", " ".join(cmd))
    subprocess.check_call(cmd, cwd=BASE_DIR)

    outputs = _expected_output_paths()
    print("Build finished:", ", ".join(outputs))


if __name__ == "__main__":
    build()
