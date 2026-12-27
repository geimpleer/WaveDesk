from __future__ import annotations

import argparse
import inspect
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from typing import Any

from __init__ import APP_NAME, VERSION
from backend.server import create_server
from engine.config import BASE_DIR, Settings, resolve_path
from engine.utils import patch_requests


def _find_app_browser() -> str | None:
    """Finds a Chromium/Edge binary capable of --app mode across Windows, macOS, and Linux."""
    if sys.platform == "win32":
        pf86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
        pf = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        local_app = os.environ.get("LOCALAPPDATA", "")
        candidates = [
            os.path.join(pf86, "Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join(pf, "Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join(pf, "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(pf86, "Google", "Chrome", "Application", "chrome.exe"),
        ]
        if local_app:
            candidates.append(os.path.join(local_app, "Google", "Chrome", "Application", "chrome.exe"))
        for path in candidates:
            if os.path.isfile(path):
                return path
        return None

    if sys.platform == "darwin":
        home = os.path.expanduser("~")
        candidates = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            os.path.join(home, "Applications", "Google Chrome.app", "Contents", "MacOS", "Google Chrome"),
            os.path.join(home, "Applications", "Microsoft Edge.app", "Contents", "MacOS", "Microsoft Edge"),
            os.path.join(home, "Applications", "Brave Browser.app", "Contents", "MacOS", "Brave Browser"),
            os.path.join(home, "Applications", "Chromium.app", "Contents", "MacOS", "Chromium"),
        ]
        for path in candidates:
            if os.path.isfile(path):
                return path
        return None

    for name in (
        "google-chrome",
        "google-chrome-stable",
        "chromium",
        "chromium-browser",
        "microsoft-edge",
        "microsoft-edge-stable",
        "brave-browser",
    ):
        found = shutil.which(name)
        if found:
            return found
    return None


def _discover_lan_ipv4() -> list[str]:
    """Returns non-loopback local IPv4 addresses for LAN printing."""
    try:
        from engine.utils import get_lan_ipv4_addresses  # type: ignore

        ips = get_lan_ipv4_addresses()
        if ips:
            return ips
    except Exception:
        pass

    ips: list[str] = []
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("8.8.8.8", 80))
            ip = sock.getsockname()[0]
            if ip and not ip.startswith(("127.", "169.254.")):
                ips.append(ip)
        finally:
            sock.close()
    except OSError:
        pass

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith(("127.", "169.254.")) and ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    return ips


def _ensure_lan_pin() -> tuple[bool, str]:
    cfg = Settings.get("config") or {}
    net = cfg.setdefault("network", {})
    require_pin = bool(net.get("require_pin", True))
    pin = str(net.get("pin") or "").strip()
    if require_pin and not pin:
        pin = f"{secrets.randbelow(900000) + 100000}"
        net["pin"] = pin
        Settings.set("config", cfg)
    return require_pin, pin


def _print_lan_banner(controller: Any, port: int) -> None:
    urls: list[str] = []
    require_pin = True
    pin = ""

    if hasattr(controller, "get_network_info"):
        try:
            info = controller.get_network_info()
            urls = list(info.get("urls") or [])
            require_pin = bool(info.get("require_pin", True))
            pin = str(info.get("pin") or "")
        except Exception:
            pass

    if not urls:
        ips = _discover_lan_ipv4()
        urls = [f"http://{ip}:{port}/" for ip in ips]

    if require_pin and not pin:
        require_pin, pin = _ensure_lan_pin()

    print("LAN access enabled:", flush=True)
    if urls:
        for u in urls:
            print(f"  -> {u}", flush=True)
    else:
        print(f"  -> http://<your-lan-ip>:{port}/", flush=True)
    if require_pin:
        print(f"LAN PIN: {pin}", flush=True)
    else:
        print("LAN PIN: disabled", flush=True)


