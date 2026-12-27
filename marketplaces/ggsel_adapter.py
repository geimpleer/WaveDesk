from __future__ import annotations

import hashlib
import random
import threading
import time
import uuid
from typing import Any, Callable

import requests

from engine.config import Settings
from engine.utils import (
    format_iso_msk,
    is_proxy_valid,
    normalize_proxy,
    read_cached_orders,
    update_cached_order_fields,
    upsert_cached_order,
)
from engine.warehouse import WarehouseManager
from marketplaces.base import (
    BaseMarketplaceAdapter,
    compute_market_check,
    is_blacklisted_user,
    iso_ago_utc,
    now_msk_iso,
)

UNSUPPORTED_BUMP_MSG = "GGSEL не использует ручное поднятие лотов — используйте цену и автовыдачу"


def _clean_deal_id(deal_id: str) -> str:
    return str(deal_id or "").strip().lstrip("#")


class GgselSandboxClient:
    """In-memory deterministic GGSEL / Digiseller marketplace simulator for Demo Mode & tests."""

    def __init__(self, on_event: Callable[[str, dict[str, Any]], None] | None = None):
        self._on_event = on_event
        self._lock = threading.RLock()
        self.id = "gg-demo-001"
        self.username = "WaveGG_Demo"
        self.email = "ggsel-demo@wavedesk.local"
        self.rating = 4.89
        self.reviews_count = 64
        self.balance = {
            "value": 11250.0,
            "available": 9400.0,
            "withdrawable": 9400.0,
            "pending": 1850.0,
            "frozen": 0.0,
        }

        self._items: list[dict[str, Any]] = [
            {
                "id": "GG-301",
                "name": "Steam Key Random • Моментально",
                "description": "Мгновенная выдача уникального ключа Steam после оплаты.",
                "price": 179,
                "status": "APPROVED",
                "priority": "DEFAULT",
                "views": 312,
                "category": "Игры / Ключи",
                "platform": "ggsel",
            },
            {
                "id": "GG-302",
                "name": "Xbox Game Pass Ultimate 1 мес",
                "description": "Код активации подписки на 30 дней, гарантия.",
                "price": 590,
                "status": "APPROVED",
                "priority": "DEFAULT",
                "views": 189,
                "category": "Подписки",
                "platform": "ggsel",
            },
            {
                "id": "GG-303",
                "name": "Spotify Premium 3 мес • Аккаунт",
                "description": "Готовый аккаунт с активной подпиской.",
                "price": 490,
                "status": "EXPIRED",
                "priority": "DEFAULT",
                "views": 74,
                "category": "Аккаунты",
                "platform": "ggsel",
            },
            {
                "id": "GG-304",
                "name": "Roblox 1000 Robux • Код",
                "description": "Официальный цифровой код пополнения баланса Roblox.",
                "price": 1090,
                "status": "SOLD",
                "priority": "DEFAULT",
                "views": 405,
                "category": "Валюта",
                "platform": "ggsel",
            },
        ]

        self._messages: dict[str, list[dict[str, Any]]] = {
            "gg-chat-1": [
                {
                    "id": "ggm-1",
                    "sender": "artem_gg",
                    "is_me": False,
                    "text": "Заказ #GG-55101 оплачен, жду товар в диалоге.",
                    "images": [],
                    "time": format_iso_msk(iso_ago_utc(10)),
                }
            ],
            "gg-chat-2": [
                {
                    "id": "ggm-2",
                    "sender": "nika_play",
                    "is_me": False,
                    "text": "Подскажите, код подойдёт для нового аккаунта?",
                    "images": [],
                    "time": format_iso_msk(iso_ago_utc(50)),
                },
                {
                    "id": "ggm-3",
                    "sender": self.username,
                    "is_me": True,
                    "text": "Да, подходит для любого нового или продлеваемого аккаунта.",
                    "images": [],
                    "time": format_iso_msk(iso_ago_utc(45)),
                },
            ],
            "gg-chat-3": [
                {
                    "id": "ggm-4",
                    "sender": "vanya_pro",
                    "is_me": False,
                    "text": "Код активировался сразу, рекомендую продавца!",
                    "images": [],
                    "time": format_iso_msk(iso_ago_utc(200)),
                }
            ],
        }

        self._chats: list[dict[str, Any]] = [
            {
                "id": "gg-chat-1",
                "peer": "artem_gg",
                "unread": 1,
                "last_text": "Заказ #GG-55101 оплачен, жду товар в диалоге.",
                "last_time": format_iso_msk(iso_ago_utc(10)),
                "platform": "ggsel",
            },
            {
                "id": "gg-chat-2",
                "peer": "nika_play",
                "unread": 0,
                "last_text": "Да, подходит для любого нового или продлеваемого аккаунта.",
                "last_time": format_iso_msk(iso_ago_utc(45)),
                "platform": "ggsel",
            },
            {
                "id": "gg-chat-3",
                "peer": "vanya_pro",
                "unread": 0,
                "last_text": "Код активировался сразу, рекомендую продавца!",
                "last_time": format_iso_msk(iso_ago_utc(200)),
                "platform": "ggsel",
            },
        ]

        self._deals: list[dict[str, Any]] = [
            {
                "id": "#GG-55101",
                "chat_id": "gg-chat-1",
                "status": "PAID",
                "buyer": "artem_gg",
                "item_name": "Steam Key Random • Моментально",
                "price": 179,
                "created_at": format_iso_msk(iso_ago_utc(10)),
                "created_at_iso": iso_ago_utc(10),
                "has_problem": False,
                "platform": "ggsel",
            },
            {
                "id": "#GG-55088",
                "chat_id": "gg-chat-2",
                "status": "SENT",
                "buyer": "nika_play",
                "item_name": "Xbox Game Pass Ultimate 1 мес",
                "price": 590,
                "created_at": format_iso_msk(iso_ago_utc(52)),
                "created_at_iso": iso_ago_utc(52),
                "has_problem": False,
                "platform": "ggsel",
            },
            {
                "id": "#GG-55040",
                "chat_id": "gg-chat-3",
                "status": "CONFIRMED",
                "buyer": "vanya_pro",
                "item_name": "Roblox 1000 Robux • Код",
                "price": 1090,
                "created_at": format_iso_msk(iso_ago_utc(210)),
                "created_at_iso": iso_ago_utc(210),
                "has_problem": False,
                "platform": "ggsel",
            },
        ]

        self._reviews: list[dict[str, Any]] = [
            {
                "id": "gg-rev-1",
                "rating": 5,
                "author": "vanya_pro",
                "item": "Roblox 1000 Robux • Код",
                "text": "Супер, моментально пришёл рабочий код!",
                "date": format_iso_msk(iso_ago_utc(195)),
                "platform": "ggsel",
            }
        ]

        self._transactions: list[dict[str, Any]] = [
            {
                "id": "gg-tx-1",
                "operation": "SELL",
                "value": 1035.5,
                "status": "CONFIRMED",
                "date": format_iso_msk(iso_ago_utc(195)),
                "platform": "ggsel",
            },
            {
                "id": "gg-tx-2",
                "operation": "WITHDRAW",
                "value": 5000.0,
                "status": "CONFIRMED",
                "date": format_iso_msk(iso_ago_utc(2160)),
                "platform": "ggsel",
            },
        ]

    def stop(self) -> None:
        pass

    def account_summary(self, paused: bool = False) -> dict[str, Any]:
        with self._lock:
            return {
                "id": self.id,
                "username": self.username,
                "email": self.email,
                "rating": self.rating,
                "reviews_count": self.reviews_count,
                "is_demo": True,
                "paused": paused,
                "platform": "ggsel",
                "mode": "demo",
                "balance": dict(self.balance),
            }

    def list_items(self, status: str = "APPROVED") -> list[dict[str, Any]]:
        with self._lock:
            if not status or status == "ALL":
                return [dict(i) for i in self._items]
            return [dict(i) for i in self._items if i.get("status") == status]

    def create_item(
        self,
        name: str,
        price: int | float,
        description: str = "",
        category: str = "",
    ) -> dict[str, Any]:
        with self._lock:
            lot = {
                "id": f"GG-{random.randint(400, 999)}",
                "name": name.strip(),
                "description": description.strip(),
                "price": int(round(float(price))),
                "status": "APPROVED",
                "priority": "DEFAULT",
                "views": 0,
                "category": category.strip() or "Цифровые товары",
                "platform": "ggsel",
            }
            self._items.insert(0, lot)
            return dict(lot)

    def update_item(
        self,
        item_id: str,
        name: str | None = None,
        price: int | float | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            it = next((i for i in self._items if i["id"] == item_id), None)
            if not it:
                raise RuntimeError(f"Товар GGSEL {item_id} не найден")
            if name is not None and name.strip():
                it["name"] = name.strip()
            if price is not None:
                if float(price) <= 0:
                    raise ValueError("Цена должна быть > 0")
                it["price"] = int(round(float(price)))
            if description is not None:
                it["description"] = description.strip()
            return dict(it)

    def delete_item(self, item_id: str) -> dict[str, Any]:
        with self._lock:
            before = len(self._items)
            self._items = [i for i in self._items if i["id"] != item_id]
            if len(self._items) == before:
                raise RuntimeError(f"Товар GGSEL {item_id} не найден")
            return {"ok": True}

    def bump_item(self, item_id: str) -> dict[str, Any]:
        return {"ok": False, "unsupported": True, "message": UNSUPPORTED_BUMP_MSG}

    def bump_all(self) -> dict[str, Any]:
        return {"ok": False, "unsupported": True, "message": UNSUPPORTED_BUMP_MSG}

    def restore_item(self, item_id: str) -> dict[str, Any]:
        with self._lock:
            it = next((i for i in self._items if i["id"] == item_id), None)
            if not it:
                raise RuntimeError(f"Товар GGSEL {item_id} не найден")
            it["status"] = "APPROVED"
            return {"ok": True, "item_id": item_id}

    def restore_all(self) -> dict[str, Any]:
        with self._lock:
            cnt = 0
            for it in self._items:
                if it.get("status") == "EXPIRED":
                    it["status"] = "APPROVED"
                    cnt += 1
            return {"ok": True, "restored": cnt}

    def market_check(self, item_id: str) -> dict[str, Any]:
        with self._lock:
            my_it = next((i for i in self._items if i["id"] == item_id), None)
            if not my_it:
                raise RuntimeError(f"Товар GGSEL {item_id} не найден")
            base_p = max(10, int(my_it["price"]))
            competitors = [
                {
                    "name": f"{my_it['name']} • Скидка",
                    "price": max(5, int(round(base_p * 0.89))),
                    "seller": "DigiProShop",
                    "priority": "DEFAULT",
                    "views": 410,
                },
                {
                    "name": f"{my_it['name']} (Авто)",
                    "price": max(5, int(round(base_p * 0.96))),
                    "seller": "GGStore24",
                    "priority": "DEFAULT",
                    "views": 225,
                },
                {
                    "name": f"{my_it['name']} Премиум",
                    "price": int(round(base_p * 1.08)),
                    "seller": "GameVault",
                    "priority": "DEFAULT",
                    "views": 118,
                },
            ]
            return compute_market_check(my_it, competitors, "ggsel")

    def list_deals(self, status: str = "ALL") -> list[dict[str, Any]]:
        with self._lock:
            deals = self._deals
            if status and status != "ALL":
                deals = [d for d in deals if d.get("status") == status]
            return [{k: v for k, v in d.items() if k != "created_at_iso"} for d in deals]

    def update_deal(self, deal_id: str, status: str) -> dict[str, Any]:
        with self._lock:
            clean = _clean_deal_id(deal_id)
            deal = next((d for d in self._deals if _clean_deal_id(d["id"]) == clean), None)
            if not deal:
                raise RuntimeError(f"Продажа GGSEL {deal_id} не найдена")
            deal["status"] = status
            return {"ok": True, "status": status}

    def report_deal_problem(self, deal_id: str, description: str) -> dict[str, Any]:
        with self._lock:
            clean = _clean_deal_id(deal_id)
            deal = next((d for d in self._deals if _clean_deal_id(d["id"]) == clean), None)
            if not deal:
                raise RuntimeError(f"Продажа GGSEL {deal_id} не найдена")
            deal["has_problem"] = True
            return {"ok": True}

    def list_chats(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(c) for c in self._chats]

    def get_chat_messages(self, chat_id: str) -> dict[str, Any]:
        with self._lock:
            ch = next((c for c in self._chats if c["id"] == chat_id), None)
            if not ch:
                raise RuntimeError(f"Диалог GGSEL {chat_id} не найден")
            return {
                "chat_id": chat_id,
                "peer": ch["peer"],
                "platform": "ggsel",
                "fast_replies": Settings.get("fast_replies") or [],
                "messages": [dict(m) for m in self._messages.get(chat_id, [])],
            }

    def send_chat_message(self, chat_id: str, text: str) -> dict[str, Any]:
        with self._lock:
            ch = next((c for c in self._chats if c["id"] == chat_id), None)
            if not ch:
                raise RuntimeError(f"Диалог GGSEL {chat_id} не найден")
            msg = {
                "id": f"ggm-{uuid.uuid4().hex[:6]}",
                "sender": self.username,
                "is_me": True,
                "text": text,
                "images": [],
                "time": format_iso_msk(iso_ago_utc(0)),
            }
            self._messages.setdefault(chat_id, []).append(msg)
            ch["last_text"] = text
            ch["last_time"] = msg["time"]
            ch["unread"] = 0
            return {"ok": True, "message": msg}

    def mark_chat_read(self, chat_id: str) -> dict[str, Any]:
        with self._lock:
            ch = next((c for c in self._chats if c["id"] == chat_id), None)
            if ch:
                ch["unread"] = 0
            return {"ok": True}

    def list_reviews(self, rating: int | None = None) -> list[dict[str, Any]]:
        with self._lock:
            revs = self._reviews
            if rating is not None:
                revs = [r for r in revs if int(r.get("rating") or 0) == int(rating)]
            return [dict(r) for r in revs]

    def get_transactions(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(t) for t in self._transactions]

    def simulate_event(self, kind: str = "random") -> dict[str, Any]:
        if kind == "random":
            kind = random.choice(["deal", "message", "command", "review"])

        with self._lock:
            ch = random.choice(self._chats)
            buyer = ch["peer"]

            if kind in ("message", "command"):
                text = "!гарантия" if kind == "command" else random.choice([
                    "Здравствуйте! Ключ точно рабочий?",
                    "!помощь",
                    "!продавец",
                    "Когда поступит выдача после оплаты?",
                ])
                msg = {
                    "id": f"ggm-{uuid.uuid4().hex[:6]}",
                    "sender": buyer,
                    "is_me": False,
                    "text": text,
                    "images": [],
                    "time": format_iso_msk(iso_ago_utc(0)),
                }
                self._messages.setdefault(ch["id"], []).append(msg)
                ch["last_text"] = text
                ch["last_time"] = msg["time"]
                ch["unread"] = int(ch.get("unread") or 0) + 1
                payload = {"chat_id": ch["id"], "buyer": buyer, "text": text}
                ev_type = "message"
            elif kind == "deal":
                approved = [i for i in self._items if i.get("status") == "APPROVED"]
                lot = random.choice(approved) if approved else self._items[0]
                deal_num = random.randint(56000, 99999)
                deal_id = f"#GG-{deal_num}"
                now_iso = now_msk_iso()
                deal = {
                    "id": deal_id,
                    "chat_id": ch["id"],
                    "status": "PAID",
                    "buyer": buyer,
                    "item_name": lot["name"],
                    "price": float(lot["price"]),
                    "created_at": format_iso_msk(now_iso),
                    "created_at_iso": now_iso,
                    "has_problem": False,
                    "platform": "ggsel",
                }
                self._deals.insert(0, deal)
                self.balance["pending"] = round(self.balance["pending"] + float(lot["price"]), 2)
                self.balance["value"] = round(self.balance["value"] + float(lot["price"]), 2)
                payload = dict(deal)
                ev_type = "deal"
            else:
                lot = self._items[0]
                rev = {
                    "id": f"gg-rev-{random.randint(10, 999)}",
                    "rating": 5,
                    "author": buyer,
                    "item": lot["name"],
                    "text": "Моментальная выдача на GGSEL, рекомендую!",
                    "date": format_iso_msk(iso_ago_utc(0)),
                    "platform": "ggsel",
                }
                self._reviews.insert(0, rev)
                self.reviews_count += 1
                payload = dict(rev)
                ev_type = "review"

        if self._on_event:
            self._on_event(ev_type, payload)
        return {"ok": True, "kind": ev_type, "platform": "ggsel"}


class GgselLiveClient:
    """Live Digiseller / GGSEL Seller API client using seller_id + sha256(api_key + timestamp)."""

    API_BASE = "https://api.digiseller.com/api"

    def __init__(
        self,
        seller_id: str,
        api_key: str,
        proxy: str = "",
        timeout: int = 20,
        on_new_deal: Callable[[dict[str, Any]], None] | None = None,
        on_log: Callable[[str, str], None] | None = None,
    ):
        self.seller_id = str(seller_id or "").strip()
        self.api_key = str(api_key or "").strip()
        self.proxy = normalize_proxy(proxy)
        self.timeout = max(5, int(timeout or 20))
        self._on_new_deal = on_new_deal
        self._on_log = on_log

        self._stop_event = threading.Event()
        self._poll_thread: threading.Thread | None = None
        self._lock = threading.RLock()

        self.session = requests.Session()
        self.session.headers.update({
            "Accept": "application/json",
            "Content-Type": "application/json",
        })
        if self.proxy:
            self.session.proxies.update({
                "http": f"http://{self.proxy}",
                "https": f"http://{self.proxy}",
            })

        self.token: str = ""
        self.token_obtained_at: float = 0.0
        self.username: str = f"Seller_{self.seller_id}"
        self.seen_order_ids: set[str] = set()

    def _log(self, level: str, msg: str) -> None:
        if self._on_log:
            self._on_log(level, msg)

    def _authenticate(self) -> str:
        ts = int(time.time())
        sign = hashlib.sha256(f"{self.api_key}{ts}".encode("utf-8")).hexdigest()
        sid: int | str = int(self.seller_id) if self.seller_id.isdigit() else self.seller_id
        try:
            resp = self.session.post(
                f"{self.API_BASE}/apilogin",
                json={"seller_id": sid, "timestamp": ts, "sign": sign},
                timeout=self.timeout,
            )
        except requests.RequestException as e:
            raise RuntimeError(f"Ошибка сети при авторизации в Digiseller/GGSEL API: {e}") from e

        if resp.status_code >= 400:
            raise RuntimeError(f"Digiseller API вернул HTTP {resp.status_code} при входе")

        try:
            data = resp.json()
        except Exception as e:
            raise RuntimeError(f"Некорректный ответ Digiseller API: {e}") from e

        if int(data.get("retval", -1)) != 0 or not data.get("token"):
            desc = data.get("desc") or data.get("retdesc") or "проверьте Seller ID и API Key"
            raise RuntimeError(f"Ошибка авторизации GGSEL/Digiseller: {desc}")

        self.token = str(data["token"])
        self.token_obtained_at = time.time()
        return self.token

    def _ensure_token(self) -> str:
        if not self.token or (time.time() - self.token_obtained_at) > 5400:
            return self._authenticate()
        return self.token

    def _request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        tok = self._ensure_token()
        q = dict(params or {})
        q.setdefault("token", tok)
        url = f"{self.API_BASE}/{path.lstrip('/')}"
        try:
            resp = self.session.request(
                method,
                url,
                params=q,
                json=json_body,
                timeout=self.timeout,
            )
            if resp.status_code == 401:
                tok = self._authenticate()
                q["token"] = tok
                resp = self.session.request(method, url, params=q, json=json_body, timeout=self.timeout)
        except requests.RequestException as e:
            raise RuntimeError(f"Ошибка сети при обращении к GGSEL/Digiseller API: {e}") from e

        if resp.status_code >= 400:
            raise RuntimeError(f"GGSEL/Digiseller API вернул HTTP {resp.status_code}")
        try:
            data = resp.json()
        except Exception:
            return {}
        if isinstance(data, dict) and data.get("retval") not in (None, 0):
            desc = data.get("desc") or data.get("retdesc") or f"код {data.get('retval')}"
            raise RuntimeError(f"GGSEL/Digiseller API отклонил запрос: {desc}")
        return data if isinstance(data, dict) else {"data": data}

    def connect(self) -> dict[str, Any]:
        if not self.seller_id or not self.seller_id.isdigit():
            raise ValueError("Некорректный Seller ID GGSEL/Digiseller: ожидается числовой идентификатор продавца")
        if not self.api_key or len(self.api_key) < 8 or any(ch.isspace() for ch in self.api_key):
            raise ValueError("Некорректный API Key GGSEL/Digiseller: минимум 8 символов без пробелов")
        if self.proxy and not is_proxy_valid(self.proxy):
            raise ValueError("Некорректный формат прокси (ожидается ip:port или user:pass@ip:port)")

        self._authenticate()

        # Seed seen_order_ids from existing cached_orders + initial open sales snapshot
        cached = read_cached_orders()
        for k in cached.keys():
            if k.startswith("gg:"):
                self.seen_order_ids.add(_clean_deal_id(k[3:]))
        try:
            for d in self.list_deals("PAID"):
                self.seen_order_ids.add(_clean_deal_id(d["id"]))
        except Exception:
            pass

        self._stop_event.clear()
        self._poll_thread = threading.Thread(target=self._poll_loop, daemon=True, name="gg-live-poller")
        self._poll_thread.start()
        return self.account_summary()

    def stop(self) -> None:
        self._stop_event.set()
        try:
            self.session.close()
        except Exception:
            pass

    def _poll_loop(self) -> None:
        while not self._stop_event.wait(12.0):
            try:
                deals = self.list_deals("PAID")
                for d in deals:
                    cid = _clean_deal_id(d["id"])
                    if cid and cid not in self.seen_order_ids:
                        self.seen_order_ids.add(cid)
                        if self._on_new_deal:
                            self._on_new_deal(d)
            except Exception as e:
                if not self._stop_event.is_set():
                    self._log("WARN", f"[GGSEL] Ошибка опроса продаж: {e}")

    def account_summary(self, paused: bool = False) -> dict[str, Any]:
        return {
            "id": self.seller_id,
            "username": self.username,
            "email": "-",
            "rating": 5.0,
            "reviews_count": 0,
            "is_demo": False,
            "paused": paused,
            "platform": "ggsel",
            "mode": "live",
            "balance": {
                "value": 0.0,
                "available": 0.0,
                "withdrawable": 0.0,
                "pending": 0.0,
                "frozen": 0.0,
            },
        }

    def list_items(self, status: str = "APPROVED") -> list[dict[str, Any]]:
        data = self._request(
            "POST",
            "/seller-goods",
            json_body={
                "id_seller": int(self.seller_id),
                "order_col": "name",
                "order_dir": "asc",
                "rows": 50,
                "page": 1,
                "currency": "RUR",
            },
        )
        rows = data.get("rows") or data.get("products") or []
        out: list[dict[str, Any]] = []
        for row in rows:
            is_enabled = bool(row.get("enabled", 1))
            in_stock = bool(row.get("in_stock", 1))
            if is_enabled and in_stock:
                st = "APPROVED"
            elif not is_enabled:
                st = "EXPIRED"
            else:
                st = "SOLD"
            if status and status != "ALL" and st != status:
                continue
            out.append({
                "id": str(row.get("id_goods") or row.get("id") or ""),
                "name": str(row.get("name_goods") or row.get("name") or "-"),
                "description": "",
                "price": float(row.get("price_rur") or row.get("price") or 0),
                "status": st,
                "priority": "DEFAULT",
                "views": int(row.get("cnt_sell") or 0),
                "category": "",
                "platform": "ggsel",
            })
        return out

    def create_item(self, name: str, price: int | float, description: str = "", category: str = "") -> dict[str, Any]:
        raise RuntimeError(
            "Создание нового товара на живом аккаунте GGSEL/Digiseller требует выбора категории и параметров контента в кабинете my.digiseller.ru"
        )

    def update_item(
        self,
        item_id: str,
        name: str | None = None,
        price: int | float | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {}
        if name is not None and name.strip():
            body["name"] = [{"locale": "ru-RU", "value": name.strip()}]
        if price is not None:
            if float(price) <= 0:
                raise ValueError("Цена должна быть > 0")
            body["price"] = {"price": float(price), "currency": "RUB"}
        if not body:
            raise ValueError("Не указаны параметры для обновления товара")
        self._request("POST", f"/product/edit/base/{item_id}", json_body=body)
        return {"ok": True}

    def delete_item(self, item_id: str) -> dict[str, Any]:
        self._request("POST", f"/product/edit/base/{item_id}", json_body={"enabled": False})
        return {"ok": True}

    def bump_item(self, item_id: str) -> dict[str, Any]:
        return {"ok": False, "unsupported": True, "message": UNSUPPORTED_BUMP_MSG}

    def bump_all(self) -> dict[str, Any]:
        return {"ok": False, "unsupported": True, "message": UNSUPPORTED_BUMP_MSG}

    def restore_item(self, item_id: str) -> dict[str, Any]:
        self._request("POST", f"/product/edit/base/{item_id}", json_body={"enabled": True})
        return {"ok": True}

    def restore_all(self) -> dict[str, Any]:
        return {"ok": True, "restored": 0}

    def market_check(self, item_id: str) -> dict[str, Any]:
        items = self.list_items("ALL")
        target = next((i for i in items if i["id"] == str(item_id)), None)
        if not target:
            raise RuntimeError(f"Товар GGSEL {item_id} не найден")
        return compute_market_check(target, [], "ggsel")

    def list_deals(self, status: str = "ALL") -> list[dict[str, Any]]:
        data = self._request(
            "POST",
            "/seller-sells/v2",
            json_body={"product_ids": [], "date_start": "", "date_finish": "", "returned": 0, "page": 1, "rows": 30},
        )
        rows = data.get("rows") or []
        out: list[dict[str, Any]] = []
        for row in rows:
            inv = str(row.get("invoice_id") or "")
            if not inv:
                continue
            returned = bool(row.get("returned"))
            norm_st = "ROLLED_BACK" if returned else "PAID"
            if status and status != "ALL" and norm_st != status:
                continue
            out.append({
                "id": f"#{inv}",
                "chat_id": inv,
                "status": norm_st,
                "buyer": str(row.get("email") or "Покупатель"),
                "item_name": str(row.get("product_name") or "-"),
                "price": float(row.get("amount_in") or 0),
                "created_at": str(row.get("date_pay") or format_iso_msk(now_msk_iso())),
                "has_problem": False,
                "platform": "ggsel",
            })
        return out

    def update_deal(self, deal_id: str, status: str) -> dict[str, Any]:
        raise RuntimeError("Изменение статуса продажи GGSEL выполняется через личный кабинет Digiseller")

    def report_deal_problem(self, deal_id: str, description: str) -> dict[str, Any]:
        raise RuntimeError("Обращение в арбитраж GGSEL/Digiseller выполняется из панели my.digiseller.ru")

    def list_chats(self) -> list[dict[str, Any]]:
        data = self._request("GET", "/debates/v2/chats", params={"page": 1, "pagesize": 30})
        chats = data.get("items") or []
        return [
            {
                "id": str(c.get("id_i") or ""),
                "peer": str(c.get("email") or f"Заказ #{c.get('id_i', '')}"),
                "unread": int(c.get("cnt_new") or 0),
                "last_text": str(c.get("last_message") or ""),
                "last_time": str(c.get("date_last") or ""),
                "platform": "ggsel",
            }
            for c in chats
            if c.get("id_i")
        ]

    def get_chat_messages(self, chat_id: str) -> dict[str, Any]:
        data = self._request("GET", "/debates/v2/", params={"id_i": chat_id})
        items = data.get("items") or []
        msgs = [
            {
                "id": str(m.get("id") or uuid.uuid4().hex[:6]),
                "sender": self.username if m.get("seller") else "Покупатель",
                "is_me": bool(m.get("seller")),
                "text": str(m.get("message") or ""),
                "images": [],
                "time": str(m.get("date_written") or ""),
            }
            for m in items
        ]
        return {
            "chat_id": chat_id,
            "peer": f"Заказ #{chat_id}",
            "platform": "ggsel",
            "fast_replies": Settings.get("fast_replies") or [],
            "messages": msgs,
        }

    def send_chat_message(self, chat_id: str, text: str) -> dict[str, Any]:
        self._request("POST", "/debates/v2/", params={"id_i": chat_id}, json_body={"message": text})
        return {"ok": True}

    def mark_chat_read(self, chat_id: str) -> dict[str, Any]:
        return {"ok": True}

    def list_reviews(self, rating: int | None = None) -> list[dict[str, Any]]:
        data = self._request(
            "GET",
            "/reviews",
            params={"seller_id": self.seller_id, "type": "all", "page": 1, "rows": 25},
        )
        revs = data.get("review") or []
        out: list[dict[str, Any]] = []
        for r in revs:
            r_type = str(r.get("type") or "good")
            stars = 5 if r_type == "good" else 1
            if rating is not None and stars != int(rating):
                continue
            out.append({
                "id": str(r.get("id") or uuid.uuid4().hex[:6]),
                "rating": stars,
                "author": "Покупатель",
                "item": str(r.get("product_name") or "-"),
                "text": str(r.get("info") or "-"),
                "date": str(r.get("date") or "-"),
                "platform": "ggsel",
            })
        return out

    def get_transactions(self) -> list[dict[str, Any]]:
        return []


class GgselAdapter(BaseMarketplaceAdapter):
    """GGSEL / Digiseller marketplace adapter supporting Sandbox/Demo and Live Seller API."""

    platform = "ggsel"

    def __init__(
        self,
        warehouse: WarehouseManager | None = None,
        add_log_fn: Callable[[str, str], None] | None = None,
    ):
        super().__init__(warehouse=warehouse, add_log_fn=add_log_fn)
        self._client: GgselSandboxClient | GgselLiveClient | None = None
        self._lock = threading.RLock()
        self._seen_order_ids: set[str] = set()
        self._initialized_users: set[str] = set()

    def _require_client(self) -> GgselSandboxClient | GgselLiveClient:
        if not self._client or not self.connected:
            raise RuntimeError("Площадка GGSEL не подключена")
        return self._client

    def _seed_seen_orders(self) -> None:
        cached = read_cached_orders()
        for k in cached.keys():
            if k.startswith("gg:"):
                self._seen_order_ids.add(_clean_deal_id(k[3:]))
        if isinstance(self._client, GgselSandboxClient):
            for d in self._client.list_deals("ALL"):
                if d.get("status") != "PAID":
                    self._seen_order_ids.add(_clean_deal_id(d["id"]))

    def connect_demo(self) -> dict[str, Any]:
        with self._lock:
            self.disconnect()
            client = GgselSandboxClient(on_event=self._on_sandbox_event)
            self._client = client
            self.connected = True
            self.mode = "demo"
            self.paused = False
            self.last_error = ""
            self._seen_order_ids.clear()
            self._seed_seen_orders()
            self.log("INFO", f"[GGSEL] Демо-песочница запущена (@{client.username})")
            return {"ok": True, "account": self.account_summary()}

    def connect_live(self, creds: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            seller_id = str(creds.get("seller_id") or "").strip()
            api_key = str(creds.get("api_key") or "").strip()
            proxy = str(creds.get("proxy") or "").strip()

            cfg = Settings.get("config") or {}
            gg_cfg = (cfg.get("marketplaces") or {}).get("ggsel") or {}
            timeout = int(gg_cfg.get("requests_timeout", 20))
            prx = normalize_proxy(proxy)

            client = GgselLiveClient(
                seller_id=seller_id,
                api_key=api_key,
                proxy=prx,
                timeout=timeout,
                on_new_deal=self._process_paid_order,
                on_log=self.log,
            )
            try:
                acc = client.connect()
            except Exception as e:
                client.stop()
                self.last_error = str(e)
                raise

            self.disconnect()
            self._client = client
            self.connected = True
            self.mode = "live"
            self.paused = False
            self.last_error = ""
            self._seen_order_ids = set(client.seen_order_ids)

            cfg.setdefault("marketplaces", {}).setdefault("ggsel", {})
            cfg["marketplaces"]["ggsel"]["seller_id"] = seller_id
            cfg["marketplaces"]["ggsel"]["api_key"] = api_key
            cfg["marketplaces"]["ggsel"]["proxy"] = prx
            Settings.set("config", cfg)

            self.log("INFO", f"[GGSEL] Подключен live-кабинет Seller #{seller_id}")
            return {"ok": True, "account": acc}

    def disconnect(self) -> None:
        with self._lock:
            if self._client is not None:
                try:
                    self._client.stop()
                finally:
                    self._client = None
            self.connected = False
            self.mode = "off"
            self.paused = False
            self.last_error = ""

    def account_summary(self) -> dict[str, Any] | None:
        if not self._client or not self.connected:
            return None
        return self._client.account_summary(paused=self.paused)

    def _on_sandbox_event(self, ev_type: str, payload: dict[str, Any]) -> None:
        if ev_type == "deal":
            self._process_paid_order(payload)
        elif ev_type == "message":
            self._process_incoming_message(payload)
        elif ev_type == "review":
            self.log("EVENT", f"[GGSEL] ⭐ Новый отзыв ({payload.get('rating', 5)}/5) от {payload.get('author', '?')}")

    def _process_incoming_message(self, payload: dict[str, Any]) -> None:
        buyer = str(payload.get("buyer") or "?")
        text = str(payload.get("text") or "")
        chat_id = str(payload.get("chat_id") or "")
        self.metrics["messages_in"] += 1
        self.log("CHAT", f"[GGSEL] {buyer}: {text[:90]}")
        if self.paused or not self._client:
            return

        cfg = Settings.get("config") or {}
        if is_blacklisted_user(buyer, cfg):
            self.log("WARN", f"[GGSEL] ⛔ Сообщение от пользователя в ЧС: {buyer}")
            if (cfg.get("extras") or {}).get("blacklist_block_auto", True):
                return

        if buyer not in self._initialized_users:
            self._initialized_users.add(buyer)
            msgs_cfg = Settings.get("messages") or {}
            first_msg = msgs_cfg.get("first_message") or {}
            if first_msg.get("enabled") and first_msg.get("text"):
                txt = "\n".join(first_msg["text"]).replace("{user.username}", buyer)
                self.send_chat_message(chat_id, txt)

        low = text.strip().lower()
        if low in ("!продавец", "!seller"):
            self.metrics["seller_calls"] += 1
            self.metrics["alerts"] += 1
            self.log("WARN", f"[GGSEL] 🔔 Покупатель {buyer} вызвал продавца (!продавец)")
            msgs_cfg = Settings.get("messages") or {}
            seller_msg = msgs_cfg.get("cmd_seller") or {}
            if seller_msg.get("enabled") and seller_msg.get("text"):
                self.send_chat_message(chat_id, "\n".join(seller_msg["text"]))
            return

        cmds = Settings.get("custom_commands") or {}
        matched = next((k for k in cmds.keys() if k.lower() == low), None)
        if matched:
            lines = cmds[matched]
            reply = "\n".join(lines) if isinstance(lines, list) else str(lines)
            self.send_chat_message(chat_id, reply)
            self.log("AUTO", f"[GGSEL] 💬 Ответ на команду {matched} для {buyer}")

    def _process_paid_order(self, deal: dict[str, Any]) -> None:
        raw_id = str(deal.get("id") or "")
        clean_id = _clean_deal_id(raw_id)
        if not clean_id:
            return
        cache_key = f"gg:{clean_id}"

        with self._lock:
            existing = read_cached_orders().get(cache_key)
            if clean_id in self._seen_order_ids or (existing and existing.get("delivered")):
                return
            self._seen_order_ids.add(clean_id)

        buyer = str(deal.get("buyer") or "?")
        item_name = str(deal.get("item_name") or "?")
        price = float(deal.get("price") or 0.0)
        chat_id = str(deal.get("chat_id") or "")
        status = str(deal.get("status") or "PAID")
        created_iso = str(deal.get("created_at_iso") or now_msk_iso())

        self.metrics["deals_new"] += 1
        self.metrics["alerts"] += 1

        upsert_cached_order(cache_key, {
            "id": raw_id or f"#{clean_id}",
            "platform": "ggsel",
            "price": price,
            "net_price": round(price * 0.95, 2),
            "cost": 0.0,
            "status": status,
            "date": created_iso,
            "item_id": "",
            "item_name": item_name,
            "delivered": False,
        })
        self.log("DEAL", f"[GGSEL] 💰 Новая продажа {raw_id}: {buyer} купил «{item_name}» за {price}₽")

        if self.paused or not self._client:
            return

        cfg = Settings.get("config") or {}
        if is_blacklisted_user(buyer, cfg):
            self.log("WARN", f"[GGSEL] ⛔ Покупатель {buyer} в ЧС — автовыдача пропущена")
            if (cfg.get("extras") or {}).get("blacklist_block_auto", True):
                return

        gg_cfg = (cfg.get("marketplaces") or {}).get("ggsel") or {}
        if not gg_cfg.get("auto_deliver", True):
            return

        is_live = isinstance(self._client, GgselLiveClient)
        if is_live and not chat_id:
            self._seen_order_ids.discard(clean_id)
            self.metrics["alerts"] += 1
            self.log("ERR", f"[GGSEL] Отсутствует ID диалога для заказа {raw_id}")
            return

        # 1. Smart Warehouse allocation first
        wh_res = self.warehouse.allocate_for_order(item_name, buyer, clean_id)
        if wh_res is not None:
            if wh_res["fulfilled"]:
                sent_ok = False
                if chat_id:
                    try:
                        self.send_chat_message(chat_id, wh_res["formatted_message"])
                        sent_ok = True
                    except Exception as e:
                        self.warehouse.rollback_allocation(wh_res.get("record"))
                        self._seen_order_ids.discard(clean_id)
                        self.metrics["alerts"] += 1
                        self.log("ERR", f"[GGSEL] Ошибка отправки автовыдачи в чат {chat_id}: {e}")
                if sent_ok or (not chat_id and not is_live):
                    update_cached_order_fields(cache_key, {
                        "cost": float(wh_res.get("cost") or 0.0),
                        "delivered": True,
                    })
                    self.metrics["auto_deliveries"] += 1
                    self.log(
                        "AUTO",
                        f"[GGSEL] 🏭 Склад [{wh_res['shelf_name']}] → {buyer}: выдано {wh_res['qty']} шт. (остаток: {wh_res['remaining']})",
                    )
                    if wh_res.get("partial"):
                        self.metrics["alerts"] += 1
                        self.log("WARN", f"[GGSEL] ⚠️ Неполная выдача: требовалось {wh_res['requested_qty']} шт., выдано {wh_res['qty']} шт.")
                    if wh_res.get("low_stock"):
                        self.metrics["alerts"] += 1
                        self.log("WARN", f"[GGSEL] ⚠️ Мало остатков на полке «{wh_res['shelf_name']}»: {wh_res['remaining']} шт.")
            else:
                self.metrics["alerts"] += 1
                self.log("WARN", f"[GGSEL] 📦 Полка «{wh_res['shelf_name']}» пуста — выдача для «{item_name}» не выполнена!")
                if wh_res.get("out_of_stock_message") and chat_id:
                    try:
                        self.send_chat_message(chat_id, wh_res["out_of_stock_message"])
                    except Exception:
                        pass
            return

        # 2. Fallback to legacy auto_deliveries rules
        auto_deliveries = Settings.get("auto_deliveries") or []
        for idx, ad in enumerate(list(auto_deliveries)):
            phrases = ad.get("keyphrases") or []
            if any(p.lower() in item_name.lower() or item_name.lower() == p.lower() for p in phrases):
                if ad.get("piece"):
                    goods = ad.get("goods") or []
                    if not goods:
                        self.log("WARN", f"[GGSEL] 📦 Нет остатков автовыдачи для «{item_name}»!")
                        break
                    good = goods[0]
                    try:
                        if chat_id:
                            self.send_chat_message(chat_id, good)
                        elif is_live:
                            raise RuntimeError("Отсутствует ID диалога GGSEL для отправки автовыдачи")
                        auto_deliveries[idx]["goods"].pop(0)
                        Settings.set("auto_deliveries", auto_deliveries)
                        update_cached_order_fields(cache_key, {"delivered": True})
                        self.metrics["auto_deliveries"] += 1
                        self.log("AUTO", f"[GGSEL] 🚀 Автовыдача для {buyer}: «{good[:40]}»")
                    except Exception as e:
                        self._seen_order_ids.discard(clean_id)
                        self.metrics["alerts"] += 1
                        self.log("ERR", f"[GGSEL] Ошибка автовыдачи: {e}")
                else:
                    msg_lines = ad.get("message") or []
                    text_out = "\n".join(msg_lines) if isinstance(msg_lines, list) else str(msg_lines)
                    if text_out:
                        try:
                            if chat_id:
                                self.send_chat_message(chat_id, text_out)
                            elif is_live:
                                raise RuntimeError("Отсутствует ID диалога GGSEL для отправки автовыдачи")
                            update_cached_order_fields(cache_key, {"delivered": True})
                            self.metrics["auto_deliveries"] += 1
                            self.log("AUTO", f"[GGSEL] 🚀 Отправлена автовыдача покупателю {buyer}")
                        except Exception as e:
                            self._seen_order_ids.discard(clean_id)
                            self.metrics["alerts"] += 1
                            self.log("ERR", f"[GGSEL] Ошибка автовыдачи: {e}")
                break

    def list_items(self, status: str = "APPROVED") -> list[dict[str, Any]]:
        return self._require_client().list_items(status)

    def create_item(
        self,
        name: str,
        price: int | float,
        description: str = "",
        category: str = "",
    ) -> dict[str, Any]:
        if not name.strip() or float(price) <= 0:
            raise ValueError("Укажите название и цену > 0")
        res = self._require_client().create_item(name, price, description, category)
        self.log("INFO", f"[GGSEL] 🛍️ Создан товар «{name.strip()}» за {price}₽")
        return {"ok": True, "id": res.get("id", ""), "platform": self.platform}

    def update_item(
        self,
        item_id: str,
        name: str | None = None,
        price: int | float | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        self._require_client().update_item(item_id, name=name, price=price, description=description)
        self.log("INFO", f"[GGSEL] ✏️ Обновлён товар {item_id}")
        return {"ok": True, "platform": self.platform}

    def delete_item(self, item_id: str) -> dict[str, Any]:
        self._require_client().delete_item(item_id)
        self.log("WARN", f"[GGSEL] 🗑️ Удалён товар {item_id}")
        return {"ok": True, "platform": self.platform}

    def bump_item(self, item_id: str) -> dict[str, Any]:
        res = self._require_client().bump_item(item_id)
        return {**res, "platform": self.platform}

    def bump_all(self) -> dict[str, Any]:
        res = self._require_client().bump_all()
        return {**res, "platform": self.platform}

    def restore_item(self, item_id: str) -> dict[str, Any]:
        res = self._require_client().restore_item(item_id)
        self.metrics["restores"] += 1
        self.log("AUTO", f"[GGSEL] ♻️ Включён товар {item_id}")
        return {**res, "platform": self.platform}

    def restore_all(self) -> dict[str, Any]:
        res = self._require_client().restore_all()
        self.metrics["restores"] += int(res.get("restored") or 0)
        self.log("AUTO", f"[GGSEL] ♻️ Включено товаров: {res.get('restored', 0)}")
        return {**res, "platform": self.platform}

    def market_check(self, item_id: str) -> dict[str, Any]:
        return self._require_client().market_check(item_id)

    def list_deals(self, status: str = "ALL") -> list[dict[str, Any]]:
        return self._require_client().list_deals(status)

    def update_deal(self, deal_id: str, status: str) -> dict[str, Any]:
        res = self._require_client().update_deal(deal_id, status)
        update_cached_order_fields(f"gg:{_clean_deal_id(deal_id)}", {"status": status})
        self.log("DEAL", f"[GGSEL] Продажа {deal_id} → {status}")
        return {**res, "platform": self.platform}

    def report_deal_problem(
        self,
        deal_id: str,
        description: str,
        template_id: str | None = None,
    ) -> dict[str, Any]:
        if not description.strip():
            raise ValueError("Укажите описание проблемы")
        res = self._require_client().report_deal_problem(deal_id, description.strip())
        self.log("WARN", f"[GGSEL] Отправлена жалоба по продаже {deal_id}")
        return {**res, "platform": self.platform}

    def list_chats(self) -> list[dict[str, Any]]:
        return self._require_client().list_chats()

    def get_chat_messages(self, chat_id: str) -> dict[str, Any]:
        return self._require_client().get_chat_messages(chat_id)

    def send_chat_message(
        self,
        chat_id: str,
        text: str,
        image_base64: str = "",
        filename: str = "image.png",
    ) -> dict[str, Any]:
        if image_base64:
            raise RuntimeError("Отправка изображений в диалоги GGSEL через API не поддерживается")
        clean = (text or "").strip()
        if not clean:
            raise ValueError("Текст сообщения не может быть пустым")
        res = self._require_client().send_chat_message(chat_id, clean)
        self.metrics["messages_out"] += 1
        self.log("CHAT", f"[GGSEL] Я → диалог {chat_id}: {clean[:60]}")
        return {**res, "platform": self.platform}

    def mark_chat_read(self, chat_id: str) -> dict[str, Any]:
        return self._require_client().mark_chat_read(chat_id)

    def list_reviews(self, rating: int | None = None) -> list[dict[str, Any]]:
        return self._require_client().list_reviews(rating)

    def get_transactions(self) -> list[dict[str, Any]]:
        return self._require_client().get_transactions()

    def simulate_event(self, kind: str = "random") -> dict[str, Any]:
        client = self._require_client()
        if not isinstance(client, GgselSandboxClient):
            raise RuntimeError("Симуляция доступна только в Демо-режиме GGSEL")
        return client.simulate_event(kind)
