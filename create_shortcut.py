from __future__ import annotations

import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter

from engine.config import BASE_DIR


def _draw_thick_polyline(
    draw: ImageDraw.ImageDraw,
    pts: list[tuple[float, float]],
    width: int,
    color: tuple[int, int, int, int],
) -> None:
    r = width / 2.0
    for i in range(len(pts) - 1):
        draw.line([pts[i], pts[i + 1]], fill=color, width=width)
    for x, y in pts:
        draw.ellipse([(x - r, y - r), (x + r, y + r)], fill=color)


def ensure_icon(force: bool = False) -> str:
    assets_dir = os.path.join(BASE_DIR, "assets")
    os.makedirs(assets_dir, exist_ok=True)
    ico_path = os.path.join(assets_dir, "wavedesk.ico")
    png_path = os.path.join(assets_dir, "wavedesk.png")
    if not force and os.path.isfile(ico_path) and os.path.isfile(png_path):
        return ico_path

    # Render at 1024x1024 and downsample with LANCZOS for crisp anti-aliased edges
    S = 1024
    pad = 48
    rad = 228

    # Base squircle mask
    mask = Image.new("L", (S, S), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([(pad, pad), (S - pad, S - pad)], radius=rad, fill=255)

    # Dark obsidian base + dual ambient glow (coral-crimson top-right + electric cyan bottom-left)
    bg = Image.new("RGBA", (S, S), (12, 13, 18, 255))
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse([(420, -140), (1180, 620)], fill=(255, 88, 88, 170))
    gdraw.ellipse([(-180, 480), (540, 1180)], fill=(56, 189, 248, 115))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=160))
    bg = Image.alpha_composite(bg, glow)

    # Subtle inner border highlight
    border_layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(border_layer)
    bdraw.rounded_rectangle(
        [(pad + 6, pad + 6), (S - pad - 6, S - pad - 6)],
        radius=rad - 6,
        outline=(255, 255, 255, 46),
        width=12,
    )
    bg = Image.alpha_composite(bg, border_layer)

    # Bold geometric rising W-Wave crest monogram
    mark_glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    mgdraw = ImageDraw.Draw(mark_glow)
    main_pts = [(220, 420), (350, 690), (512, 370), (674, 650), (804, 325)]
    _draw_thick_polyline(mgdraw, main_pts, 86, (255, 97, 97, 130))
    mark_glow = mark_glow.filter(ImageFilter.GaussianBlur(radius=34))
    bg = Image.alpha_composite(bg, mark_glow)

    fg = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    fdraw = ImageDraw.Draw(fg)
    sub_pts = [(265, 675), (382, 770), (540, 560), (696, 745), (812, 540)]
    _draw_thick_polyline(fdraw, sub_pts, 46, (255, 112, 102, 235))
    _draw_thick_polyline(fdraw, main_pts, 74, (248, 250, 252, 255))
    fdraw.ellipse([(766, 200), (842, 276)], fill=(255, 204, 77, 255))
    bg = Image.alpha_composite(bg, fg)

    # Apply rounded squircle mask
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    out.paste(bg, (0, 0), mask)

    preview = out.resize((256, 256), Image.Resampling.LANCZOS)
    preview.save(png_path, format="PNG")
    out.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    return ico_path


def write_portable_batch_files() -> tuple[str, str]:
    """Generates portable CRLF ASCII install.bat and start_app.bat without user-specific paths."""
    start_bat = os.path.join(BASE_DIR, "start_app.bat")
    start_lines = [
        "@echo off",
        'cd /d "%~dp0"',
        'if exist "venv\\Scripts\\pythonw.exe" (',
        '    start "" "venv\\Scripts\\pythonw.exe" app.py %*',
        "    exit /b 0",
        ")",
        "where pythonw >nul 2>&1",
        "if %errorlevel%==0 (",
        '    start "" pythonw app.py %*',
        "    exit /b 0",
        ")",
        "where py >nul 2>&1",
        "if %errorlevel%==0 (",
        '    start "" pyw -3.12 app.py %*',
        "    exit /b 0",
        ")",
        "where python >nul 2>&1",
        "if %errorlevel%==0 (",
        "    python app.py %*",
        "    exit /b %errorlevel%",
        ")",
        "echo Python 3.11+ not found. Run install.bat or install Python from python.org.",
        "pause",
    ]
    with open(start_bat, "wb") as f:
        f.write(("\r\n".join(start_lines) + "\r\n").encode("ascii"))

    install_bat = os.path.join(BASE_DIR, "install.bat")
    install_lines = [
        "@echo off",
        "title WaveDesk - Installer",
        'cd /d "%~dp0"',
        "echo [1/3] Checking Python...",
        'set "PY_CMD="',
        "where py >nul 2>&1 && set \"PY_CMD=py -3.12\"",
        'if "%PY_CMD%"=="" (where python >nul 2>&1 && set "PY_CMD=python")',
        'if "%PY_CMD%"=="" (',
        "    echo ERROR: Python not found. Install Python 3.12 and check 'Add to PATH'.",
        "    pause",
        "    exit /b 1",
        ")",
        "if not exist \"venv\\Scripts\\python.exe\" (",
        "    echo [2/3] Creating virtual environment...",
        "    %PY_CMD% -m venv venv",
        ")",
        "echo [2/3] Installing requirements...",
        '"venv\\Scripts\\python.exe" -m pip install --upgrade pip',
        '"venv\\Scripts\\python.exe" -m pip install -r requirements.txt',
        "echo [3/3] Creating Desktop shortcut...",
        '"venv\\Scripts\\python.exe" create_shortcut.py',
        "echo.",
        "echo Done! Launch WaveDesk via the Desktop shortcut or start_app.bat.",
        "pause",
    ]
    with open(install_bat, "wb") as f:
        f.write(("\r\n".join(install_lines) + "\r\n").encode("ascii"))

    return install_bat, start_bat


