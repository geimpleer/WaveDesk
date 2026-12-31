from __future__ import annotations

import asyncio
import csv
import hashlib
import hmac
import io
import os
import secrets
import shutil
import threading
import time
from typing import Any

from __init__ import APP_NAME, VERSION
from engine.bot_engine import PlayerokBotEngine
from engine.config import BASE_DIR, Data, Settings, resolve_path
from engine.modules import (
    connect_modules,
    disable_module,
    enable_module,
    get_modules,
    load_modules,
    reload_module,
    set_modules,
)
from engine.utils import (
    format_iso_msk,
    generate_qr_svg,
    get_lan_ipv4_addresses,
    get_stats,
    is_cookies_valid,
    is_proxy_working,
    mask_cookie,
    mask_proxy,
    mask_secret,
    read_cached_orders,
)
from engine.notifier import dispatch_telegram_event, send_telegram_message
from engine.warehouse import WarehouseManager
from marketplaces.base import PLATFORMS
from marketplaces.manager import MarketplaceManager
from marketplaces.playerok_adapter import PlayerokAdapter


SECRET_BACKUP_KEYS = frozenset({
    "cookies",
    "golden_key",
    "api_key",
    "bot_token",
    "password",
    "token",
    "pin",
})


class UnsupportedOperationError(RuntimeError):
    """Raised when a marketplace does not support a requested action."""

    unsupported = True


