from __future__ import annotations

import asyncio
import base64
import csv
import io
import os
import shutil
import threading
import time
import uuid
from typing import Any

from __init__ import APP_NAME, VERSION
from engine.bot_engine import PlayerokBotEngine
from engine.config import BASE_DIR, Data, Settings, resolve_path
from engine.mock_account import MockAccount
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
    get_stats,
    is_cookies_valid,
    is_proxy_valid,
    is_proxy_working,
    is_user_agent_valid,
    mask_cookie,
    mask_proxy,
    normalize_cookie_input,
    normalize_proxy,
    save_profile_snapshot,
)
from playerokapi.account import Account
from playerokapi.enums import ItemDealStatuses, ItemStatuses


class AppController:
    """Thread-safe controller bridging the Desktop UI and PlayerokBotEngine."""

    def __init__(self, on_shutdown=None):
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

    def _account_summary(self) -> dict | None:
        if not self.engine:
            return None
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
            "balance": {
                "value": float(bal.value) if bal and bal.value is not None else 0.0,
                "available": float(bal.available) if bal and bal.available is not None else 0.0,
                "withdrawable": float(bal.withdrawable) if bal and bal.withdrawable is not None else 0.0,
                "pending": float(bal.pending_income) if bal and bal.pending_income is not None else 0.0,
                "frozen": float(bal.frozen) if bal and bal.frozen is not None else 0.0,
            },
        }

    def auth_status(self) -> dict:
        with self.lock:
            cfg = Settings.get("config")
            api_cfg = cfg["playerok"]["api"]
            saved_cookies = api_cfg.get("cookies", "")
            saved_proxy = api_cfg.get("proxy", "")
            profiles = Data.get("profiles") or []
            console_dir = os.path.join(os.path.dirname(BASE_DIR), "playerwave-console", "bot_settings")
            return {
                "app_name": APP_NAME,
                "version": VERSION,
                "authenticated": self.engine is not None,
                "account": self._account_summary(),
                "has_saved_cookie": is_cookies_valid(saved_cookies),
                "saved_cookie_mask": mask_cookie(saved_cookies) if saved_cookies else "",
                "saved_proxy_mask": mask_proxy(saved_proxy),
                "saved_user_agent": api_cfg.get("user_agent", ""),
                "can_import_console": os.path.exists(os.path.join(console_dir, "config.json")),
                "theme": self._theme_name(cfg),
                "onboarding": self._onboarding_state(cfg),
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

    VALID_THEMES = ("obsidian", "terminal", "light", "emerald")
    THEME_ALIASES = {
        "raycast": "obsidian",
        "binance": "terminal",
        "apple": "light",
        "supabase": "emerald",
    }

    @classmethod
    def _theme_name(cls, cfg: dict) -> str:
        raw = str((cfg.get("ui") or {}).get("theme") or "obsidian").strip().lower()
        t = cls.THEME_ALIASES.get(raw, raw)
        return t if t in cls.VALID_THEMES else "obsidian"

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
        return {"imported_files": imported, "auth": self.auth_status()}

    def login_demo(self) -> dict:
        with self.lock:
            self._ensure_modules()
            self._stop_engine()
            acc = MockAccount()
            eng = PlayerokBotEngine(account=acc, is_demo=True)
            eng.start()
            eng.add_log("INFO", "Демо-песочница готова: Умный склад, чаты, сделки и симулятор активны")
            self.engine = eng
            return {"ok": True, "account": self._account_summary()}

    def _connect_real(self, cookies: str, user_agent: str, proxy: str) -> dict:
        self._ensure_modules()
        if proxy and not is_proxy_working(proxy):
            raise RuntimeError(f"Прокси {mask_proxy(proxy)} не отвечает при проверке playerok.com")
        cfg = Settings.get("config")
        timeout = int(cfg["playerok"]["api"].get("requests_timeout", 30))
        Account.reset_instance()
        acc = Account(
            cookies=cookies,
            user_agent=user_agent,
            proxy=proxy or None,
            requests_timeout=timeout,
        ).get()
        if getattr(acc, "is_blocked", False):
            raise RuntimeError(f"Аккаунт @{acc.username} заблокирован: {acc.is_blocked_for or 'причина не указана'}")

        save_profile_snapshot(acc.username, cookies, user_agent, proxy)
        self._stop_engine()
        eng = PlayerokBotEngine(account=acc, is_demo=False)
        eng.start()
        self.engine = eng
        return {"ok": True, "account": self._account_summary()}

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
            cookies_str = normalize_cookie_input(raw_cookie)
            if not is_cookies_valid(cookies_str):
                raise ValueError("Cookie-строка невалидна: проверьте, что внутри есть JWT token=...")
            ua = user_agent.strip()
            if ua and not is_user_agent_valid(ua):
                raise ValueError("Некорректный формат User-Agent")
            prx = normalize_proxy(proxy)
            if prx and not is_proxy_valid(prx):
                raise ValueError("Некорректный формат прокси (ожидается ip:port или user:pass@ip:port)")
            return self._connect_real(cookies_str, ua, prx)

    def logout(self) -> dict:
        with self.lock:
            self._stop_engine()
            return {"ok": True}

    def _require_engine(self) -> PlayerokBotEngine:
        if not self.engine:
            raise RuntimeError("Вы не вошли в аккаунт")
        return self.engine

    def dashboard(self) -> dict:
        with self.lock:
            eng = self._require_engine()
            eng.reload_configs()
            cfg = eng.config["playerok"]
            wh = eng.warehouse.snapshot()
            stats = get_stats(eng.cached_orders)
            logs = [
                {"time": l.timestamp, "level": l.level, "message": l.message}
                for l in reversed(eng.get_recent_logs(limit=80))
            ]
            return {
                "account": self._account_summary(),
                "listener_error": eng.listener_error,
                "metrics": dict(eng.metrics),
                "stats": stats,
                "warehouse_summary": {
                    "total_stock": wh["total_stock"],
                    "total_issued": wh["total_issued"],
                    "low_alerts": wh["low_alerts"],
                },
                "ui": eng.config.get("ui", {}),
                "automation": {
                    "auto_deliveries_count": len(eng.auto_deliveries or []),
                    "auto_bump": cfg["auto_bump_items"]["enabled"],
                    "auto_restore_sold": cfg["auto_restore_items"]["sold"],
                    "auto_restore_expired": cfg["auto_restore_items"]["expired"],
                    "auto_complete": cfg["auto_complete_deals"]["enabled"],
                    "auto_withdrawal": cfg["auto_withdrawal"]["enabled"],
                    "watermark": cfg["watermark"]["enabled"],
                },
                "logs": logs,
            }

    def toggle_pause(self) -> dict:
        with self.lock:
            eng = self._require_engine()
            paused = eng.toggle_pause()
            return {"paused": paused}

    def simulate_demo_event(self, kind: str = "random") -> dict:
        with self.lock:
            eng = self._require_engine()
            if not eng.is_demo:
                raise RuntimeError("Симуляция доступна только в Демо-режиме")
            eng.account.simulate_incoming_event(kind)
            return {"ok": True}

    # --- Warehouse APIs ---
    def warehouse_snapshot(self, search: str = "") -> dict:
        with self.lock:
            eng = self._require_engine()
            return eng.warehouse.snapshot(search=search)

    def warehouse_ingest(self, raw_text: str, target_shelf_id: str = "AUTO") -> dict:
        with self.lock:
            eng = self._require_engine()
            res = eng.warehouse.ingest_bulk(raw_text, target_shelf_id=target_shelf_id)
            eng.add_log("INFO", f"🏭 Склад: загружено {res['added']} поз., пропущено дублей: {res['duplicates_skipped']}")
            return {**res, "warehouse": eng.warehouse.snapshot()}

    def warehouse_upsert_shelf(self, payload: dict[str, Any]) -> dict:
        with self.lock:
            eng = self._require_engine()
            phrases = payload.get("match_phrases")
            if isinstance(phrases, str):
                phrases = [p.strip() for p in phrases.split(",") if p.strip()]
            sh = eng.warehouse.upsert_shelf(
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
            return {"shelf": sh, "warehouse": eng.warehouse.snapshot()}

    def warehouse_delete_shelf(self, shelf_id: str) -> dict:
        with self.lock:
            eng = self._require_engine()
            eng.warehouse.delete_shelf(shelf_id)
            return {"warehouse": eng.warehouse.snapshot()}

    def warehouse_clear_shelf(self, shelf_id: str) -> dict:
        with self.lock:
            eng = self._require_engine()
            eng.warehouse.clear_shelf_items(shelf_id)
            return {"warehouse": eng.warehouse.snapshot()}

    def warehouse_remove_item(self, shelf_id: str, index: int) -> dict:
        with self.lock:
            eng = self._require_engine()
            eng.warehouse.remove_shelf_item(shelf_id, index)
            return {"warehouse": eng.warehouse.snapshot()}

    def warehouse_export_csv(self) -> str:
        with self.lock:
            eng = self._require_engine()
            return eng.warehouse.export_issued_csv()

    # --- Chats ---
    def list_chats(self) -> dict:
        with self.lock:
            eng = self._require_engine()
            res = eng.account.get_chats(count=20)
            out = []
            for ch in res.chats or []:
                peer = next((u.username for u in (ch.users or []) if u.id != eng.account.id), ch.id)
                last = getattr(ch, "last_message", None)
                out.append({
                    "id": ch.id,
                    "peer": peer,
                    "unread": getattr(ch, "unread_messages_counter", 0) or 0,
                    "last_text": (getattr(last, "text", None) or "").strip(),
                    "last_time": format_iso_msk(getattr(last, "created_at", None)),
                })
            return {"chats": out}

    def get_chat_messages(self, chat_id: str) -> dict:
        with self.lock:
            eng = self._require_engine()
            ch = eng.account.get_chat(chat_id)
            peer = next((u.username for u in (ch.users or []) if u.id != eng.account.id), ch.id)
            msgs = list(eng.account.get_chat_messages(chat_id, count=30).messages or [])
            if len(msgs) >= 2 and (msgs[0].created_at or "") > (msgs[-1].created_at or ""):
                msgs.reverse()
            return {
                "chat_id": chat_id,
                "peer": peer,
                "fast_replies": Settings.get("fast_replies") or [],
                "messages": [
                    {
                        "id": m.id,
                        "sender": m.user.username if getattr(m, "user", None) else "Система",
                        "is_me": bool(getattr(m, "user", None) and m.user.id == eng.account.id),
                        "text": m.text or "",
                        "images": [getattr(im, "url", "") for im in (getattr(m, "images", None) or [])],
                        "time": format_iso_msk(getattr(m, "created_at", None)),
                    }
                    for m in msgs
                ],
            }

    def send_chat_message(self, chat_id: str, text: str, image_base64: str = "", filename: str = "image.png") -> dict:
        with self.lock:
            eng = self._require_engine()
            clean_text = (text or "").strip()
            photo_paths: list[str] = []
            tmp_path: str | None = None
            try:
                if image_base64:
                    raw_b64 = image_base64.split(",", 1)[1] if "," in image_base64 else image_base64
                    img_bytes = base64.b64decode(raw_b64)
                    ext = os.path.splitext(filename or "img.png")[1] or ".png"
                    up_dir = resolve_path(os.path.join("runtime", "uploads"))
                    os.makedirs(up_dir, exist_ok=True)
                    tmp_path = os.path.join(up_dir, f"chat_{uuid.uuid4().hex[:8]}{ext}")
                    with open(tmp_path, "wb") as f:
                        f.write(img_bytes)
                    photo_paths.append(tmp_path)

                if not clean_text and not photo_paths:
                    raise ValueError("Сообщение и изображение не могут быть пустыми одновременно")

                sent = eng.send_message(
                    chat_id,
                    clean_text or None,
                    photo_file_paths=photo_paths,
                    exclude_watermark=True,
                )
                if not sent:
                    raise RuntimeError("Не удалось отправить сообщение")
                desc = clean_text[:60] if clean_text else f"[Изображение: {filename}]"
                eng.add_log("CHAT", f"Я → чат {chat_id}: {desc}")
                return {"ok": True}
            finally:
                if tmp_path and os.path.isfile(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass

    def mark_chat_read(self, chat_id: str) -> dict:
        with self.lock:
            eng = self._require_engine()
            eng.account.mark_chat_as_read(chat_id)
            return {"ok": True}

    # --- Deals ---
    def list_deals(self, status_name: str = "ALL") -> dict:
        with self.lock:
            eng = self._require_engine()
            statuses = None
            if status_name != "ALL" and status_name in ItemDealStatuses.__members__:
                statuses = [ItemDealStatuses.__members__[status_name]]
            res = eng.account.get_deals(statuses=statuses, count=24)
            return {
                "deals": [
                    {
                        "id": d.id,
                        "chat_id": d.chat.id if getattr(d, "chat", None) else "",
                        "status": d.status.name if d.status else "-",
                        "buyer": d.user.username if getattr(d, "user", None) else "-",
                        "item_name": d.item.name if getattr(d, "item", None) else "-",
                        "price": d.item.price if getattr(d, "item", None) else 0,
                        "created_at": format_iso_msk(getattr(d, "created_at", None)),
                        "has_problem": bool(getattr(d, "has_problem", False)),
                    }
                    for d in (res.deals or [])
                ]
            }

    def export_deals_csv(self) -> str:
        with self.lock:
            eng = self._require_engine()
            res = eng.account.get_deals(count=50)
            buf = io.StringIO()
            writer = csv.writer(buf, delimiter=";")
            writer.writerow(["ID", "Статус", "Покупатель", "Товар", "Цена", "Дата", "Проблема"])
            for d in (res.deals or []):
                writer.writerow([
                    d.id,
                    d.status.name if d.status else "-",
                    d.user.username if getattr(d, "user", None) else "-",
                    d.item.name if getattr(d, "item", None) else "-",
                    d.item.price if getattr(d, "item", None) else 0,
                    format_iso_msk(getattr(d, "created_at", None)),
                    "Да" if getattr(d, "has_problem", False) else "Нет",
                ])
            return "\ufeff" + buf.getvalue()

    def update_deal_status(self, deal_id: str, status_name: str) -> dict:
        with self.lock:
            eng = self._require_engine()
            st = ItemDealStatuses.__members__.get(status_name)
            if not st:
                raise ValueError(f"Неизвестный статус сделки: {status_name}")
            eng.account.update_deal(deal_id, st)
            eng.add_log("DEAL", f"Сделка {deal_id} переведена в статус {st.name}")
            return {"ok": True}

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

    def get_problem_templates(self) -> dict:
        with self.lock:
            eng = self._require_engine()
            try:
                templates = self._extract_message_templates(eng)
            except Exception:
                templates = []
            return {"templates": [{"id": t.id, "title": t.title, "text": t.text} for t in templates]}

    def report_deal_problem(self, deal_id: str, description: str, template_id: str | None = None) -> dict:
        with self.lock:
            eng = self._require_engine()
            if not description.strip():
                raise ValueError("Укажите описание проблемы")
            if not template_id:
                templates = self._extract_message_templates(eng)
                template_id = templates[0].id if templates else None
            eng.account.report_deal_problem(deal_id, description.strip(), template_id)
            eng.add_log("WARN", f"Отправлена жалоба по сделке {deal_id}")
            return {"ok": True}

    # --- Items ---
    def list_items(self, status_name: str = "APPROVED") -> dict:
        with self.lock:
            eng = self._require_engine()
            st = ItemStatuses.__members__.get(status_name, ItemStatuses.APPROVED)
            items = eng.get_my_items(statuses=[st], count=30)
            return {
                "items": [
                    {
                        "id": it.id,
                        "name": it.name,
                        "description": getattr(it, "description", "") or "",
                        "price": it.price,
                        "status": it.status.name if it.status else "-",
                        "priority": it.priority.name if getattr(it, "priority", None) else "DEFAULT",
                        "views": getattr(it, "views_counter", 0) or 0,
                    }
                    for it in items
                ]
            }

    def create_item(self, name: str, price: int, description: str = "") -> dict:
        with self.lock:
            eng = self._require_engine()
            if not name.strip() or int(price) <= 0:
                raise ValueError("Укажите название и цену > 0")
            if not eng.is_demo:
                raise RuntimeError("Для создания лота на реальном аккаунте используйте редактирование/восстановление существующего лота или сайт Playerok (требуются поля категории игры)")
            created = eng.account.create_item(name=name.strip(), price=int(price), description=description.strip())
            eng.add_log("INFO", f"🛍️ Создан лот «{created.name}» за {created.price}₽")
            return {"ok": True, "id": created.id}

    def update_item(self, item_id: str, name: str, price: int, description: str = "") -> dict:
        with self.lock:
            eng = self._require_engine()
            if not name.strip() or int(price) <= 0:
                raise ValueError("Укажите корректные название и цену")
            eng.account.update_item(id=item_id, name=name.strip(), price=int(price), description=description.strip())
            eng.add_log("INFO", f"✏️ Обновлён лот «{name.strip()[:40]}» ({price}₽)")
            return {"ok": True}

    def delete_item(self, item_id: str) -> dict:
        with self.lock:
            eng = self._require_engine()
            eng.account.remove_item(item_id)
            eng.add_log("WARN", f"🗑️ Удалён лот {item_id}")
            return {"ok": True}

    def bump_item(self, item_id: str) -> dict:
        with self.lock:
            eng = self._require_engine()
            item = eng.account.get_item(item_id)
            ok = eng.bump_item(item, force=True)
            if not ok:
                raise RuntimeError("Не удалось поднять товар (см. логи)")
            return {"ok": True}

    def restore_item(self, item_id: str) -> dict:
        with self.lock:
            eng = self._require_engine()
            item = eng.account.get_item(item_id)
            ok = eng.restore_item(item, force=True)
            if not ok:
                raise RuntimeError("Не удалось восстановить товар (см. логи)")
            return {"ok": True}

    def bump_all(self) -> dict:
        with self.lock:
            eng = self._require_engine()
            ok, total, cnt, err = eng.bump_items(force=True)
            if not ok:
                raise RuntimeError(err or "Ошибка поднятия")
            return {"total": total, "bumped": cnt}

    def restore_all(self) -> dict:
        with self.lock:
            eng = self._require_engine()
            cnt = eng.restore_expired_items(force=True)
            return {"restored": cnt}

    def market_check(self, item_id: str) -> dict:
        with self.lock:
            eng = self._require_engine()
            my_item = eng.account.get_item(item_id)
            game_id = my_item.game.id if getattr(my_item, "game", None) else None
            cat_id = my_item.category.id if getattr(my_item, "category", None) else None
            res = eng.account.get_items(game_id=game_id, category_id=cat_id, statuses=[ItemStatuses.APPROVED], count=16)
            competitors = [it for it in (getattr(res, "items", None) or []) if it.id != my_item.id and (it.price or 0) > 0]
            prices = sorted(float(c.price) for c in competitors)
            my_price = float(my_item.price or 0)
            if prices:
                min_p = prices[0]
                avg_p = round(sum(prices) / len(prices), 2)
                mid = len(prices) // 2
                med_p = prices[mid] if len(prices) % 2 == 1 else round((prices[mid - 1] + prices[mid]) / 2, 2)
                rec_p = max(1, int(min_p - 1)) if my_price >= min_p else int(my_price)
                cheaper_count = sum(1 for p in prices if p < my_price)
            else:
                min_p = avg_p = med_p = my_price
                rec_p = int(my_price)
                cheaper_count = 0

            return {
                "item": {"id": my_item.id, "name": my_item.name, "price": my_price},
                "min_price": min_p,
                "avg_price": avg_p,
                "median_price": med_p,
                "recommended_price": rec_p,
                "position_estimate": cheaper_count + 1,
                "total_checked": len(competitors),
                "competitors": [
                    {
                        "name": c.name,
                        "price": c.price,
                        "seller": c.user.username if getattr(c, "user", None) else "-",
                        "priority": c.priority.name if getattr(c, "priority", None) else "DEFAULT",
                        "views": getattr(c, "views_counter", 0) or 0,
                    }
                    for c in sorted(competitors, key=lambda x: float(x.price or 0))[:8]
                ],
            }

    # --- Reviews, Profile, Automation ---
    def list_reviews_and_stats(self, rating: int | None = None) -> dict:
        with self.lock:
            eng = self._require_engine()
            res = eng.account.get_my_reviews(rating=rating, count=25)
            revs = []
            for r in res.reviews or []:
                revs.append({
                    "id": r.id,
                    "rating": int(r.rating or 5),
                    "author": r.creator.username if getattr(r, "creator", None) else "-",
                    "item": r.deal.item.name if getattr(r, "deal", None) and getattr(r.deal, "item", None) else "-",
                    "text": r.text or "-",
                    "date": format_iso_msk(getattr(r, "created_at", None)),
                })
            return {"reviews": revs, "stats": get_stats(eng.cached_orders)}

    def get_profile_and_transactions(self) -> dict:
        with self.lock:
            eng = self._require_engine()
            res = eng.account.get_transactions(count=20)
            txs = [
                {
                    "id": str(tx.id),
                    "operation": tx.operation.name if getattr(tx, "operation", None) else "-",
                    "value": float(tx.value or 0),
                    "status": tx.status.name if getattr(tx, "status", None) else "-",
                    "date": format_iso_msk(getattr(tx, "created_at", None)),
                }
                for tx in (res.transactions or [])
            ]
            cards = []
            banks = []
            try:
                cards = self._extract_verified_cards(eng)
            except Exception:
                pass
            try:
                banks = [{"id": b.id, "name": b.name} for b in (eng.account.get_sbp_bank_members() or [])]
            except Exception:
                pass
            cfg = Settings.get("config")["playerok"]["api"]
            return {
                "account": self._account_summary(),
                "proxy_mask": mask_proxy(cfg.get("proxy", "")),
                "cookie_mask": mask_cookie(cfg.get("cookies", "")) if not eng.is_demo else "Демо-режим",
                "transactions": txs,
                "cards": cards,
                "sbp_banks": banks,
            }

    def request_withdrawal_now(self) -> dict:
        with self.lock:
            eng = self._require_engine()
            ok, amount, err = eng.request_withdrawal()
            if not ok:
                raise RuntimeError(err or "Ошибка создания заявки на вывод")
            return {"ok": True, "amount": amount}

    def get_automation_settings(self) -> dict:
        with self.lock:
            eng = self._require_engine()
            eng.reload_configs()
            cards = []
            banks = []
            try:
                cards = self._extract_verified_cards(eng)
            except Exception:
                pass
            try:
                banks = [{"id": b.id, "name": b.name} for b in (eng.account.get_sbp_bank_members() or [])]
            except Exception:
                pass
            return {
                "config": eng.config["playerok"],
                "extras": eng.config.get("extras", {}),
                "ui": eng.config.get("ui", {}),
                "messages": Settings.get("messages") or {},
                "auto_deliveries": eng.auto_deliveries,
                "custom_commands": eng.custom_commands,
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
            eng = self._require_engine()
            cfg = Settings.get("config")
            pl = cfg["playerok"]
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

            Settings.set("config", cfg)
            eng.reload_configs()
            eng.add_log("INFO", "Обновлены настройки автоматизации")
            return {"ok": True, "config": cfg["playerok"]}

    def update_filter_lists(self, target: str, included_lines: str, excluded_lines: str) -> dict:
        with self.lock:
            if target not in ("auto_bump_items", "auto_restore_items", "auto_complete_deals"):
                raise ValueError("Неизвестный список фильтров")
            eng = self._require_engine()

            def _parse(txt: str) -> list[list[str]]:
                out = []
                for line in (txt or "").splitlines():
                    parts = [p.strip() for p in line.split(",") if p.strip()]
                    if parts:
                        out.append(parts)
                return out

            data = {"included": _parse(included_lines), "excluded": _parse(excluded_lines)}
            Settings.set(target, data)
            eng.reload_configs()
            eng.add_log("INFO", f"Обновлены фильтры ({target})")
            return {"ok": True, "data": data}

    def update_extras(self, payload: dict[str, Any]) -> dict:
        with self.lock:
            eng = self._require_engine()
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
            eng.reload_configs()
            eng.add_log("INFO", "Обновлены чёрный список и график работы")
            return {"ok": True, "extras": extras, "ui": cfg.get("ui", {})}

    def add_auto_delivery(self, keyphrases: list[str], piece: bool, goods: list[str], message: list[str]) -> dict:
        with self.lock:
            eng = self._require_engine()
            kws = [k.strip() for k in keyphrases if k.strip()]
            if not kws:
                raise ValueError("Укажите хотя бы одну ключевую фразу")
            ads = Settings.get("auto_deliveries") or []
            if piece:
                ads.append({"keyphrases": kws, "piece": True, "goods": [g.strip() for g in goods if g.strip()]})
            else:
                ads.append({"keyphrases": kws, "piece": False, "message": [m for m in message if m.strip()]})
            Settings.set("auto_deliveries", ads)
            eng.reload_configs()
            return {"ok": True, "auto_deliveries": ads}

    def delete_auto_delivery(self, index: int) -> dict:
        with self.lock:
            eng = self._require_engine()
            ads = Settings.get("auto_deliveries") or []
            if 0 <= index < len(ads):
                ads.pop(index)
                Settings.set("auto_deliveries", ads)
                eng.reload_configs()
            return {"ok": True, "auto_deliveries": ads}

    def save_custom_command(self, name: str, text: str) -> dict:
        with self.lock:
            eng = self._require_engine()
            cmd = name.strip()
            if not cmd or not text.strip():
                raise ValueError("Укажите команду и текст ответа")
            cmds = Settings.get("custom_commands") or {}
            cmds[cmd] = text.splitlines()
            Settings.set("custom_commands", cmds)
            eng.reload_configs()
            return {"ok": True, "custom_commands": cmds}

    def delete_custom_command(self, name: str) -> dict:
        with self.lock:
            eng = self._require_engine()
            cmds = Settings.get("custom_commands") or {}
            if name in cmds:
                del cmds[name]
                Settings.set("custom_commands", cmds)
                eng.reload_configs()
            return {"ok": True, "custom_commands": cmds}

    def add_fast_reply(self, text: str) -> dict:
        with self.lock:
            self._require_engine()
            if not text.strip():
                raise ValueError("Введите текст шаблона")
            replies = Settings.get("fast_replies") or []
            replies.append(text.strip())
            Settings.set("fast_replies", replies)
            return {"ok": True, "fast_replies": replies}

    def delete_fast_reply(self, index: int) -> dict:
        with self.lock:
            self._require_engine()
            replies = Settings.get("fast_replies") or []
            if 0 <= index < len(replies):
                replies.pop(index)
                Settings.set("fast_replies", replies)
            return {"ok": True, "fast_replies": replies}

    def update_event_message(self, key: str, enabled: bool, text: str) -> dict:
        with self.lock:
            eng = self._require_engine()
            msgs = Settings.get("messages") or {}
            if key not in msgs:
                raise ValueError(f"Неизвестный шаблон {key}")
            msgs[key]["enabled"] = bool(enabled)
            msgs[key]["text"] = text.splitlines()
            Settings.set("messages", msgs)
            eng.reload_configs()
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
            eng = self._require_engine()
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
            cfg = Settings.get("config")
            wh = eng.warehouse.snapshot()
            checks.append({
                "name": "Целостность конфигов и склада",
                "ok": isinstance(cfg, dict) and "playerok" in cfg and isinstance(wh.get("shelves"), list),
                "detail": f"Полок склада: {len(wh.get('shelves') or [])}, остаток: {wh.get('total_stock', 0)} шт.",
            })

            # 3. Account & Listener state
            if eng.is_demo:
                checks.append({"name": "Режим аккаунта", "ok": True, "detail": "Демо-песочница активна (сеть Playerok не требуется)"})
            else:
                proxy = cfg["playerok"]["api"].get("proxy", "")
                proxy_ok = is_proxy_working(proxy) if proxy else True
                checks.append({
                    "name": "Прокси / Подключение к playerok.com",
                    "ok": proxy_ok and not eng.listener_error,
                    "detail": eng.listener_error or (f"Прокси {mask_proxy(proxy)} работает" if proxy else "Прямое подключение активно"),
                })

            all_ok = all(c["ok"] for c in checks)
            return {"ok": all_ok, "checks": checks}

    def export_backup(self) -> dict:
        """Exports portable settings & warehouse WITHOUT account cookies/tokens."""
        with self.lock:
            self._require_engine()
            cfg = Settings.get("config")
            safe_cfg = {
                "watermark": cfg["playerok"]["watermark"],
                "read_chat": cfg["playerok"]["read_chat"],
                "auto_restore_items": cfg["playerok"]["auto_restore_items"],
                "auto_complete_deals": cfg["playerok"]["auto_complete_deals"],
                "auto_bump_items": {k: v for k, v in cfg["playerok"]["auto_bump_items"].items() if k != "last_time"},
                "extras": cfg.get("extras", {}),
                "ui": cfg.get("ui", {}),
            }
            return {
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

    def import_backup(self, payload: dict[str, Any]) -> dict:
        with self.lock:
            eng = self._require_engine()
            if payload.get("format") not in ("wavedesk-backup-v1", "playerwave-desktop-backup-v1"):
                raise ValueError("Неподдерживаемый формат файла резервной копии")
            safe_cfg = payload.get("config_safe") or {}
            cfg = Settings.get("config")
            for k in ("watermark", "read_chat", "auto_restore_items", "auto_complete_deals"):
                if k in safe_cfg:
                    cfg["playerok"][k] = safe_cfg[k]
            if "auto_bump_items" in safe_cfg:
                cfg["playerok"]["auto_bump_items"].update(safe_cfg["auto_bump_items"])
            if "extras" in safe_cfg:
                cfg["extras"] = safe_cfg["extras"]
            if "ui" in safe_cfg:
                cfg["ui"].update(safe_cfg["ui"])
            Settings.set("config", cfg)

            for name in ("messages", "custom_commands", "auto_deliveries", "auto_bump_items", "auto_restore_items", "auto_complete_deals", "fast_replies"):
                if name in payload:
                    Settings.set(name, payload[name])
            if "warehouse" in payload and isinstance(payload["warehouse"], dict):
                Data.set("warehouse", payload["warehouse"])

            eng.reload_configs()
            eng.add_log("INFO", "💾 Настройки и склад восстановлены из резервной копии")
            return {"ok": True}

    def shutdown(self) -> None:
        self.shutdown_event.set()
        with self.lock:
            self._stop_engine()
        if self.on_shutdown:
            threading.Thread(target=self.on_shutdown, daemon=True).start()
