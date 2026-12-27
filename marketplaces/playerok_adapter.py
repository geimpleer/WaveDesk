from __future__ import annotations

import base64
import os
import threading
import uuid
from typing import Any, Callable

from engine.bot_engine import PlayerokBotEngine
from engine.config import Settings, resolve_path
from engine.mock_account import MockAccount
from engine.utils import (
    format_iso_msk,
    is_cookies_valid,
    is_proxy_valid,
    is_proxy_working,
    is_user_agent_valid,
    mask_proxy,
    normalize_cookie_input,
    normalize_proxy,
    save_profile_snapshot,
)
from engine.warehouse import WarehouseManager
from marketplaces.base import BaseMarketplaceAdapter, compute_market_check
from playerokapi.account import Account
from playerokapi.enums import ItemDealStatuses, ItemStatuses


class PlayerokAdapter(BaseMarketplaceAdapter):
    """Adapter wrapping PlayerokBotEngine + MockAccount / real Playerok Account."""

    platform = "playerok"

    def __init__(
        self,
        warehouse: WarehouseManager | None = None,
        add_log_fn: Callable[[str, str], None] | None = None,
    ):
        super().__init__(warehouse=warehouse, add_log_fn=add_log_fn)
        self._engine: PlayerokBotEngine | None = None
        self._lock = threading.RLock()

    @property
    def engine(self) -> PlayerokBotEngine | None:
        return self._engine

    def attach_engine(self, eng: PlayerokBotEngine) -> None:
        with self._lock:
            self._engine = eng
            self.connected = eng is not None
            self.mode = ("demo" if eng.is_demo else "live") if eng else "off"
            self.paused = bool(eng.paused) if eng else False
            self.last_error = eng.listener_error if eng else ""

    def _require_engine(self) -> PlayerokBotEngine:
        if not self._engine:
            raise RuntimeError("Площадка Playerok не подключена")
        return self._engine

    def toggle_pause(self) -> bool:
        eng = self._require_engine()
        self.paused = eng.toggle_pause()
        return self.paused

    def connect_demo(self) -> dict[str, Any]:
        with self._lock:
            self.disconnect()
            acc = MockAccount()
            eng = PlayerokBotEngine(account=acc, is_demo=True, warehouse=self.warehouse)
            eng.start()
            eng.add_log("INFO", "Демо-песочница Playerok готова: Умный склад, чаты, сделки и симулятор активны")
            self._engine = eng
            self.connected = True
            self.mode = "demo"
            self.paused = False
            self.last_error = ""
            return {"ok": True, "account": self.account_summary()}

    def connect_live(self, creds: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            raw_cookie = str(creds.get("cookies") or "")
            user_agent = str(creds.get("user_agent") or "").strip()
            proxy = str(creds.get("proxy") or "").strip()

            cookies_str = normalize_cookie_input(raw_cookie)
            if not is_cookies_valid(cookies_str):
                raise ValueError("Cookie-строка невалидна: проверьте, что внутри есть JWT token=...")
            if user_agent and not is_user_agent_valid(user_agent):
                raise ValueError("Некорректный формат User-Agent")
            prx = normalize_proxy(proxy)
            if prx and not is_proxy_valid(prx):
                raise ValueError("Некорректный формат прокси (ожидается ip:port или user:pass@ip:port)")
            if prx and not is_proxy_working(prx):
                raise RuntimeError(f"Прокси {mask_proxy(prx)} не отвечает при проверке playerok.com")

            cfg = Settings.get("config")
            timeout = int(cfg["playerok"]["api"].get("requests_timeout", 30))
            Account.reset_instance()
            acc = Account(
                cookies=cookies_str,
                user_agent=user_agent,
                proxy=prx or None,
                requests_timeout=timeout,
            ).get()
            if getattr(acc, "is_blocked", False):
                raise RuntimeError(
                    f"Аккаунт @{acc.username} заблокирован: {acc.is_blocked_for or 'причина не указана'}"
                )

            save_profile_snapshot(acc.username, cookies_str, user_agent, prx)
            self.disconnect()
            eng = PlayerokBotEngine(account=acc, is_demo=False, warehouse=self.warehouse)
            eng.start()
            self._engine = eng
            self.connected = True
            self.mode = "live"
            self.paused = False
            self.last_error = ""
            return {"ok": True, "account": self.account_summary()}

    def disconnect(self) -> None:
        with self._lock:
            if self._engine is not None:
                try:
                    self._engine.stop()
                finally:
                    self._engine = None
            self.connected = False
            self.mode = "off"
            self.paused = False
            self.last_error = ""

    def account_summary(self) -> dict[str, Any] | None:
        eng = self._engine
        if not eng:
            return None
        acc = eng.account
        prof = acc.profile
        bal = getattr(prof, "balance", None)
        return {
            "id": acc.id,
            "username": acc.username,
            "email": getattr(prof, "email", "-") or "-",
            "rating": getattr(prof, "rating", 0) or 0,
            "reviews_count": getattr(prof, "reviews_count", 0) or 0,
            "is_demo": eng.is_demo,
            "paused": eng.paused,
            "platform": self.platform,
            "mode": "demo" if eng.is_demo else "live",
            "balance": {
                "value": float(bal.value) if bal and bal.value is not None else 0.0,
                "available": float(bal.available) if bal and bal.available is not None else 0.0,
                "withdrawable": float(bal.withdrawable) if bal and bal.withdrawable is not None else 0.0,
                "pending": float(bal.pending_income) if bal and bal.pending_income is not None else 0.0,
                "frozen": float(bal.frozen) if bal and bal.frozen is not None else 0.0,
            },
        }

    def list_items(self, status: str = "APPROVED") -> list[dict[str, Any]]:
        eng = self._require_engine()
        if status == "ALL":
            statuses = [ItemStatuses.APPROVED, ItemStatuses.EXPIRED, ItemStatuses.SOLD, ItemStatuses.PENDING_APPROVAL]
        else:
            st = ItemStatuses.__members__.get(status, ItemStatuses.APPROVED)
            statuses = [st]
        items = eng.get_my_items(statuses=statuses, count=30)
        return [
            {
                "id": it.id,
                "name": it.name,
                "description": getattr(it, "description", "") or "",
                "price": it.price,
                "status": it.status.name if it.status else "-",
                "priority": it.priority.name if getattr(it, "priority", None) else "DEFAULT",
                "views": getattr(it, "views_counter", 0) or 0,
                "platform": self.platform,
                "category": getattr(getattr(it, "category", None), "name", "") or "",
            }
            for it in items
        ]

    def create_item(
        self,
        name: str,
        price: int | float,
        description: str = "",
        category: str = "",
    ) -> dict[str, Any]:
        eng = self._require_engine()
        if not name.strip() or float(price) <= 0:
            raise ValueError("Укажите название и цену > 0")
        if not eng.is_demo:
            raise RuntimeError(
                "Для создания лота на реальном аккаунте используйте редактирование/восстановление существующего лота или сайт Playerok (требуются поля категории игры)"
            )
        created = eng.account.create_item(name=name.strip(), price=int(price), description=description.strip())
        eng.add_log("INFO", f"🛍️ Создан лот «{created.name}» за {created.price}₽")
        return {"ok": True, "id": created.id, "platform": self.platform}

    def update_item(
        self,
        item_id: str,
        name: str | None = None,
        price: int | float | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        eng = self._require_engine()
        clean_name = (name or "").strip()
        if not clean_name or price is None or float(price) <= 0:
            raise ValueError("Укажите корректные название и цену")
        eng.account.update_item(
            id=item_id,
            name=clean_name,
            price=int(price),
            description=(description or "").strip(),
        )
        eng.add_log("INFO", f"✏️ Обновлён лот «{clean_name[:40]}» ({int(price)}₽)")
        return {"ok": True, "platform": self.platform}

    def delete_item(self, item_id: str) -> dict[str, Any]:
        eng = self._require_engine()
        eng.account.remove_item(item_id)
        eng.add_log("WARN", f"🗑️ Удалён лот {item_id}")
        return {"ok": True, "platform": self.platform}

    def bump_item(self, item_id: str) -> dict[str, Any]:
        eng = self._require_engine()
        item = eng.account.get_item(item_id)
        ok = eng.bump_item(item, force=True)
        if not ok:
            raise RuntimeError("Не удалось поднять товар (см. логи)")
        return {"ok": True, "platform": self.platform}

    def bump_all(self) -> dict[str, Any]:
        eng = self._require_engine()
        ok, total, cnt, err = eng.bump_items(force=True)
        if not ok:
            raise RuntimeError(err or "Ошибка поднятия")
        return {"ok": True, "total": total, "bumped": cnt, "platform": self.platform}

    def restore_item(self, item_id: str) -> dict[str, Any]:
        eng = self._require_engine()
        item = eng.account.get_item(item_id)
        ok = eng.restore_item(item, force=True)
        if not ok:
            raise RuntimeError("Не удалось восстановить товар (см. логи)")
        return {"ok": True, "platform": self.platform}

    def restore_all(self) -> dict[str, Any]:
        eng = self._require_engine()
        cnt = eng.restore_expired_items(force=True)
        return {"ok": True, "restored": cnt, "platform": self.platform}

    def market_check(self, item_id: str) -> dict[str, Any]:
        eng = self._require_engine()
        my_item = eng.account.get_item(item_id)
        game_id = my_item.game.id if getattr(my_item, "game", None) else None
        cat_id = my_item.category.id if getattr(my_item, "category", None) else None
        res = eng.account.get_items(game_id=game_id, category_id=cat_id, statuses=[ItemStatuses.APPROVED], count=16)
        competitors = [
            {
                "name": c.name,
                "price": c.price,
                "seller": c.user.username if getattr(c, "user", None) else "-",
                "priority": c.priority.name if getattr(c, "priority", None) else "DEFAULT",
                "views": getattr(c, "views_counter", 0) or 0,
            }
            for c in (getattr(res, "items", None) or [])
            if c.id != my_item.id and (c.price or 0) > 0
        ]
        return compute_market_check(
            {"id": my_item.id, "name": my_item.name, "price": float(my_item.price or 0)},
            competitors,
            self.platform,
        )

    def list_deals(self, status: str = "ALL") -> list[dict[str, Any]]:
        eng = self._require_engine()
        statuses = None
        if status != "ALL" and status in ItemDealStatuses.__members__:
            statuses = [ItemDealStatuses.__members__[status]]
        res = eng.account.get_deals(statuses=statuses, count=24)
        return [
            {
                "id": d.id,
                "chat_id": d.chat.id if getattr(d, "chat", None) else "",
                "status": d.status.name if d.status else "-",
                "buyer": d.user.username if getattr(d, "user", None) else "-",
                "item_name": d.item.name if getattr(d, "item", None) else "-",
                "price": d.item.price if getattr(d, "item", None) else 0,
                "created_at": format_iso_msk(getattr(d, "created_at", None)),
                "has_problem": bool(getattr(d, "has_problem", False)),
                "platform": self.platform,
            }
            for d in (res.deals or [])
        ]

    def update_deal(self, deal_id: str, status: str) -> dict[str, Any]:
        eng = self._require_engine()
        st = ItemDealStatuses.__members__.get(status)
        if not st:
            raise ValueError(f"Неизвестный статус сделки: {status}")
        eng.account.update_deal(deal_id, st)
        eng.add_log("DEAL", f"Сделка {deal_id} переведена в статус {st.name}")
        return {"ok": True, "platform": self.platform}

    def get_problem_templates(self) -> list[dict[str, Any]]:
        eng = self._require_engine()
        try:
            res = eng.account.get_message_templates()
            templates = list(res.message_templates or []) if hasattr(res, "message_templates") else list(res or [])
            return [{"id": t.id, "title": t.title, "text": t.text} for t in templates]
        except Exception:
            return []

    def report_deal_problem(
        self,
        deal_id: str,
        description: str,
        template_id: str | None = None,
    ) -> dict[str, Any]:
        eng = self._require_engine()
        if not description.strip():
            raise ValueError("Укажите описание проблемы")
        if not template_id:
            tpls = self.get_problem_templates()
            template_id = tpls[0]["id"] if tpls else None
        eng.account.report_deal_problem(deal_id, description.strip(), template_id)
        eng.add_log("WARN", f"Отправлена жалоба по сделке {deal_id}")
        return {"ok": True, "platform": self.platform}

    def list_chats(self) -> list[dict[str, Any]]:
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
                "platform": self.platform,
            })
        return out

    def get_chat_messages(self, chat_id: str) -> dict[str, Any]:
        eng = self._require_engine()
        ch = eng.account.get_chat(chat_id)
        peer = next((u.username for u in (ch.users or []) if u.id != eng.account.id), ch.id)
        msgs = list(eng.account.get_chat_messages(chat_id, count=30).messages or [])
        if len(msgs) >= 2 and (msgs[0].created_at or "") > (msgs[-1].created_at or ""):
            msgs.reverse()
        return {
            "chat_id": chat_id,
            "peer": peer,
            "platform": self.platform,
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

    def send_chat_message(
        self,
        chat_id: str,
        text: str,
        image_base64: str = "",
        filename: str = "image.png",
    ) -> dict[str, Any]:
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
            return {"ok": True, "platform": self.platform}
        finally:
            if tmp_path and os.path.isfile(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def mark_chat_read(self, chat_id: str) -> dict[str, Any]:
        eng = self._require_engine()
        eng.account.mark_chat_as_read(chat_id)
        return {"ok": True, "platform": self.platform}

    def list_reviews(self, rating: int | None = None) -> list[dict[str, Any]]:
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
                "platform": self.platform,
            })
        return revs

    def get_transactions(self) -> list[dict[str, Any]]:
        eng = self._require_engine()
        res = eng.account.get_transactions(count=20)
        return [
            {
                "id": str(tx.id),
                "operation": tx.operation.name if getattr(tx, "operation", None) else "-",
                "value": float(tx.value or 0),
                "status": tx.status.name if getattr(tx, "status", None) else "-",
                "date": format_iso_msk(getattr(tx, "created_at", None)),
                "platform": self.platform,
            }
            for tx in (res.transactions or [])
        ]

    def simulate_event(self, kind: str = "random") -> dict[str, Any]:
        eng = self._require_engine()
        if not eng.is_demo:
            raise RuntimeError("Симуляция доступна только в Демо-режиме")
        eng.account.simulate_incoming_event(kind)
        return {"ok": True, "platform": self.platform}
