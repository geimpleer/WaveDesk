from __future__ import annotations

import json
import mimetypes
import os
import select
import socket
import socketserver
import threading
import time
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable
from urllib.parse import parse_qs, urlparse

from __init__ import VERSION
from backend.app_state import AppController
from engine.config import BUNDLE_DIR

FRONTEND_DIR = os.path.join(BUNDLE_DIR, "frontend")
ICON_PATH = os.path.join(BUNDLE_DIR, "assets", "wavedesk.ico")
PNG_ICON_PATH = os.path.join(BUNDLE_DIR, "assets", "wavedesk.png")

mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("application/javascript", ".js")

LOOPBACK_ADDRS = frozenset({"127.0.0.1", "::1", "::ffff:127.0.0.1"})


def _q(qs: dict[str, list[str]], key: str, default: str | None = None) -> str | None:
    vals = qs.get(key)
    if not vals:
        return default
    return vals[0]


class _DesktopRequestHandler(BaseHTTPRequestHandler):
    controller: AppController

    def log_message(self, format: str, *args) -> None:
        return

    def _is_loopback(self) -> bool:
        addr = (self.client_address[0] if self.client_address else "") or ""
        return addr.strip() in LOOPBACK_ADDRS

    def _extract_lan_token(self) -> str:
        hdr_token = (self.headers.get("X-WaveDesk-Token") or "").strip()
        if hdr_token:
            return hdr_token
        raw_cookie = self.headers.get("Cookie") or ""
        if not raw_cookie:
            return ""
        try:
            jar = SimpleCookie()
            jar.load(raw_cookie)
            morsel = jar.get("pw_lan_token")
            return morsel.value.strip() if morsel else ""
        except Exception:
            return ""

    def _is_lan_token_trusted(self) -> bool:
        if self._is_loopback():
            return True
        tok = self._extract_lan_token()
        return bool(tok and self.controller.is_lan_token_valid(tok))

    def _is_lan_authorized(self) -> bool:
        if self._is_loopback():
            return True
        if not self.controller.requires_lan_pin():
            return True
        return self._is_lan_token_trusted()

    def _send_lan_unauthorized(self) -> None:
        self._send_json(
            {
                "error": "Требуется PIN-код для доступа по сети",
                "lan_auth_required": True,
            },
            HTTPStatus.UNAUTHORIZED,
        )

    def _send_json(
        self,
        payload: dict,
        status: int = HTTPStatus.OK,
        extra_headers: list[tuple[str, str]] | None = None,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers:
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _send_csv(self, csv_text: str, filename: str) -> None:
        body = csv_text.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw.strip() else {}

    def _serve_file(self, abs_path: str, mime: str | None = None) -> None:
        if not os.path.isfile(abs_path):
            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
            return
        if abs_path.endswith(".webmanifest"):
            ctype = mime or "application/manifest+json; charset=utf-8"
        elif abs_path.endswith(".js"):
            ctype = mime or "application/javascript; charset=utf-8"
        else:
            guessed, _ = mimetypes.guess_type(abs_path)
            ctype = mime or (
                f"{guessed}; charset=utf-8"
                if guessed and guessed.startswith("text/")
                else guessed or "application/octet-stream"
            )
        with open(abs_path, "rb") as f:
            data = f.read()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _serve_static(self, rel_path: str) -> None:
        clean = rel_path.lstrip("/") or "index.html"
        if clean == "favicon.ico" and os.path.isfile(ICON_PATH):
            self._serve_file(ICON_PATH, "image/x-icon")
            return
        if clean == "icon.png" and os.path.isfile(PNG_ICON_PATH):
            self._serve_file(PNG_ICON_PATH, "image/png")
            return
        if clean == "manifest.webmanifest":
            self._serve_file(os.path.join(FRONTEND_DIR, "manifest.webmanifest"), "application/manifest+json; charset=utf-8")
            return
        if clean == "sw.js":
            self._serve_file(os.path.join(FRONTEND_DIR, "sw.js"), "application/javascript; charset=utf-8")
            return

        frontend_root = os.path.abspath(FRONTEND_DIR)
        target = os.path.abspath(os.path.join(frontend_root, clean))
        try:
            if os.path.commonpath([frontend_root, target]) != frontend_root:
                self._send_json({"error": "Forbidden"}, HTTPStatus.FORBIDDEN)
                return
        except ValueError:
            self._send_json({"error": "Forbidden"}, HTTPStatus.FORBIDDEN)
            return
        self._serve_file(target)

    def _handle_keepalive(self) -> None:
        c = self.controller
        self.close_connection = True
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        c.client_stream_open()
        last_ping = time.time()
        try:
            self.wfile.write(b"event: ready\ndata: ok\n\n")
            self.wfile.flush()
            while not c.shutdown_event.is_set():
                try:
                    readable, _, errored = select.select([self.connection], [], [self.connection], 0.5)
                except (OSError, ValueError):
                    break
                if errored:
                    break
                if readable:
                    try:
                        chunk = self.connection.recv(16, socket.MSG_PEEK)
                    except OSError:
                        break
                    if not chunk:
                        break
                    try:
                        self.connection.recv(len(chunk))
                    except OSError:
                        break
                now = time.time()
                if now - last_ping >= 3.0:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    c.touch_heartbeat()
                    last_ping = now
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            c.client_stream_close()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        try:
            if not path.startswith("/api/"):
                self.controller.touch_heartbeat()
                self._serve_static(path)
                return

            c = self.controller
            if path == "/api/health":
                self._send_json({"ok": True, "version": VERSION})
                return

            if not self._is_lan_authorized():
                self._send_lan_unauthorized()
                return

            c.touch_heartbeat()
            pin_visible = self._is_lan_token_trusted()
            platform = _q(qs, "platform")

            if path == "/api/keepalive":
                self._handle_keepalive()
                return
            if path == "/api/auth/status":
                self._send_json(c.auth_status(include_pin=pin_visible))
            elif path == "/api/marketplaces":
                self._send_json(c.list_marketplaces())
            elif path == "/api/marketplaces/overview":
                self._send_json(c.get_marketplaces_overview())
            elif path == "/api/network/info":
                self._send_json(c.get_network_info(include_pin=pin_visible))
            elif path == "/api/dashboard":
                self._send_json(c.dashboard(platform=platform, include_pin=pin_visible))
            elif path == "/api/warehouse":
                self._send_json(c.warehouse_snapshot(_q(qs, "search", "") or ""))
            elif path == "/api/warehouse/export.csv":
                self._send_csv(c.warehouse_export_csv(), "warehouse_issued.csv")
            elif path == "/api/chats":
                self._send_json(c.list_chats(platform=platform))
            elif path == "/api/chats/messages":
                self._send_json(c.get_chat_messages(_q(qs, "chat_id", "") or "", platform=platform))
            elif path == "/api/deals":
                self._send_json(c.list_deals(_q(qs, "status", "ALL") or "ALL", platform=platform))
            elif path == "/api/deals/problem-templates":
                self._send_json(c.get_problem_templates(platform=platform))
            elif path == "/api/deals/export.csv":
                self._send_csv(c.export_deals_csv(platform=platform), "deals.csv")
            elif path == "/api/items":
                self._send_json(c.list_items(_q(qs, "status", "APPROVED") or "APPROVED", platform=platform))
            elif path == "/api/reviews":
                r_raw = _q(qs, "rating", "") or ""
                rating = int(r_raw) if r_raw.isdigit() and int(r_raw) > 0 else None
                self._send_json(c.list_reviews_and_stats(rating, platform=platform))
            elif path == "/api/profile":
                self._send_json(c.get_profile_and_transactions(platform=platform, include_pin=pin_visible))
            elif path == "/api/diagnostics":
                self._send_json(c.run_diagnostics())
            elif path == "/api/backup/export":
                self._send_json(c.export_backup())
            elif path == "/api/automation":
                self._send_json(c.get_automation_settings())
            elif path == "/api/modules":
                self._send_json(c.list_modules())
            else:
                self._send_json({"error": f"Unknown endpoint {path}"}, HTTPStatus.NOT_FOUND)
        except Exception as e:
            err_payload = {"error": str(e)}
            if getattr(e, "unsupported", False):
                err_payload["unsupported"] = True
            self._send_json(err_payload, HTTPStatus.BAD_REQUEST)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            c = self.controller
            if path != "/api/network/unlock" and not self._is_lan_authorized():
                self._send_lan_unauthorized()
                return

            c.touch_heartbeat()
            body = self._read_json()
            platform = body.get("platform")

            if path == "/api/network/unlock":
                token = c.verify_lan_pin(body.get("pin", ""))
                self._send_json(
                    {"ok": True, "token": token},
                    extra_headers=[
                        ("Set-Cookie", f"pw_lan_token={token}; HttpOnly; SameSite=Lax; Path=/"),
                    ],
                )
            elif path == "/api/heartbeat":
                c.touch_heartbeat()
                self._send_json({"ok": True})
            elif path == "/api/auth/login-demo":
                self._send_json(c.login_demo())
            elif path == "/api/auth/login-saved":
                self._send_json(c.login_saved(body.get("username")))
            elif path == "/api/auth/login-cookie":
                self._send_json(
                    c.login_cookie(
                        body.get("cookies", ""),
                        body.get("user_agent", ""),
                        body.get("proxy", ""),
                    )
                )
            elif path == "/api/marketplaces/select":
                self._send_json(c.select_marketplace(body.get("platform", "")))
            elif path == "/api/marketplaces/connect":
                self._send_json(c.connect_marketplace(body))
            elif path == "/api/marketplaces/disconnect":
                self._send_json(c.disconnect_marketplace(body.get("platform", "")))
            elif path == "/api/ui/theme":
                self._send_json(c.set_theme(body.get("theme", "")))
            elif path == "/api/ui/perf":
                self._send_json(c.set_perf_mode(body.get("perf_mode", "")))
            elif path == "/api/ui/snow":
                self._send_json(c.set_snow_mode(bool(body.get("snow_enabled", False))))
            elif path == "/api/ui/onboarding":
                self._send_json(c.set_onboarding(body))
            elif path == "/api/network/settings":
                if not self._is_lan_token_trusted() and c.requires_lan_pin():
                    self._send_lan_unauthorized()
                    return
                self._send_json(c.update_network_settings(body))
            elif path == "/api/auth/import-console":
                self._send_json(c.import_from_console())
            elif path == "/api/auth/logout":
                self._send_json(c.logout())
            elif path == "/api/engine/toggle-pause":
                self._send_json(c.toggle_pause(platform=platform))
            elif path == "/api/demo/simulate":
                self._send_json(c.simulate_demo_event(body.get("kind", "random"), platform=platform))
            elif path == "/api/warehouse/ingest":
                self._send_json(c.warehouse_ingest(body.get("raw_text", ""), body.get("target_shelf_id", "AUTO")))
            elif path == "/api/warehouse/shelf/save":
                self._send_json(c.warehouse_upsert_shelf(body))
            elif path == "/api/warehouse/shelf/delete":
                self._send_json(c.warehouse_delete_shelf(body.get("shelf_id", "")))
            elif path == "/api/warehouse/shelf/clear":
                self._send_json(c.warehouse_clear_shelf(body.get("shelf_id", "")))
            elif path == "/api/warehouse/item/delete":
                self._send_json(c.warehouse_remove_item(body.get("shelf_id", ""), int(body.get("index", -1))))
            elif path == "/api/chats/send":
                self._send_json(
                    c.send_chat_message(
                        body.get("chat_id", ""),
                        body.get("text", ""),
                        body.get("image_base64", ""),
                        body.get("filename", "image.png"),
                        platform=platform,
                    )
                )
            elif path == "/api/chats/read":
                self._send_json(c.mark_chat_read(body.get("chat_id", ""), platform=platform))
            elif path == "/api/deals/update":
                self._send_json(c.update_deal_status(body.get("deal_id", ""), body.get("status", ""), platform=platform))
            elif path == "/api/deals/problem":
                self._send_json(
                    c.report_deal_problem(
                        body.get("deal_id", ""),
                        body.get("description", ""),
                        body.get("template_id"),
                        platform=platform,
                    )
                )
            elif path == "/api/items/create":
                self._send_json(
                    c.create_item(
                        body.get("name", ""),
                        int(body.get("price", 0)),
                        body.get("description", ""),
                        body.get("category", ""),
                        platform=platform,
                    )
                )
            elif path == "/api/items/update":
                self._send_json(
                    c.update_item(
                        body.get("item_id", ""),
                        body.get("name", ""),
                        int(body.get("price", 0)),
                        body.get("description", ""),
                        platform=platform,
                    )
                )
            elif path == "/api/items/delete":
                self._send_json(c.delete_item(body.get("item_id", ""), platform=platform))
            elif path == "/api/items/bump":
                self._send_json(c.bump_item(body.get("item_id", ""), platform=platform))
            elif path == "/api/items/restore":
                self._send_json(c.restore_item(body.get("item_id", ""), platform=platform))
            elif path == "/api/items/bump-all":
                self._send_json(c.bump_all(platform=platform))
            elif path == "/api/items/restore-all":
                self._send_json(c.restore_all(platform=platform))
            elif path == "/api/items/market-check":
                self._send_json(c.market_check(body.get("item_id", ""), platform=platform))
            elif path == "/api/backup/import":
                self._send_json(c.import_backup(body))
            elif path == "/api/profile/withdraw":
                self._send_json(c.request_withdrawal_now())
            elif path == "/api/automation/toggles":
                self._send_json(c.update_automation_toggles(body))
            elif path == "/api/automation/lists/save":
                self._send_json(c.update_filter_lists(body.get("target", ""), body.get("included", ""), body.get("excluded", "")))
            elif path == "/api/automation/extras/save":
                self._send_json(c.update_extras(body))
            elif path == "/api/automation/reprice/save":
                self._send_json(c.update_reprice_settings(body))
            elif path == "/api/automation/reprice/run":
                self._send_json(
                    c.run_auto_reprice_now(
                        platform=body.get("platform"),
                        step_rub=body.get("step_rub"),
                        min_price=body.get("min_price"),
                    )
                )
            elif path == "/api/telegram/settings":
                self._send_json(c.update_telegram_settings(body))
            elif path == "/api/telegram/test":
                self._send_json(c.test_telegram_alert(body))
            elif path == "/api/automation/auto-delivery/add":
                self._send_json(
                    c.add_auto_delivery(
                        body.get("keyphrases", []),
                        bool(body.get("piece", True)),
                        body.get("goods", []),
                        body.get("message", []),
                    )
                )
            elif path == "/api/automation/auto-delivery/delete":
                self._send_json(c.delete_auto_delivery(int(body.get("index", -1))))
            elif path == "/api/automation/commands/save":
                self._send_json(c.save_custom_command(body.get("name", ""), body.get("text", "")))
            elif path == "/api/automation/commands/delete":
                self._send_json(c.delete_custom_command(body.get("name", "")))
            elif path == "/api/automation/fast-replies/add":
                self._send_json(c.add_fast_reply(body.get("text", "")))
            elif path == "/api/automation/fast-replies/delete":
                self._send_json(c.delete_fast_reply(int(body.get("index", -1))))
            elif path == "/api/automation/messages/update":
                self._send_json(c.update_event_message(body.get("key", ""), bool(body.get("enabled")), body.get("text", "")))
            elif path == "/api/modules/action":
                self._send_json(c.module_action(body.get("uuid", ""), body.get("action", "")))
            elif path == "/api/shutdown":
                self._send_json({"ok": True})
                c.shutdown()
            else:
                self._send_json({"error": f"Unknown endpoint {path}"}, HTTPStatus.NOT_FOUND)
        except Exception as e:
            err_payload = {"error": str(e)}
            if getattr(e, "unsupported", False):
                err_payload["unsupported"] = True
            self._send_json(err_payload, HTTPStatus.BAD_REQUEST)


class _DesktopHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = host or "localhost"
        self.server_port = port


def create_server(
    host: str = "127.0.0.1",
    port: int = 0,
    on_shutdown: Callable | None = None,
    controller: AppController | None = None,
):
    ctrl = controller if controller is not None else AppController(
        on_shutdown=on_shutdown,
        primary_host=host,
        primary_port=port,
    )

    class BoundHandler(_DesktopRequestHandler):
        pass

    BoundHandler.controller = ctrl
    httpd = _DesktopHTTPServer((host, port), BoundHandler)
    actual_port = httpd.server_address[1]
    ctrl.set_server_binding(host, actual_port, _DesktopHTTPServer, BoundHandler)
    return httpd, ctrl, actual_port


def start_server(
    host: str = "127.0.0.1",
    port: int = 0,
    on_shutdown: Callable | None = None,
    controller: AppController | None = None,
):
    httpd, ctrl, actual_port = create_server(
        host=host,
        port=port,
        on_shutdown=on_shutdown,
        controller=controller,
    )
    threading.Thread(target=httpd.serve_forever, daemon=True, name="pw-desktop-http").start()
    return httpd, ctrl, actual_port