def _strip_secret_keys(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {
            k: _strip_secret_keys(v)
            for k, v in obj.items()
            if str(k).lower() not in SECRET_BACKUP_KEYS
        }
    if isinstance(obj, list):
        return [_strip_secret_keys(item) for item in obj]
    return obj


class AppController:
    """Thread-safe controller bridging the Desktop/Mobile UI and MarketplaceManager."""

    VALID_THEMES = ("obsidian", "terminal", "light", "emerald", "winter")
    THEME_ALIASES = {
        "raycast": "obsidian",
        "binance": "terminal",
        "apple": "light",
        "supabase": "emerald",
        "arctic": "winter",
        "ny": "winter",
        "newyear": "winter",
    }
    VALID_PERF_MODES = ("auto", "lite", "full")

    def __init__(
        self,
        on_shutdown=None,
        primary_host: str = "127.0.0.1",
        primary_port: int = 0,
    ):
        self.engine: PlayerokBotEngine | None = None
        self.lock = threading.RLock()
        self.on_shutdown = on_shutdown
        self.shutdown_event = threading.Event()
        self.last_heartbeat = time.time()
        self.last_client_seen = self.last_heartbeat
        self.ever_connected = False
        self.had_stream = False
        self.active_streams = 0
        self._modules_loaded = False

        self.warehouse = WarehouseManager()
        self.marketplaces = MarketplaceManager(warehouse=self.warehouse)

        self.primary_host = primary_host or "127.0.0.1"
        self.primary_port = int(primary_port or 0)
        self._server_cls: Any = None
        self._handler_cls: Any = None
        self._lan_server: Any = None
        self._lan_thread: threading.Thread | None = None
        self._lan_port: int = 0
        self._lan_secret = secrets.token_bytes(32)

    @property
    def lan_active(self) -> bool:
        if self.primary_host == "0.0.0.0":
            return True
        return self._lan_server is not None

    def set_server_binding(
        self,
        host: str,
        port: int,
        server_cls: Any = None,
        handler_cls: Any = None,
    ) -> None:
        with self.lock:
            self.primary_host = host or "127.0.0.1"
            self.primary_port = int(port or 0)
            if server_cls is not None:
                self._server_cls = server_cls
            if handler_cls is not None:
                self._handler_cls = handler_cls

    def _ensure_modules(self) -> None:
        if self._modules_loaded:
            return
        mods = load_modules()
        set_modules(mods)
        asyncio.run(connect_modules(mods))
        self._modules_loaded = True

    def touch_heartbeat(self) -> None:
        now = time.time()
        self.ever_connected = True
        self.last_heartbeat = now
        self.last_client_seen = now

    def client_stream_open(self) -> None:
        now = time.time()
        with self.lock:
            self.active_streams += 1
            self.ever_connected = True
            self.had_stream = True
            self.last_heartbeat = now
            self.last_client_seen = now

    def client_stream_close(self) -> None:
        now = time.time()
        with self.lock:
            self.active_streams = max(0, self.active_streams - 1)
            self.last_client_seen = now

    def _stop_engine(self) -> None:
        if self.engine is not None:
            try:
                self.engine.stop()
            finally:
                self.engine = None

    def _sync_engine_ref(self) -> None:
        self.engine = self.marketplaces.playerok_engine

    def _is_authenticated(self) -> bool:
        return self.marketplaces.any_connected() or (self.engine is not None)

    def _require_connected(self) -> None:
        if not self._is_authenticated():
            raise RuntimeError("Вы не вошли в аккаунт")

    def _resolve_adapter(self, platform: str | None = None):
        self._require_connected()
        target = (platform or self.marketplaces.active_platform or "playerok").strip().lower()
        adapter = self.marketplaces.get_adapter(target)
        if not adapter.connected:
            raise RuntimeError(f"Площадка {adapter.meta['name']} не подключена")
        return adapter

    def _account_summary(self) -> dict | None:
        if self.engine:
            acc = self.engine.account
            prof = acc.profile
            bal = getattr(prof, "balance", None)
            return {
                "id": acc.id,
                "username": acc.username,
                "email": getattr(prof, "email", "-") or "-",
                "rating": getattr(prof, "rating", 0) or 0,
                "reviews_count": getattr(prof, "reviews_count", 0) or 0,
                "is_demo": self.engine.is_demo,
                "paused": self.engine.paused,
                "platform": "playerok",
                "mode": "demo" if self.engine.is_demo else "live",
                "balance": {
                    "value": float(bal.value) if bal and bal.value is not None else 0.0,
                    "available": float(bal.available) if bal and bal.available is not None else 0.0,
                    "withdrawable": float(bal.withdrawable) if bal and bal.withdrawable is not None else 0.0,
                    "pending": float(bal.pending_income) if bal and bal.pending_income is not None else 0.0,
                    "frozen": float(bal.frozen) if bal and bal.frozen is not None else 0.0,
                },
            }
        active_ad = self.marketplaces.get_adapter(self.marketplaces.active_platform)
        if active_ad.connected:
            return active_ad.account_summary()
        for p in PLATFORMS:
            ad = self.marketplaces.get_adapter(p)
            if ad.connected:
                return ad.account_summary()
        return None

    # --- LAN Security & Network Settings ---
    def requires_lan_pin(self) -> bool:
        cfg = Settings.get("config") or {}
        net = cfg.get("network") or {}
        return bool(net.get("require_pin", True))

    def _sign_lan_nonce(self, nonce: str) -> str:
        return hmac.new(self._lan_secret, nonce.encode("utf-8"), hashlib.sha256).hexdigest()

    def issue_lan_token(self) -> str:
        nonce = secrets.token_hex(16)
        sig = self._sign_lan_nonce(nonce)
        return f"{nonce}.{sig}"

    def is_lan_token_valid(self, token: str) -> bool:
        raw = (token or "").strip()
        if "." not in raw:
            return False
        nonce, sig = raw.split(".", 1)
        if not nonce or not sig:
            return False
        expected = self._sign_lan_nonce(nonce)
        return hmac.compare_digest(expected, sig)

    def verify_lan_pin(self, pin: str) -> str:
        with self.lock:
            cfg = Settings.get("config") or {}
            net = cfg.setdefault("network", {})
            if not bool(net.get("require_pin", True)):
                return self.issue_lan_token()
            expected = str(net.get("pin") or "").strip()
            if not expected:
                expected = f"{secrets.randbelow(900000) + 100000}"
                net["pin"] = expected
                Settings.set("config", cfg)
            provided = str(pin or "").strip()
            if not provided or not hmac.compare_digest(provided, expected):
                raise ValueError("Неверный PIN-код")
            return self.issue_lan_token()

    def _start_lan_listener(self, target_port: int) -> None:
        old_srv = None
        with self.lock:
            if self.primary_host == "0.0.0.0":
                return
            if self._lan_server is not None:
                if target_port <= 0 or self._lan_port == target_port:
                    return
                old_srv = self._lan_server
                self._lan_server = None
                self._lan_port = 0
                self._lan_thread = None

        if old_srv is not None:
            try:
                old_srv.shutdown()
            except Exception:
                pass
            try:
                old_srv.server_close()
            except Exception:
                pass

        with self.lock:
            if self.primary_host == "0.0.0.0" or self._lan_server is not None:
                return
            if self._server_cls is None or self._handler_cls is None:
                return

            bind_port = int(target_port) if int(target_port or 0) > 0 else 18420
            if self.primary_port > 0 and bind_port == self.primary_port:
                bind_port = bind_port + 1 if bind_port < 65535 else 0
            try:
                lan_srv = self._server_cls(("0.0.0.0", bind_port), self._handler_cls)
            except OSError:
                lan_srv = self._server_cls(("0.0.0.0", 0), self._handler_cls)

            self._lan_server = lan_srv
            self._lan_port = lan_srv.server_address[1]
            self._lan_thread = threading.Thread(
                target=lan_srv.serve_forever,
                daemon=True,
                name="pw-desktop-lan",
            )
            self._lan_thread.start()

    def _stop_lan_listener(self) -> None:
        with self.lock:
            srv = self._lan_server
            self._lan_server = None
            self._lan_port = 0
            self._lan_thread = None
        if srv is not None:
            try:
                srv.shutdown()
            except Exception:
                pass
            try:
                srv.server_close()
            except Exception:
                pass

    def get_network_info(self, include_pin: bool = True) -> dict:
        with self.lock:
            cfg = Settings.get("config") or {}
            net = cfg.setdefault("network", {})
            lan_enabled = bool(net.get("lan_enabled", False))
            require_pin = bool(net.get("require_pin", True))
            pin = str(net.get("pin") or "").strip()

            if (lan_enabled or self.lan_active) and require_pin and not pin:
                pin = f"{secrets.randbelow(900000) + 100000}"
                net["pin"] = pin
                Settings.set("config", cfg)

            if self.primary_host == "0.0.0.0":
                active_port = self.primary_port
            elif self._lan_server is not None:
                active_port = self._lan_port
            else:
                active_port = int(net.get("port") or 18420)

            ips = get_lan_ipv4_addresses() if self.lan_active else []
            urls = [f"http://{ip}:{active_port}/" for ip in ips] if self.lan_active and active_port > 0 else []
            qr_svg = generate_qr_svg(urls[0]) if urls else ""

            return {
                "lan_enabled": bool(self.lan_active),
                "lan_active": self.lan_active,
                "primary_host": self.primary_host,
                "port": active_port,
                "require_pin": require_pin,
                "pin": pin if include_pin else "",
                "urls": urls,
                "qr_svg": qr_svg,
            }

    def update_network_settings(self, payload: dict[str, Any]) -> dict:
        with self.lock:
            cfg = Settings.get("config") or {}
            net = cfg.setdefault("network", {})

            if "lan_enabled" in payload:
                net["lan_enabled"] = bool(payload["lan_enabled"])
            if "require_pin" in payload:
                net["require_pin"] = bool(payload["require_pin"])
            if "port" in payload and payload["port"] is not None:
                p = int(payload["port"])
                if not (1 <= p <= 65535):
                    raise ValueError("Порт должен быть от 1 до 65535")
                net["port"] = p

            if payload.get("regenerate_pin"):
                net["pin"] = f"{secrets.randbelow(900000) + 100000}"
                self._lan_secret = secrets.token_bytes(32)
            elif "pin" in payload:
                raw_pin = str(payload["pin"] or "").strip()
                if raw_pin:
                    if not raw_pin.isdigit() or not (4 <= len(raw_pin) <= 12):
                        raise ValueError("PIN-код должен содержать от 4 до 12 цифр")
                    net["pin"] = raw_pin
                else:
                    net["pin"] = ""
                self._lan_secret = secrets.token_bytes(32)

            if net.get("lan_enabled") and not str(net.get("pin") or "").strip():
                net["pin"] = f"{secrets.randbelow(900000) + 100000}"

            Settings.set("config", cfg)
            lan_enabled = bool(net.get("lan_enabled"))
            lan_port = int(net.get("port") or 18420)

        if lan_enabled:
            self._start_lan_listener(lan_port)
        else:
            self._stop_lan_listener()

        return {"ok": True, **self.get_network_info(include_pin=True)}

    # --- Auth & UI State ---
    def auth_status(self, include_pin: bool = False) -> dict:
        with self.lock:
            cfg = Settings.get("config") or {}
            api_cfg = cfg["playerok"]["api"]
            saved_cookies = api_cfg.get("cookies", "")
            saved_proxy = api_cfg.get("proxy", "")
            profiles = Data.get("profiles") or []
            console_dir = os.path.join(os.path.dirname(BASE_DIR), "playerwave-console", "bot_settings")
            return {
                "app_name": APP_NAME,
                "version": VERSION,
                "authenticated": self._is_authenticated(),
                "account": self._account_summary(),
                "active_platform": self.marketplaces.active_platform,
                "marketplaces": self.marketplaces.list_statuses(),
                "has_saved_cookie": is_cookies_valid(saved_cookies),
                "saved_cookie_mask": mask_cookie(saved_cookies) if saved_cookies else "",
                "saved_proxy_mask": mask_proxy(saved_proxy),
                "saved_user_agent": api_cfg.get("user_agent", ""),
                "can_import_console": os.path.exists(os.path.join(console_dir, "config.json")),
                "theme": self._theme_name(cfg),
                "perf_mode": self._perf_mode(cfg),
                "snow_enabled": bool((cfg.get("ui") or {}).get("snow_enabled", False)),
                "onboarding": self._onboarding_state(cfg),
                "network": self.get_network_info(include_pin=include_pin),
                "profiles": [
                    {
                        "username": p.get("username", "?"),
                        "cookie_mask": mask_cookie(p.get("cookies", "")),
                        "proxy_mask": mask_proxy(p.get("proxy", "")),
                        "last_login": p.get("last_login", "-"),
                    }
                    for p in profiles
                ],
            }

    @classmethod
    def _theme_name(cls, cfg: dict) -> str:
        raw = str((cfg.get("ui") or {}).get("theme") or "obsidian").strip().lower()
        t = cls.THEME_ALIASES.get(raw, raw)
        return t if t in cls.VALID_THEMES else "obsidian"

    @classmethod
    def _perf_mode(cls, cfg: dict) -> str:
        raw = str((cfg.get("ui") or {}).get("perf_mode") or "auto").strip().lower()
        return raw if raw in cls.VALID_PERF_MODES else "auto"

    def set_theme(self, theme: str) -> dict:
        raw = str(theme or "").strip().lower()
        t = self.THEME_ALIASES.get(raw, raw)
        if t not in self.VALID_THEMES:
            raise ValueError(f"Неизвестная тема: {theme}")
        with self.lock:
            cfg = Settings.get("config")
            cfg.setdefault("ui", {})["theme"] = t
            Settings.set("config", cfg)
            return {"ok": True, "theme": t}

    def set_perf_mode(self, perf_mode: str) -> dict:
        raw = str(perf_mode or "").strip().lower()
        if raw not in self.VALID_PERF_MODES:
            raise ValueError(f"Неизвестный режим производительности: {perf_mode}")
        with self.lock:
            cfg = Settings.get("config")
            cfg.setdefault("ui", {})["perf_mode"] = raw
            Settings.set("config", cfg)
            return {"ok": True, "perf_mode": raw}

    def set_snow_mode(self, enabled: bool) -> dict:
        with self.lock:
            cfg = Settings.get("config")
            cfg.setdefault("ui", {})["snow_enabled"] = bool(enabled)
            Settings.set("config", cfg)
            return {"ok": True, "snow_enabled": bool(enabled)}

    @staticmethod
    def _onboarding_state(cfg: dict) -> dict:
        ui = cfg.get("ui", {}) or {}
        raw_q = ui.get("completed_quests") or []
        quests = [str(x) for x in raw_q if isinstance(x, str) and x.strip()]
        return {
            "welcome_done": bool(ui.get("onboarding_welcome_done", False)),
            "tour_done": bool(ui.get("onboarding_tour_done", False)),
            "completed_quests": quests,
            "quests_hidden": bool(ui.get("quests_hidden", False)),
        }

    def set_onboarding(self, payload: dict[str, Any]) -> dict:
        """Stores first-run guide and optional practice quests progress in config.json."""
        with self.lock:
            cfg = Settings.get("config")
            ui = cfg.setdefault("ui", {})
            if payload.get("reset"):
                ui["onboarding_welcome_done"] = False
                ui["onboarding_tour_done"] = False
            if "welcome_done" in payload:
                ui["onboarding_welcome_done"] = bool(payload["welcome_done"])
            if "tour_done" in payload:
                ui["onboarding_tour_done"] = bool(payload["tour_done"])
            quests = [str(x) for x in (ui.get("completed_quests") or []) if isinstance(x, str) and x.strip()]
            if payload.get("reset_quests"):
                quests = []
                ui["quests_hidden"] = False
            if payload.get("complete_quest"):
                qid = str(payload["complete_quest"]).strip()
                if qid and qid not in quests:
                    quests.append(qid)
            if payload.get("uncomplete_quest"):
                qid = str(payload["uncomplete_quest"]).strip()
                quests = [x for x in quests if x != qid]
            ui["completed_quests"] = quests
            if "quests_hidden" in payload:
                ui["quests_hidden"] = bool(payload["quests_hidden"])
            Settings.set("config", cfg)
            return {"ok": True, "onboarding": self._onboarding_state(cfg)}

    def import_from_console(self) -> dict:
        console_root = os.path.join(os.path.dirname(BASE_DIR), "playerwave-console")
        if not os.path.isdir(console_root):
            raise RuntimeError("Папка playerwave-console не найдена рядом с приложением")
        imported = 0
        for sub in ("bot_settings", "bot_data"):
            src_dir = os.path.join(console_root, sub)
            dst_dir = resolve_path(sub)
            if os.path.isdir(src_dir):
                os.makedirs(dst_dir, exist_ok=True)
                for fn in os.listdir(src_dir):
                    if fn.endswith(".json"):
                        shutil.copy2(os.path.join(src_dir, fn), os.path.join(dst_dir, fn))
                        imported += 1
        return {"imported_files": imported, "auth": self.auth_status(include_pin=True)}

    def login_demo(self) -> dict:
        with self.lock:
            self._ensure_modules()
            self._stop_engine()
            res = self.marketplaces.connect_all_demo()
            self.marketplaces.select_platform("playerok")
            self._sync_engine_ref()
            return {
                "ok": True,
                "account": self._account_summary(),
                "active_platform": self.marketplaces.active_platform,
                "marketplaces": self.marketplaces.list_statuses(),
            }

    def _connect_real(self, cookies: str, user_agent: str, proxy: str) -> dict:
        self._ensure_modules()
        res = self.marketplaces.connect_platform(
            "playerok",
            mode="live",
            creds={"cookies": cookies, "user_agent": user_agent, "proxy": proxy},
        )
        self._sync_engine_ref()
        self.marketplaces.select_platform("playerok")
        return {
            "ok": True,
            "account": self._account_summary(),
            "active_platform": self.marketplaces.active_platform,
            "marketplaces": res["marketplaces"],
        }

    def login_saved(self, username: str | None = None) -> dict:
        with self.lock:
            if username:
                profiles = Data.get("profiles") or []
                prof = next((p for p in profiles if p.get("username") == username), None)
                if not prof:
                    raise RuntimeError(f"Профиль @{username} не найден")
                return self._connect_real(prof["cookies"], prof.get("user_agent", ""), prof.get("proxy", ""))

            cfg = Settings.get("config")
            api = cfg["playerok"]["api"]
            if not is_cookies_valid(api.get("cookies", "")):
                raise RuntimeError("Сохранённые Cookie отсутствуют или невалидны")
            return self._connect_real(api["cookies"], api.get("user_agent", ""), api.get("proxy", ""))

    def login_cookie(self, raw_cookie: str, user_agent: str = "", proxy: str = "") -> dict:
        with self.lock:
            return self._connect_real(raw_cookie, user_agent, proxy)

    def logout(self) -> dict:
        with self.lock:
            self.marketplaces.disconnect_all()
            self._stop_engine()
            return {"ok": True}

    # --- Marketplaces API ---
    def list_marketplaces(self) -> dict:
        with self.lock:
            return {
                "active_platform": self.marketplaces.active_platform,
                "marketplaces": self.marketplaces.list_statuses(),
            }

    def get_marketplaces_overview(self) -> dict:
        with self.lock:
            self._require_connected()
            return self.marketplaces.unified_overview()

    def select_marketplace(self, platform: str) -> dict:
        with self.lock:
            active = self.marketplaces.select_platform(platform)
            return {
                "ok": True,
                "active_platform": active,
                "marketplaces": self.marketplaces.list_statuses(),
            }

    def connect_marketplace(self, payload: dict[str, Any]) -> dict:
        with self.lock:
            self._ensure_modules()
            platform = str(payload.get("platform") or "").strip().lower()
            mode = str(payload.get("mode") or "demo").strip().lower()
            cur_active = self.marketplaces.get_adapter(self.marketplaces.active_platform)
            was_active_connected = cur_active.connected

            res = self.marketplaces.connect_platform(platform, mode=mode, creds=payload)
            self._sync_engine_ref()

            if not was_active_connected:
                self.marketplaces.select_platform(platform)

            return {
                "ok": True,
                "platform": res["platform"],
                "mode": res["mode"],
                "account": res["account"],
                "active_platform": self.marketplaces.active_platform,
                "marketplaces": self.marketplaces.list_statuses(),
            }

    def disconnect_marketplace(self, platform: str) -> dict:
        with self.lock:
            key = str(platform or "").strip().lower()
            self.marketplaces.disconnect_platform(key)
            if key == "playerok":
                self._stop_engine()
            if self.marketplaces.active_platform == key and self.marketplaces.any_connected():
                next_p = next((p for p in PLATFORMS if self.marketplaces.is_platform_connected(p)), None)
                if next_p:
                    self.marketplaces.select_platform(next_p)
            return {
                "ok": True,
                "platform": key,
                "active_platform": self.marketplaces.active_platform,
                "marketplaces": self.marketplaces.list_statuses(),
            }

    # --- Dashboard & Simulation ---
    def dashboard(self, platform: str | None = None, include_pin: bool = False) -> dict:
        with self.lock:
            self._require_connected()
            if self.engine is not None:
                self.engine.reload_configs()
            res = self.marketplaces.aggregated_dashboard(platform=platform)
            res["network"] = self.get_network_info(include_pin=include_pin)
            return res

    def toggle_pause(self, platform: str | None = None) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            paused = adapter.toggle_pause()
            return {"paused": paused, "platform": adapter.platform}

    def simulate_demo_event(self, kind: str = "random", platform: str | None = None) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            res = adapter.simulate_event(kind)
            if kind in ("deal", "message"):
                dispatch_telegram_event(
                    kind,
                    f"🌊 WaveDesk ({adapter.meta['name']}): новое событие ({kind})",
                )
            return res

    # --- Warehouse APIs ---
    def warehouse_snapshot(self, search: str = "") -> dict:
        with self.lock:
            self._require_connected()
            return self.warehouse.snapshot(search=search)

    def warehouse_ingest(self, raw_text: str, target_shelf_id: str = "AUTO") -> dict:
        with self.lock:
            self._require_connected()
            res = self.warehouse.ingest_bulk(raw_text, target_shelf_id=target_shelf_id)
            msg = f"🏭 Склад: загружено {res['added']} поз., пропущено дублей: {res['duplicates_skipped']}"
            self.marketplaces.add_log("INFO", msg)
            return {**res, "warehouse": self.warehouse.snapshot()}

    def warehouse_upsert_shelf(self, payload: dict[str, Any]) -> dict:
        with self.lock:
            self._require_connected()
            phrases = payload.get("match_phrases")
            if isinstance(phrases, str):
                phrases = [p.strip() for p in phrases.split(",") if p.strip()]
            sh = self.warehouse.upsert_shelf(
                shelf_id=payload.get("id"),
                name=payload.get("name", "Новая полка"),
                kind=payload.get("kind", "keys"),
                match_phrases=phrases or [],
                default_qty=int(payload.get("default_qty", 1) or 1),
                low_stock_threshold=int(payload.get("low_stock_threshold", 3) or 0),
                stop_restore_on_empty=bool(payload.get("stop_restore_on_empty", True)),
                out_of_stock_message=payload.get("out_of_stock_message", ""),
                unit_cost=float(payload.get("unit_cost", 0.0) or 0.0),
                delivery_template=payload.get("delivery_template", ""),
            )
            return {"shelf": sh, "warehouse": self.warehouse.snapshot()}

    def warehouse_delete_shelf(self, shelf_id: str) -> dict:
        with self.lock:
            self._require_connected()
            self.warehouse.delete_shelf(shelf_id)
            return {"warehouse": self.warehouse.snapshot()}

    def warehouse_clear_shelf(self, shelf_id: str) -> dict:
        with self.lock:
            self._require_connected()
            self.warehouse.clear_shelf_items(shelf_id)
            return {"warehouse": self.warehouse.snapshot()}

    def warehouse_remove_item(self, shelf_id: str, index: int) -> dict:
        with self.lock:
            self._require_connected()
            self.warehouse.remove_shelf_item(shelf_id, index)
            return {"warehouse": self.warehouse.snapshot()}

    def warehouse_export_csv(self) -> str:
        with self.lock:
            self._require_connected()
            return self.warehouse.export_issued_csv()

    # --- Chats ---
    def list_chats(self, platform: str | None = None) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            return {"chats": adapter.list_chats(), "platform": adapter.platform}

    def get_chat_messages(self, chat_id: str, platform: str | None = None) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            return adapter.get_chat_messages(chat_id)

    def send_chat_message(
        self,
        chat_id: str,
        text: str,
        image_base64: str = "",
        filename: str = "image.png",
        platform: str | None = None,
    ) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            return adapter.send_chat_message(chat_id, text, image_base64=image_base64, filename=filename)

    def mark_chat_read(self, chat_id: str, platform: str | None = None) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            return adapter.mark_chat_read(chat_id)

    # --- Deals ---
    def list_deals(self, status_name: str = "ALL", platform: str | None = None) -> dict:
        with self.lock:
            self._require_connected()
            target = (platform or self.marketplaces.active_platform or "playerok").strip().lower()
            if target == "all":
                merged: list[dict[str, Any]] = []
                for p in PLATFORMS:
                    ad = self.marketplaces.get_adapter(p)
                    if ad.connected:
                        merged.extend(ad.list_deals(status_name))
                return {"deals": merged, "platform": "all"}
            adapter = self._resolve_adapter(target)
            return {"deals": adapter.list_deals(status_name), "platform": adapter.platform}

    def export_deals_csv(self, platform: str | None = None) -> str:
        with self.lock:
            res = self.list_deals("ALL", platform=platform)
            buf = io.StringIO()
            writer = csv.writer(buf, delimiter=";")
            writer.writerow(["ID", "Статус", "Покупатель", "Товар", "Цена", "Дата", "Проблема"])
            for d in res["deals"]:
                writer.writerow([
                    d.get("id", "-"),
                    d.get("status", "-"),
                    d.get("buyer", "-"),
                    d.get("item_name", "-"),
                    d.get("price", 0),
                    d.get("created_at", "-"),
                    "Да" if d.get("has_problem") else "Нет",
                ])
            return "\ufeff" + buf.getvalue()

    def update_deal_status(self, deal_id: str, status_name: str, platform: str | None = None) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            return adapter.update_deal(deal_id, status_name)

    def _extract_message_templates(self, eng: PlayerokBotEngine) -> list:
        res = eng.account.get_message_templates()
        if hasattr(res, "message_templates"):
            return list(res.message_templates or [])
        return list(res or [])

    def _extract_verified_cards(self, eng: PlayerokBotEngine) -> list[dict]:
        res = eng.account.get_verified_cards()
        raw_cards = getattr(res, "bank_cards", None)
        if raw_cards is None:
            raw_cards = getattr(res, "cards", None) or []
        out = []
        for c in raw_cards:
            if hasattr(c, "card_last_four"):
                ct = c.card_type.name if getattr(c, "card_type", None) and hasattr(c.card_type, "name") else str(getattr(c, "card_type", "CARD"))
                label = f"{ct} {getattr(c, 'card_first_six', '******')}******{c.card_last_four}"
            else:
                label = f"{getattr(c, 'type', 'CARD')} {getattr(c, 'number', c.id)}"
            out.append({"id": c.id, "label": label})
        return out

    def get_problem_templates(self, platform: str | None = None) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            return {"templates": adapter.get_problem_templates(), "platform": adapter.platform}

    def report_deal_problem(
        self,
        deal_id: str,
        description: str,
        template_id: str | None = None,
        platform: str | None = None,
    ) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            return adapter.report_deal_problem(deal_id, description, template_id)

    # --- Items ---
    def list_items(self, status_name: str = "APPROVED", platform: str | None = None) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            return {"items": adapter.list_items(status_name), "platform": adapter.platform}

    def create_item(
        self,
        name: str,
        price: int,
        description: str = "",
        category: str = "",
        platform: str | None = None,
    ) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            return adapter.create_item(name, price, description, category)

    def update_item(
        self,
        item_id: str,
        name: str,
        price: int,
        description: str = "",
        platform: str | None = None,
    ) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            return adapter.update_item(item_id, name=name, price=price, description=description)

    def delete_item(self, item_id: str, platform: str | None = None) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            return adapter.delete_item(item_id)

    def bump_item(self, item_id: str, platform: str | None = None) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            res = adapter.bump_item(item_id)
            if res.get("ok") is False and res.get("unsupported"):
                raise UnsupportedOperationError(res.get("message") or "Поднятие лотов не поддерживается на этой площадке")
            return res

    def restore_item(self, item_id: str, platform: str | None = None) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            return adapter.restore_item(item_id)

    def bump_all(self, platform: str | None = None) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            res = adapter.bump_all()
            if res.get("ok") is False and res.get("unsupported"):
                raise UnsupportedOperationError(res.get("message") or "Поднятие лотов не поддерживается на этой площадке")
            return res

    def restore_all(self, platform: str | None = None) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            return adapter.restore_all()

    def market_check(self, item_id: str, platform: str | None = None) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            return adapter.market_check(item_id)

    # --- Reviews, Profile, Automation ---
    def list_reviews_and_stats(self, rating: int | None = None, platform: str | None = None) -> dict:
        with self.lock:
            self._require_connected()
            target = (platform or self.marketplaces.active_platform or "playerok").strip().lower()
            cached = read_cached_orders()
            if target == "all":
                revs: list[dict[str, Any]] = []
                for p in PLATFORMS:
                    ad = self.marketplaces.get_adapter(p)
                    if ad.connected:
                        revs.extend(ad.list_reviews(rating=rating))
                return {"reviews": revs, "stats": get_stats(cached, platform="all"), "platform": "all"}
            adapter = self._resolve_adapter(target)
            return {
                "reviews": adapter.list_reviews(rating=rating),
                "stats": get_stats(cached, platform=adapter.platform),
                "platform": adapter.platform,
            }

    def get_profile_and_transactions(self, platform: str | None = None, include_pin: bool = False) -> dict:
        with self.lock:
            adapter = self._resolve_adapter(platform)
            txs = adapter.get_transactions()
            cards = []
            banks = []
            cfg = Settings.get("config") or {}

            if adapter.platform == "playerok" and self.engine is not None:
                try:
                    cards = self._extract_verified_cards(self.engine)
                except Exception:
                    pass
                try:
                    banks = [{"id": b.id, "name": b.name} for b in (self.engine.account.get_sbp_bank_members() or [])]
                except Exception:
                    pass
                api_cfg = cfg["playerok"]["api"]
                proxy_mask = mask_proxy(api_cfg.get("proxy", ""))
                cookie_mask = mask_cookie(api_cfg.get("cookies", "")) if not self.engine.is_demo else "Демо-режим"
            elif adapter.platform == "funpay":
                fp_cfg = (cfg.get("marketplaces") or {}).get("funpay") or {}
                proxy_mask = mask_proxy(fp_cfg.get("proxy", ""))
                cookie_mask = mask_secret(fp_cfg.get("golden_key", "")) if adapter.mode == "live" else "Демо-режим"
            elif adapter.platform == "ggsel":
                gg_cfg = (cfg.get("marketplaces") or {}).get("ggsel") or {}
                proxy_mask = mask_proxy(gg_cfg.get("proxy", ""))
                cookie_mask = f"Seller #{gg_cfg.get('seller_id', '')}" if adapter.mode == "live" else "Демо-режим"
            else:
                proxy_mask = "Без прокси"
                cookie_mask = "Демо-режим"

            return {
                "platform": adapter.platform,
                "account": adapter.account_summary(),
                "proxy_mask": proxy_mask,
                "cookie_mask": cookie_mask,
                "transactions": txs,
                "cards": cards,
                "sbp_banks": banks,
                "network": self.get_network_info(include_pin=include_pin),
            }

    def request_withdrawal_now(self) -> dict:
        with self.lock:
            self._require_connected()
            if not self.engine:
                raise RuntimeError("Вывод средств через WaveDesk поддерживается только при подключённом аккаунте Playerok")
            ok, amount, err = self.engine.request_withdrawal()
            if not ok:
                raise RuntimeError(err or "Ошибка создания заявки на вывод")
            return {"ok": True, "amount": amount}

    def get_automation_settings(self) -> dict:
        with self.lock:
            self._require_connected()
            if self.engine is not None:
                self.engine.reload_configs()
            cfg = Settings.get("config") or {}
            cards = []
            banks = []
            if self.engine is not None:
                try:
                    cards = self._extract_verified_cards(self.engine)
                except Exception:
                    pass
                try:
                    banks = [{"id": b.id, "name": b.name} for b in (self.engine.account.get_sbp_bank_members() or [])]
                except Exception:
                    pass
            extras_safe = _strip_secret_keys(cfg.get("extras", {}))
            tg_raw = (cfg.get("extras") or {}).get("telegram_notify") or {}
            tg_token = str(tg_raw.get("bot_token") or "").strip()
            extras_safe["telegram_notify"] = {
                "enabled": bool(tg_raw.get("enabled", False)),
                "has_token": bool(tg_token),
                "bot_token_mask": mask_secret(tg_token) if tg_token else "",
                "chat_id": str(tg_raw.get("chat_id") or "").strip(),
                "on_deal": bool(tg_raw.get("on_deal", True)),
                "on_delivery": bool(tg_raw.get("on_delivery", True)),
                "on_low_stock": bool(tg_raw.get("on_low_stock", True)),
                "on_message": bool(tg_raw.get("on_message", False)),
            }
            ar_raw = (cfg.get("extras") or {}).get("auto_reprice") or {}
            extras_safe["auto_reprice"] = {
                "enabled": bool(ar_raw.get("enabled", False)),
                "step_rub": max(1, int(ar_raw.get("step_rub", 1) or 1)),
                "min_price": max(1, int(ar_raw.get("min_price", 50) or 50)),
                "interval": max(300, int(ar_raw.get("interval", 1800) or 1800)),
                "last_run": str(ar_raw.get("last_run") or ""),
            }
            return {
                "config": cfg["playerok"],
                "extras": extras_safe,
                "ui": cfg.get("ui", {}),
                "messages": Settings.get("messages") or {},
                "auto_deliveries": Settings.get("auto_deliveries") or [],
                "custom_commands": Settings.get("custom_commands") or {},
                "fast_replies": Settings.get("fast_replies") or [],
                "filter_lists": {
                    "auto_bump_items": Settings.get("auto_bump_items") or {"included": [], "excluded": []},
                    "auto_restore_items": Settings.get("auto_restore_items") or {"included": [], "excluded": []},
                    "auto_complete_deals": Settings.get("auto_complete_deals") or {"included": [], "excluded": []},
                },
                "cards": cards,
                "sbp_banks": banks,
            }

    def update_automation_toggles(self, payload: dict[str, Any]) -> dict:
        with self.lock:
            self._require_connected()
            cfg = Settings.get("config")
            pl = cfg["playerok"]
            mp = cfg.setdefault("marketplaces", {})
            if "auto_bump" in payload:
                pl["auto_bump_items"]["enabled"] = bool(payload["auto_bump"])
            if "auto_bump_all" in payload:
                pl["auto_bump_items"]["all"] = bool(payload["auto_bump_all"])
            if "bump_interval" in payload and int(payload["bump_interval"]) >= 60:
                pl["auto_bump_items"]["interval"] = int(payload["bump_interval"])
            if "auto_restore_sold" in payload:
                pl["auto_restore_items"]["sold"] = bool(payload["auto_restore_sold"])
            if "auto_restore_expired" in payload:
                pl["auto_restore_items"]["expired"] = bool(payload["auto_restore_expired"])
            if "auto_restore_all" in payload:
                pl["auto_restore_items"]["all"] = bool(payload["auto_restore_all"])
            if "auto_complete" in payload:
                pl["auto_complete_deals"]["enabled"] = bool(payload["auto_complete"])
            if "auto_complete_all" in payload:
                pl["auto_complete_deals"]["all"] = bool(payload["auto_complete_all"])
            if "auto_withdrawal_enabled" in payload:
                pl["auto_withdrawal"]["enabled"] = bool(payload["auto_withdrawal_enabled"])
            if "withdrawal_interval" in payload and int(payload["withdrawal_interval"]) >= 300:
                pl["auto_withdrawal"]["interval"] = int(payload["withdrawal_interval"])
            if "withdrawal_type" in payload:
                pl["auto_withdrawal"]["credentials_type"] = str(payload["withdrawal_type"])
            if "sbp_phone" in payload:
                pl["auto_withdrawal"]["sbp_phone_number"] = str(payload["sbp_phone"])
            if "sbp_bank_id" in payload:
                pl["auto_withdrawal"]["sbp_bank_id"] = str(payload["sbp_bank_id"])
            if "card_id" in payload:
                pl["auto_withdrawal"]["card_id"] = str(payload["card_id"])
            if "usdt_address" in payload:
                pl["auto_withdrawal"]["usdt_address"] = str(payload["usdt_address"])
            if "watermark_enabled" in payload:
                pl["watermark"]["enabled"] = bool(payload["watermark_enabled"])
            if "watermark_value" in payload:
                pl["watermark"]["value"] = str(payload["watermark_value"])
            if "read_chat" in payload:
                pl["read_chat"] = bool(payload["read_chat"])
            if "sound_alerts" in payload:
                cfg.setdefault("ui", {})["sound_alerts"] = bool(payload["sound_alerts"])
            if "funpay_auto_deliver" in payload:
                mp.setdefault("funpay", {})["auto_deliver"] = bool(payload["funpay_auto_deliver"])
            if "funpay_auto_raise_lots" in payload:
                mp.setdefault("funpay", {})["auto_raise_lots"] = bool(payload["funpay_auto_raise_lots"])
            if "ggsel_auto_deliver" in payload:
                mp.setdefault("ggsel", {})["auto_deliver"] = bool(payload["ggsel_auto_deliver"])

            Settings.set("config", cfg)
            if self.engine is not None:
                self.engine.reload_configs()
            self.marketplaces.add_log("INFO", "Обновлены настройки автоматизации")
            return {"ok": True, "config": cfg["playerok"]}

    def update_filter_lists(self, target: str, included_lines: str, excluded_lines: str) -> dict:
        with self.lock:
            if target not in ("auto_bump_items", "auto_restore_items", "auto_complete_deals"):
                raise ValueError("Неизвестный список фильтров")
            self._require_connected()

            def _parse(txt: str) -> list[list[str]]:
                out = []
                for line in (txt or "").splitlines():
                    parts = [p.strip() for p in line.split(",") if p.strip()]
                    if parts:
                        out.append(parts)
                return out

            data = {"included": _parse(included_lines), "excluded": _parse(excluded_lines)}
            Settings.set(target, data)
            if self.engine is not None:
                self.engine.reload_configs()
            self.marketplaces.add_log("INFO", f"Обновлены фильтры ({target})")
            return {"ok": True, "data": data}

    def update_extras(self, payload: dict[str, Any]) -> dict:
        with self.lock:
            self._require_connected()
            cfg = Settings.get("config")
            extras = cfg.setdefault("extras", {})
            if "blacklist" in payload:
                raw_bl = payload["blacklist"]
                if isinstance(raw_bl, str):
                    extras["blacklist"] = [x.strip() for x in raw_bl.replace(",", "\n").splitlines() if x.strip()]
                elif isinstance(raw_bl, list):
                    extras["blacklist"] = [str(x).strip() for x in raw_bl if str(x).strip()]
            if "blacklist_block_auto" in payload:
                extras["blacklist_block_auto"] = bool(payload["blacklist_block_auto"])
            if "work_schedule" in payload:
                ws = payload["work_schedule"]
                extras["work_schedule"] = {
                    "enabled": bool(ws.get("enabled", False)),
                    "start_hour": max(0, min(23, int(ws.get("start_hour", 9)))),
                    "end_hour": max(0, min(23, int(ws.get("end_hour", 23)))),
                    "off_hours_message": str(ws.get("off_hours_message", "")),
                }
            if "sound_alerts" in payload:
                cfg.setdefault("ui", {})["sound_alerts"] = bool(payload["sound_alerts"])
            Settings.set("config", cfg)
            if self.engine is not None:
                self.engine.reload_configs()
            self.marketplaces.add_log("INFO", "Обновлены чёрный список и график работы")
            return {"ok": True, "extras": _strip_secret_keys(extras), "ui": cfg.get("ui", {})}

    def update_reprice_settings(self, payload: dict[str, Any]) -> dict:
        with self.lock:
            self._require_connected()
            cfg = Settings.get("config")
            extras = cfg.setdefault("extras", {})
            ar = extras.setdefault("auto_reprice", {})
            if "enabled" in payload:
                ar["enabled"] = bool(payload["enabled"])
            if "step_rub" in payload:
                ar["step_rub"] = max(1, min(500, int(payload["step_rub"] or 1)))
            if "min_price" in payload:
                ar["min_price"] = max(1, int(payload["min_price"] or 50))
            if "interval" in payload:
                ar["interval"] = max(300, int(payload["interval"] or 1800))
            Settings.set("config", cfg)
            self.marketplaces.add_log(
                "AUTO",
                f"🎯 Автоцена: {'вкл' if ar.get('enabled') else 'выкл'} (шаг -{ar.get('step_rub', 1)} ₽, мин. {ar.get('min_price', 50)} ₽)",
            )
            return {"ok": True, "auto_reprice": ar}

    def run_auto_reprice_now(self, platform: str | None = None, step_rub: int | None = None, min_price: int | None = None) -> dict:
        """Smart auto-repricing: undercuts lowest competitor by step_rub without dropping below min_price."""
        with self.lock:
            self._require_connected()
            cfg = Settings.get("config") or {}
            ar = (cfg.get("extras") or {}).get("auto_reprice") or {}
            step = max(1, int(step_rub if step_rub is not None else (ar.get("step_rub") or 1)))
            floor = max(1, int(min_price if min_price is not None else (ar.get("min_price") or 50)))

            target = (platform or self.marketplaces.active_platform or "playerok").strip().lower()
            if target == "all":
                adapters = [self.marketplaces.get_adapter(p) for p in PLATFORMS if self.marketplaces.is_platform_connected(p)]
            else:
                adapters = [self._resolve_adapter(target)]

            checked = 0
            updated = 0
            skipped = 0
            changes: list[dict[str, Any]] = []

            for ad in adapters:
                items = ad.list_items("APPROVED")
                for it in items:
                    checked += 1
                    item_id = str(it.get("id") or "")
                    cur_price = int(round(float(it.get("price") or 0)))
                    if not item_id or cur_price <= 0:
                        skipped += 1
                        continue
                    try:
                        mkt = ad.market_check(item_id)
                    except Exception:
                        skipped += 1
                        continue
                    min_comp = mkt.get("min_price")
                    if min_comp is None:
                        skipped += 1
                        continue
                    desired = max(floor, int(round(float(min_comp))) - step)
                    if desired < cur_price and desired >= floor:
                        try:
                            ad.update_item(
                                item_id,
                                str(it.get("name") or ""),
                                desired,
                                str(it.get("description") or ""),
                            )
                            updated += 1
                            changes.append({
                                "platform": ad.platform,
                                "item_id": item_id,
                                "name": str(it.get("name") or item_id),
                                "old_price": cur_price,
                                "new_price": desired,
                                "min_competitor": float(min_comp),
                            })
                        except Exception:
                            skipped += 1
                    else:
                        skipped += 1

            now_str = time.strftime("%H:%M:%S")
            cfg.setdefault("extras", {}).setdefault("auto_reprice", {})["last_run"] = now_str
            Settings.set("config", cfg)
            self.marketplaces.add_log(
                "AUTO",
                f"🎯 Автоцена ({target}): проверено {checked}, обновлено {updated} (порог ≥ {floor} ₽)",
            )
            return {
                "ok": True,
                "platform": target,
                "checked": checked,
                "updated": updated,
                "skipped": skipped,
                "step_rub": step,
                "min_price": floor,
                "last_run": now_str,
                "changes": changes,
            }

    def update_telegram_settings(self, payload: dict[str, Any]) -> dict:
        with self.lock:
            self._require_connected()
            cfg = Settings.get("config")
            tg = cfg.setdefault("extras", {}).setdefault("telegram_notify", {})
            if "enabled" in payload:
                tg["enabled"] = bool(payload["enabled"])
            if "bot_token" in payload:
                raw_tok = str(payload["bot_token"] or "").strip()
                if payload.get("clear_token"):
                    tg["bot_token"] = ""
                elif raw_tok and "•" not in raw_tok:
                    tg["bot_token"] = raw_tok
            if "chat_id" in payload:
                tg["chat_id"] = str(payload["chat_id"] or "").strip()
            for k in ("on_deal", "on_delivery", "on_low_stock", "on_message"):
                if k in payload:
                    tg[k] = bool(payload[k])
            Settings.set("config", cfg)
            tok = str(tg.get("bot_token") or "").strip()
            self.marketplaces.add_log(
                "INFO",
                f"✈️ Telegram-уведомления: {'включены' if tg.get('enabled') else 'выключены'}",
            )
            return {
                "ok": True,
                "telegram_notify": {
                    "enabled": bool(tg.get("enabled", False)),
                    "has_token": bool(tok),
                    "bot_token_mask": mask_secret(tok) if tok else "",
                    "chat_id": str(tg.get("chat_id") or "").strip(),
                    "on_deal": bool(tg.get("on_deal", True)),
                    "on_delivery": bool(tg.get("on_delivery", True)),
                    "on_low_stock": bool(tg.get("on_low_stock", True)),
                    "on_message": bool(tg.get("on_message", False)),
                },
            }

    def test_telegram_alert(self, payload: dict[str, Any] | None = None) -> dict:
        with self.lock:
            self._require_connected()
            body = payload or {}
            cfg = Settings.get("config") or {}
            tg = (cfg.get("extras") or {}).get("telegram_notify") or {}
            raw_tok = str(body.get("bot_token") or "").strip()
            token = raw_tok if (raw_tok and "•" not in raw_tok) else str(tg.get("bot_token") or "").strip()
            chat_id = str(body.get("chat_id") or tg.get("chat_id") or "").strip()

            if not token or not chat_id:
                active = self.marketplaces.get_adapter(self.marketplaces.active_platform)
                if active.connected and active.mode == "demo":
                    self.marketplaces.add_log("INFO", "✈️ Демо-тест Telegram: уведомление сформировано (для реальной отправки укажите Bot Token и Chat ID)")
                    return {
                        "ok": True,
                        "demo": True,
                        "message": "Демо-режим: уведомление проверено. Укажите Bot Token и Chat ID для реальной отправки в Telegram.",
                    }
                raise ValueError("Укажите Bot Token и Chat ID для отправки тестового уведомления")

        ok, msg = send_telegram_message(
            token,
            chat_id,
            f"🌊 {APP_NAME} v{VERSION} подключён! Уведомления о сделках и складе активны.",
        )
        if not ok:
            raise RuntimeError(msg)
        self.marketplaces.add_log("INFO", "✈️ Тестовое уведомление успешно отправлено в Telegram")
        return {"ok": True, "demo": False, "message": msg}

    def add_auto_delivery(self, keyphrases: list[str], piece: bool, goods: list[str], message: list[str]) -> dict:
        with self.lock:
            self._require_connected()
            kws = [k.strip() for k in keyphrases if k.strip()]
            if not kws:
                raise ValueError("Укажите хотя бы одну ключевую фразу")
            ads = Settings.get("auto_deliveries") or []
            if piece:
                ads.append({"keyphrases": kws, "piece": True, "goods": [g.strip() for g in goods if g.strip()]})
            else:
                ads.append({"keyphrases": kws, "piece": False, "message": [m for m in message if m.strip()]})
            Settings.set("auto_deliveries", ads)
            if self.engine is not None:
                self.engine.reload_configs()
            return {"ok": True, "auto_deliveries": ads}

    def delete_auto_delivery(self, index: int) -> dict:
        with self.lock:
            self._require_connected()
            ads = Settings.get("auto_deliveries") or []
            if 0 <= index < len(ads):
                ads.pop(index)
                Settings.set("auto_deliveries", ads)
                if self.engine is not None:
                    self.engine.reload_configs()
            return {"ok": True, "auto_deliveries": ads}

    def save_custom_command(self, name: str, text: str) -> dict:
        with self.lock:
            self._require_connected()
            cmd = name.strip()
            if not cmd or not text.strip():
                raise ValueError("Укажите команду и текст ответа")
            cmds = Settings.get("custom_commands") or {}
            cmds[cmd] = text.splitlines()
            Settings.set("custom_commands", cmds)
            if self.engine is not None:
                self.engine.reload_configs()
            return {"ok": True, "custom_commands": cmds}

    def delete_custom_command(self, name: str) -> dict:
        with self.lock:
            self._require_connected()
            cmds = Settings.get("custom_commands") or {}
            if name in cmds:
                del cmds[name]
                Settings.set("custom_commands", cmds)
                if self.engine is not None:
                    self.engine.reload_configs()
            return {"ok": True, "custom_commands": cmds}

    def add_fast_reply(self, text: str) -> dict:
        with self.lock:
            self._require_connected()
            if not text.strip():
                raise ValueError("Введите текст шаблона")
            replies = Settings.get("fast_replies") or []
            replies.append(text.strip())
            Settings.set("fast_replies", replies)
            return {"ok": True, "fast_replies": replies}

    def delete_fast_reply(self, index: int) -> dict:
        with self.lock:
            self._require_connected()
            replies = Settings.get("fast_replies") or []
            if 0 <= index < len(replies):
                replies.pop(index)
                Settings.set("fast_replies", replies)
            return {"ok": True, "fast_replies": replies}

    def update_event_message(self, key: str, enabled: bool, text: str) -> dict:
        with self.lock:
            self._require_connected()
            msgs = Settings.get("messages") or {}
            if key not in msgs:
                raise ValueError(f"Неизвестный шаблон {key}")
            msgs[key]["enabled"] = bool(enabled)
            msgs[key]["text"] = text.splitlines()
            Settings.set("messages", msgs)
            if self.engine is not None:
                self.engine.reload_configs()
            return {"ok": True, "messages": msgs}

    def list_modules(self) -> dict:
        with self.lock:
            self._ensure_modules()
            return {
                "modules": [
                    {
                        "uuid": str(m.uuid),
                        "name": m.meta.name,
                        "version": m.meta.version,
                        "description": m.meta.description,
                        "authors": m.meta.authors,
                        "enabled": m.enabled,
                    }
                    for m in get_modules()
                ]
            }

    def module_action(self, mod_uuid: str, action: str) -> dict:
        with self.lock:
            from uuid import UUID

            uid = UUID(mod_uuid)
            if action == "toggle":
                mod = next((m for m in get_modules() if m.uuid == uid), None)
                if not mod:
                    raise ValueError("Модуль не найден")
                ok = asyncio.run(disable_module(uid) if mod.enabled else enable_module(uid))
            elif action == "reload":
                ok = asyncio.run(reload_module(uid))
            elif action == "scan":
                mods = load_modules()
                set_modules(mods)
                asyncio.run(connect_modules(mods))
                ok = True
            else:
                raise ValueError("Неизвестное действие")
            return {"ok": ok, **self.list_modules()}

    def run_diagnostics(self) -> dict:
        with self.lock:
            self._require_connected()
            checks = []

            # 1. Writable directories
            writable_ok = True
            for d in ("bot_settings", "bot_data", "logs", "runtime"):
                p = resolve_path(d)
                try:
                    os.makedirs(p, exist_ok=True)
                    probe = os.path.join(p, ".write_test")
                    with open(probe, "w", encoding="utf-8") as f:
                        f.write("ok")
                    os.remove(probe)
                except Exception:
                    writable_ok = False
            checks.append({"name": "Права записи в папки данных", "ok": writable_ok, "detail": "bot_settings, bot_data, logs, runtime"})

            # 2. Config and Warehouse integrity
            cfg = Settings.get("config") or {}
            wh = self.warehouse.snapshot()
            checks.append({
                "name": "Целостность конфигов и склада",
                "ok": isinstance(cfg, dict) and "playerok" in cfg and isinstance(wh.get("shelves"), list),
                "detail": f"Полок склада: {len(wh.get('shelves') or [])}, остаток: {wh.get('total_stock', 0)} шт.",
            })

            # 3. Marketplace connection checks
            for p in PLATFORMS:
                ad = self.marketplaces.get_adapter(p)
                if not ad.connected:
                    continue
                name = ad.meta["name"]
                if ad.mode == "demo":
                    checks.append({
                        "name": f"Режим площадки {name}",
                        "ok": True,
                        "detail": f"Демо-песочница {name} активна",
                    })
                elif p == "playerok" and self.engine is not None:
                    proxy = cfg["playerok"]["api"].get("proxy", "")
                    proxy_ok = is_proxy_working(proxy) if proxy else True
                    checks.append({
                        "name": "Прокси / Подключение к playerok.com",
                        "ok": proxy_ok and not self.engine.listener_error,
                        "detail": self.engine.listener_error or (f"Прокси {mask_proxy(proxy)} работает" if proxy else "Прямое подключение активно"),
                    })
                else:
                    checks.append({
                        "name": f"Подключение к {name}",
                        "ok": not ad.last_error,
                        "detail": ad.last_error or f"Live-режим {name} активен",
                    })

            all_ok = all(c["ok"] for c in checks)
            return {"ok": all_ok, "checks": checks}

    def export_backup(self) -> dict:
        """Exports portable settings & warehouse WITHOUT account cookies, tokens, API keys, or PIN."""
        with self.lock:
            self._require_connected()
            cfg = Settings.get("config") or {}
            mp_cfg = cfg.get("marketplaces") or {}
            safe_cfg = {
                "watermark": cfg["playerok"]["watermark"],
                "read_chat": cfg["playerok"]["read_chat"],
                "auto_restore_items": cfg["playerok"]["auto_restore_items"],
                "auto_complete_deals": cfg["playerok"]["auto_complete_deals"],
                "auto_bump_items": {k: v for k, v in cfg["playerok"]["auto_bump_items"].items() if k != "last_time"},
                "marketplaces": {
                    "active": mp_cfg.get("active", "playerok"),
                    "funpay": {
                        "auto_raise_lots": bool((mp_cfg.get("funpay") or {}).get("auto_raise_lots", False)),
                        "auto_deliver": bool((mp_cfg.get("funpay") or {}).get("auto_deliver", True)),
                    },
                    "ggsel": {
                        "auto_deliver": bool((mp_cfg.get("ggsel") or {}).get("auto_deliver", True)),
                    },
                },
                "extras": cfg.get("extras", {}),
                "ui": cfg.get("ui", {}),
            }
            payload = {
                "format": "wavedesk-backup-v1",
                "config_safe": safe_cfg,
                "messages": Settings.get("messages") or {},
                "custom_commands": Settings.get("custom_commands") or {},
                "auto_deliveries": Settings.get("auto_deliveries") or [],
                "auto_bump_items": Settings.get("auto_bump_items") or {"included": [], "excluded": []},
                "auto_restore_items": Settings.get("auto_restore_items") or {"included": [], "excluded": []},
                "auto_complete_deals": Settings.get("auto_complete_deals") or {"included": [], "excluded": []},
                "fast_replies": Settings.get("fast_replies") or [],
                "warehouse": Data.get("warehouse") or {},
            }
            return _strip_secret_keys(payload)

    def import_backup(self, payload: dict[str, Any]) -> dict:
        with self.lock:
            self._require_connected()
            if payload.get("format") not in ("wavedesk-backup-v1", "playerwave-desktop-backup-v1"):
                raise ValueError("Неподдерживаемый формат файла резервной копии")
            safe_cfg = payload.get("config_safe") or {}
            cfg = Settings.get("config")
            for k in ("watermark", "read_chat", "auto_restore_items", "auto_complete_deals"):
                if k in safe_cfg:
                    cfg["playerok"][k] = safe_cfg[k]
            if "auto_bump_items" in safe_cfg:
                cfg["playerok"]["auto_bump_items"].update(safe_cfg["auto_bump_items"])
            if "marketplaces" in safe_cfg and isinstance(safe_cfg["marketplaces"], dict):
                mp_in = safe_cfg["marketplaces"]
                mp_dst = cfg.setdefault("marketplaces", {})
                if mp_in.get("active") in PLATFORMS:
                    mp_dst["active"] = mp_in["active"]
                if isinstance(mp_in.get("funpay"), dict):
                    mp_dst.setdefault("funpay", {}).update({
                        k: v for k, v in mp_in["funpay"].items()
                        if k in ("auto_raise_lots", "auto_deliver")
                    })
                if isinstance(mp_in.get("ggsel"), dict):
                    mp_dst.setdefault("ggsel", {}).update({
                        k: v for k, v in mp_in["ggsel"].items()
                        if k in ("auto_deliver",)
                    })
            if "extras" in safe_cfg and isinstance(safe_cfg["extras"], dict):
                prev_tg_tok = str(((cfg.get("extras") or {}).get("telegram_notify") or {}).get("bot_token") or "")
                cfg["extras"] = safe_cfg["extras"]
                if prev_tg_tok:
                    cfg["extras"].setdefault("telegram_notify", {})["bot_token"] = prev_tg_tok
            if "ui" in safe_cfg:
                cfg["ui"].update(safe_cfg["ui"])
            Settings.set("config", cfg)

            for name in ("messages", "custom_commands", "auto_deliveries", "auto_bump_items", "auto_restore_items", "auto_complete_deals", "fast_replies"):
                if name in payload:
                    Settings.set(name, payload[name])
            if "warehouse" in payload and isinstance(payload["warehouse"], dict):
                Data.set("warehouse", payload["warehouse"])

            if self.engine is not None:
                self.engine.reload_configs()
            self.marketplaces.add_log("INFO", "💾 Настройки и склад восстановлены из резервной копии")
            return {"ok": True}

    def shutdown(self) -> None:
        self.shutdown_event.set()
        self._stop_lan_listener()
        with self.lock:
            self.marketplaces.disconnect_all()
            self._stop_engine()
        if self.on_shutdown:
            threading.Thread(target=self.on_shutdown, daemon=True).start()