def _create_http_server(bind_host: str, target_port: int, on_shutdown: Any):
    sig = inspect.signature(create_server)
    kwargs: dict[str, Any] = {"port": target_port, "on_shutdown": on_shutdown}
    if "host" in sig.parameters:
        kwargs["host"] = bind_host
    return create_server(**kwargs)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{APP_NAME} v{VERSION}")
    parser.add_argument("--demo", action="store_true", help="Автоматически запустить Демо-режим")
    parser.add_argument("--no-window", action="store_true", help="Запустить только локальный сервер без окна")
    parser.add_argument("--port", type=int, default=0, help="Порт локального сервера (0 = авто)")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Хост привязки HTTP-сервера")
    parser.add_argument("--lan", action="store_true", help="Включить доступ по локальной сети (0.0.0.0)")
    args = parser.parse_args(argv)

    os.chdir(BASE_DIR)
    patch_requests()

    cfg = Settings.get("config") or {}
    net_cfg = cfg.get("network") or {}

    bind_host = "0.0.0.0" if args.lan else (args.host or "127.0.0.1")
    target_port = int(args.port or 0)
    used_configured_lan_port = False
    if args.lan and target_port == 0:
        configured_port = int(net_cfg.get("port") or 18420)
        if configured_port > 0:
            target_port = configured_port
            used_configured_lan_port = True

    stop_event = threading.Event()

    def _handle_signal(signum: int, frame: Any) -> None:
        stop_event.set()

    try:
        signal.signal(signal.SIGINT, _handle_signal)
        if hasattr(signal, "SIGTERM"):
            signal.signal(signal.SIGTERM, _handle_signal)
    except ValueError:
        pass

    try:
        httpd, controller, port = _create_http_server(bind_host, target_port, stop_event.set)
    except OSError:
        if used_configured_lan_port:
            httpd, controller, port = _create_http_server(bind_host, 0, stop_event.set)
        else:
            raise

    local_url = f"http://127.0.0.1:{port}/"

    if args.demo:
        controller.login_demo()

    srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True, name="pw-desktop-http")
    srv_thread.start()

    try:
        if args.lan or bind_host == "0.0.0.0":
            print(f"{APP_NAME} v{VERSION} running at {local_url}", flush=True)
            _print_lan_banner(controller, port)
        elif args.no_window:
            print(f"{APP_NAME} v{VERSION} running at {local_url}", flush=True)

        if args.no_window:
            while not stop_event.wait(0.5):
                pass
            return 0

        # 1. Native embedded WebView window if pywebview is installed
        try:
            import webview  # type: ignore

            window = webview.create_window(
                f"{APP_NAME} v{VERSION}",
                local_url,
                width=1280,
                height=820,
                min_size=(960, 640),
            )
            if not args.lan:
                def _on_closed() -> None:
                    if not getattr(controller, "lan_active", False):
                        stop_event.set()

                window.events.closed += _on_closed
            webview.start()
            if args.lan or getattr(controller, "lan_active", False):
                while not stop_event.wait(0.5):
                    pass
            return 0
        except ImportError:
            pass

        # 2. Standalone app-mode window via Edge / Chrome / Chromium
        browser = _find_app_browser()
        if browser:
            profile_dir = resolve_path(os.path.join("runtime", "app_profile"))
            os.makedirs(profile_dir, exist_ok=True)
            cmd = [
                browser,
                f"--app={local_url}",
                f"--user-data-dir={profile_dir}",
                "--window-size=1280,820",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-mode",
            ]
            if sys.platform == "win32":
                cmd.append("--disable-features=msEdgeStartupBoost")

            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            start_ts = time.time()
            while not stop_event.is_set():
                now = time.time()
                if args.lan or getattr(controller, "lan_active", False):
                    stop_event.wait(0.5)
                    continue
                if controller.active_streams > 0:
                    stop_event.wait(0.5)
                    continue
                if not controller.ever_connected:
                    # Allow up to 60s for cold browser startup
                    if proc.poll() is not None and (now - start_ts) > 60:
                        break
                elif controller.had_stream:
                    # Window closed (SSE stream dropped); allow 4s grace for F5 page reload
                    if (now - controller.last_client_seen) > 4.0:
                        break
                elif proc.poll() is not None and (now - controller.last_client_seen) > 15.0:
                    # Fallback when SSE was unavailable and launcher process already exited
                    break
                stop_event.wait(0.5)
            return 0

        # 3. Fallback to default web browser
        webbrowser.open(local_url)
        while not stop_event.wait(0.5):
            pass
        return 0
    finally:
        controller.shutdown()
        httpd.shutdown()
        httpd.server_close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(0)
    except Exception:
        import traceback

        log_dir = resolve_path("logs")
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, "desktop_crash.log"), "a", encoding="utf-8") as f:
            traceback.print_exc(file=f)
        raise
