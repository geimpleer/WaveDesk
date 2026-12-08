from __future__ import annotations

import argparse
import os
import subprocess
import sys
import threading
import time
import webbrowser

from __init__ import APP_NAME, VERSION
from backend.server import create_server
from engine.config import BASE_DIR, resolve_path
from engine.utils import patch_requests


def _find_app_browser() -> str | None:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{APP_NAME} v{VERSION}")
    parser.add_argument("--demo", action="store_true", help="Автоматически запустить Демо-режим")
    parser.add_argument("--no-window", action="store_true", help="Запустить только локальный сервер без окна")
    parser.add_argument("--port", type=int, default=0, help="Порт локального сервера (0 = авто)")
    args = parser.parse_args(argv)

    os.chdir(BASE_DIR)
    patch_requests()

    stop_event = threading.Event()
    httpd, controller, port = create_server(port=args.port, on_shutdown=stop_event.set)
    url = f"http://127.0.0.1:{port}/"

    if args.demo:
        controller.login_demo()

    srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True, name="pw-desktop-http")
    srv_thread.start()

    try:
        if args.no_window:
            print(f"{APP_NAME} v{VERSION} running at {url}", flush=True)
            while not stop_event.wait(0.5):
                pass
            return 0

        # 1. Native embedded WebView2 window if pywebview is installed
        try:
            import webview  # type: ignore

            window = webview.create_window(f"{APP_NAME} v{VERSION}", url, width=1280, height=820, min_size=(960, 640))
            window.events.closed += lambda: stop_event.set()
            webview.start()
            return 0
        except ImportError:
            pass

        # 2. Standalone Windows app-mode window via Edge / Chrome
        browser = _find_app_browser()
        if browser:
            profile_dir = resolve_path(os.path.join("runtime", "app_profile"))
            os.makedirs(profile_dir, exist_ok=True)
            proc = subprocess.Popen(
                [
                    browser,
                    f"--app={url}",
                    f"--user-data-dir={profile_dir}",
                    "--window-size=1280,820",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--disable-background-mode",
                    "--disable-features=msEdgeStartupBoost",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            start_ts = time.time()
            while not stop_event.is_set():
                now = time.time()
                if controller.active_streams > 0:
                    stop_event.wait(0.5)
                    continue
                if not controller.ever_connected:
                    # Allow up to 60s for cold browser startup (e.g. fresh Windows / Sandbox)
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
        webbrowser.open(url)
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