def _create_lnk(lnk_path: str, target: str, args: str, workdir: str, icon: str, desc: str) -> None:
    if sys.platform != "win32":
        raise RuntimeError("_create_lnk is only supported on Windows")
    ps = (
        "$W = New-Object -ComObject WScript.Shell;"
        "$S = $W.CreateShortcut($env:PW_LNK);"
        "$S.TargetPath = $env:PW_TARGET;"
        "$S.Arguments = $env:PW_ARGS;"
        "$S.WorkingDirectory = $env:PW_WORKDIR;"
        "$S.IconLocation = $env:PW_ICON;"
        "$S.Description = $env:PW_DESC;"
        "$S.Save()"
    )
    env = os.environ.copy()
    env["PW_LNK"] = lnk_path
    env["PW_TARGET"] = target
    env["PW_ARGS"] = args
    env["PW_WORKDIR"] = workdir
    env["PW_ICON"] = f"{icon},0"
    env["PW_DESC"] = desc
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], check=True, env=env)


def _create_windows_shortcuts(icon: str) -> list[str]:
    write_portable_batch_files()
    venv_pyw = os.path.join(BASE_DIR, "venv", "Scripts", "pythonw.exe")
    if os.path.isfile(venv_pyw):
        target = venv_pyw
    else:
        py_dir = os.path.dirname(sys.executable)
        pyw = os.path.join(py_dir, "pythonw.exe")
        target = pyw if os.path.isfile(pyw) else sys.executable

    created: list[str] = []
    local_lnk = os.path.join(BASE_DIR, "WaveDesk.lnk")
    _create_lnk(local_lnk, target, "app.py", BASE_DIR, icon, "Запуск WaveDesk")
    created.append(local_lnk)

    demo_lnk = os.path.join(BASE_DIR, "WaveDesk (Demo).lnk")
    _create_lnk(demo_lnk, target, "app.py --demo", BASE_DIR, icon, "Быстрый запуск Демо-версии WaveDesk")
    created.append(demo_lnk)

    desk_res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"],
        check=True,
        capture_output=True,
        text=True,
    )
    desktop = desk_res.stdout.strip()
    if desktop and os.path.isdir(desktop):
        desk_lnk = os.path.join(desktop, "WaveDesk.lnk")
        _create_lnk(desk_lnk, target, "app.py", BASE_DIR, icon, "Запуск WaveDesk")
        created.append(desk_lnk)
    return created


def _create_linux_shortcuts() -> list[str]:
    apps_dir = os.path.join(os.path.expanduser("~"), ".local", "share", "applications")
    os.makedirs(apps_dir, exist_ok=True)
    png_icon = os.path.join(BASE_DIR, "assets", "wavedesk.png")
    start_sh = os.path.join(BASE_DIR, "start_app.sh")
    exec_cmd = f'"{start_sh}"' if os.path.isfile(start_sh) else f'"{sys.executable}" "{os.path.join(BASE_DIR, "app.py")}"'

    desktop_path = os.path.join(apps_dir, "wavedesk.desktop")
    content = "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        "Version=1.0",
        "Name=WaveDesk",
        "Comment=WaveDesk Multi-Marketplace Seller Assistant",
        f"Path={BASE_DIR}",
        f"Exec={exec_cmd}",
        f"Icon={png_icon}",
        "Terminal=false",
        "Categories=Utility;Network;",
        "StartupNotify=true",
    ]) + "\n"
    with open(desktop_path, "wb") as f:
        f.write(content.encode("utf-8"))
    os.chmod(desktop_path, 0o755)
    return [desktop_path]


def _create_macos_shortcuts() -> list[str]:
    created: list[str] = []
    cmd_path = os.path.join(BASE_DIR, "WaveDesk.command")
    cmd_content = "\n".join([
        "#!/usr/bin/env bash",
        'cd "$(dirname "$0")"',
        'if [ -x "./start_app.sh" ]; then',
        '  exec ./start_app.sh "$@"',
        'elif [ -x "./venv/bin/python" ]; then',
        '  exec ./venv/bin/python app.py "$@"',
        "else",
        '  exec python3 app.py "$@"',
        "fi",
    ]) + "\n"
    with open(cmd_path, "wb") as f:
        f.write(cmd_content.encode("utf-8"))
    os.chmod(cmd_path, 0o755)
    created.append(cmd_path)

    demo_cmd_path = os.path.join(BASE_DIR, "WaveDesk (Demo).command")
    demo_content = "\n".join([
        "#!/usr/bin/env bash",
        'cd "$(dirname "$0")"',
        'exec ./WaveDesk.command --demo "$@"',
    ]) + "\n"
    with open(demo_cmd_path, "wb") as f:
        f.write(demo_content.encode("utf-8"))
    os.chmod(demo_cmd_path, 0o755)
    created.append(demo_cmd_path)
    return created


def create_shortcuts() -> list[str]:
    icon = ensure_icon()
    if sys.platform == "win32":
        return _create_windows_shortcuts(icon)
    if sys.platform == "darwin":
        return _create_macos_shortcuts()
    return _create_linux_shortcuts()


if __name__ == "__main__":
    for p in create_shortcuts():
        print("Created:", p)
