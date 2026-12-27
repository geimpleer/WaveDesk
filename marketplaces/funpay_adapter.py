from __future__ import annotations

import json
import random
import re
import threading
import uuid
from typing import Any, Callable

import requests
from bs4 import BeautifulSoup

from engine.config import Settings
from engine.utils import (
    format_iso_msk,
    is_funpay_key_valid,
    is_proxy_valid,
    is_user_agent_valid,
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

DEFAULT_FP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def _clean_deal_id(deal_id: str) -> str:
    return str(deal_id or "").strip().lstrip("#")


class FunpaySandboxClient:
    """In-memory deterministic Funpay marketplace simulator for Demo Mode & automated tests."""

    def __init__(self, on_event: Callable[[str, dict[str, Any]], None] | None = None):
        self._on_event = on_event
        self._lock = threading.RLock()
        self.id = "fp-demo-001"
        self.username = "WaveFun_Demo"
        self.email = "funpay-demo@wavedesk.local"
        self.rating = 4.92
        self.reviews_count = 38
        self.balance = {
            "value": 6420.0,
            "available": 5100.0,
            "withdrawable": 5100.0,
            "pending": 1320.0,
            "frozen": 0.0,
        }

        self._items: list[dict[str, Any]] = [
            {
                "id": "FP-101",
                "name": "Steam Random Key • Автовыдача",
                "description": "Моментальная выдача лицензионного ключа Steam 24/7.",
                "price": 199,
                "status": "APPROVED",
                "priority": "PREMIUM",
                "views": 184,
                "category": "Steam / Ключи",
                "platform": "funpay",
            },
            {
                "id": "FP-102",
                "name": "Discord Nitro 1 мес • Гифт",
                "description": "Официальная подарочная ссылка без входа на аккаунт.",
                "price": 449,
                "status": "APPROVED",
                "priority": "DEFAULT",
                "views": 95,
                "category": "Discord / Nitro",
                "platform": "funpay",
            },
            {
                "id": "FP-103",
                "name": "Valorant Аккаунт EU • Скины",
                "description": "Полный доступ, смена почты и пароля.",
                "price": 990,
                "status": "EXPIRED",
                "priority": "DEFAULT",
                "views": 42,
                "category": "Valorant / Аккаунты",
                "platform": "funpay",
            },
            {
                "id": "FP-104",
                "name": "800 Robux • Промокод",
                "description": "Официальный код активации Roblox.",
                "price": 790,
                "status": "SOLD",
                "priority": "DEFAULT",
                "views": 210,
                "category": "Roblox / Robux",
                "platform": "funpay",
            },
        ]

        self._messages: dict[str, list[dict[str, Any]]] = {
            "fp-chat-1": [
                {
                    "id": "fpm-1",
                    "sender": "denis_fp",
                    "is_me": False,
                    "text": "Оплатил заказ #FP-84210, жду ключ!",
                    "images": [],
                    "time": format_iso_msk(iso_ago_utc(14)),
                }
            ],
            "fp-chat-2": [
                {
                    "id": "fpm-2",
                    "sender": "kira_play",
                    "is_me": False,
                    "text": "Ссылка работает в РФ?",
                    "images": [],
                    "time": format_iso_msk(iso_ago_utc(60)),
                },
                {
                    "id": "fpm-3",
                    "sender": self.username,
                    "is_me": True,
                    "text": "Да, всё активируется без ограничений!",
                    "images": [],
                    "time": format_iso_msk(iso_ago_utc(55)),
                },
            ],
            "fp-chat-3": [
                {
                    "id": "fpm-4",
                    "sender": "max_loot",
                    "is_me": False,
                    "text": "Всё пришло за секунду, спасибо!",
                    "images": [],
                    "time": format_iso_msk(iso_ago_utc(180)),
                }
            ],
        }

        self._chats: list[dict[str, Any]] = [
            {
                "id": "fp-chat-1",
                "peer": "denis_fp",
                "unread": 1,
                "last_text": "Оплатил заказ #FP-84210, жду ключ!",
                "last_time": format_iso_msk(iso_ago_utc(14)),
                "platform": "funpay",
            },
            {
                "id": "fp-chat-2",
                "peer": "kira_play",
                "unread": 0,
                "last_text": "Да, всё активируется без ограничений!",
                "last_time": format_iso_msk(iso_ago_utc(55)),
                "platform": "funpay",
            },
            {
                "id": "fp-chat-3",
                "peer": "max_loot",
                "unread": 0,
                "last_text": "Всё пришло за секунду, спасибо!",
                "last_time": format_iso_msk(iso_ago_utc(180)),
                "platform": "funpay",
            },
        ]

        self._deals: list[dict[str, Any]] = [
            {
                "id": "#FP-84210",
                "chat_id": "fp-chat-1",
                "status": "PAID",
                "buyer": "denis_fp",
                "item_name": "Steam Random Key • Автовыдача",
                "price": 199,
                "created_at": format_iso_msk(iso_ago_utc(15)),
                "created_at_iso": iso_ago_utc(15),
                "has_problem": False,
                "platform": "funpay",
            },
            {
                "id": "#FP-84195",
                "chat_id": "fp-chat-2",
                "status": "SENT",
                "buyer": "kira_play",
                "item_name": "Discord Nitro 1 мес • Гифт",
                "price": 449,
                "created_at": format_iso_msk(iso_ago_utc(62)),
                "created_at_iso": iso_ago_utc(62),
                "has_problem": False,
                "platform": "funpay",
            },
            {
                "id": "#FP-84112",
                "chat_id": "fp-chat-3",
                "status": "CONFIRMED",
                "buyer": "max_loot",
                "item_name": "800 Robux • Промокод",
                "price": 790,
                "created_at": format_iso_msk(iso_ago_utc(185)),
                "created_at_iso": iso_ago_utc(185),
                "has_problem": False,
                "platform": "funpay",
            },
        ]

        self._reviews: list[dict[str, Any]] = [
            {
                "id": "fp-rev-1",
                "rating": 5,
                "author": "max_loot",
                "item": "800 Robux • Промокод",
                "text": "Моментальная выдача на Funpay, всё чётко!",
                "date": format_iso_msk(iso_ago_utc(175)),
                "platform": "funpay",
            }
        ]

        self._transactions: list[dict[str, Any]] = [
            {
                "id": "fp-tx-1",
                "operation": "SELL",
                "value": 766.3,
                "status": "CONFIRMED",
                "date": format_iso_msk(iso_ago_utc(175)),
                "platform": "funpay",
            },
            {
                "id": "fp-tx-2",
                "operation": "WITHDRAW",
                "value": 3000.0,
                "status": "CONFIRMED",
                "date": format_iso_msk(iso_ago_utc(1440)),
                "platform": "funpay",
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
                "platform": "funpay",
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
                "id": f"FP-{random.randint(200, 999)}",
                "name": name.strip(),
                "description": description.strip(),
                "price": int(round(float(price))),
                "status": "APPROVED",
                "priority": "DEFAULT",
                "views": 0,
                "category": category.strip() or "Digital / Автовыдача",
                "platform": "funpay",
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
                raise RuntimeError(f"Лот Funpay {item_id} не найден")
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
                raise RuntimeError(f"Лот Funpay {item_id} не найден")
            return {"ok": True}

    def bump_item(self, item_id: str) -> dict[str, Any]:
        with self._lock:
            it = next((i for i in self._items if i["id"] == item_id), None)
            if not it:
                raise RuntimeError(f"Лот Funpay {item_id} не найден")
            it["priority"] = "PREMIUM"
            return {"ok": True, "item_id": item_id}

    def bump_all(self) -> dict[str, Any]:
        with self._lock:
            approved = [i for i in self._items if i.get("status") == "APPROVED"]
            for it in approved:
                it["priority"] = "PREMIUM"
            return {"ok": True, "total": len(approved), "bumped": len(approved)}

    def restore_item(self, item_id: str) -> dict[str, Any]:
        with self._lock:
            it = next((i for i in self._items if i["id"] == item_id), None)
            if not it:
                raise RuntimeError(f"Лот Funpay {item_id} не найден")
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
                raise RuntimeError(f"Лот Funpay {item_id} не найден")
            base_p = max(10, int(my_it["price"]))
            competitors = [
                {
                    "name": f"{my_it['name']} • Быстро",
                    "price": max(5, int(round(base_p * 0.91))),
                    "seller": "FunStoreTop",
                    "priority": "PREMIUM",
                    "views": 240,
                },
                {
                    "name": f"{my_it['name']} 24/7",
                    "price": max(5, int(round(base_p * 0.97))),
                    "seller": "KeyMasterFP",
                    "priority": "DEFAULT",
                    "views": 135,
                },
                {
                    "name": f"{my_it['name']} Гарантия",
                    "price": int(round(base_p * 1.06)),
                    "seller": "MegaSellerFP",
                    "priority": "DEFAULT",
                    "views": 68,
                },
            ]
            return compute_market_check(my_it, competitors, "funpay")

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
                raise RuntimeError(f"Сделка Funpay {deal_id} не найдена")
            deal["status"] = status
            return {"ok": True, "status": status}

    def report_deal_problem(self, deal_id: str, description: str) -> dict[str, Any]:
        with self._lock:
            clean = _clean_deal_id(deal_id)
            deal = next((d for d in self._deals if _clean_deal_id(d["id"]) == clean), None)
            if not deal:
                raise RuntimeError(f"Сделка Funpay {deal_id} не найдена")
            deal["has_problem"] = True
            return {"ok": True}

    def list_chats(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(c) for c in self._chats]

    def get_chat_messages(self, chat_id: str) -> dict[str, Any]:
        with self._lock:
            ch = next((c for c in self._chats if c["id"] == chat_id), None)
            if not ch:
                raise RuntimeError(f"Чат Funpay {chat_id} не найден")
            return {
                "chat_id": chat_id,
                "peer": ch["peer"],
                "platform": "funpay",
                "fast_replies": Settings.get("fast_replies") or [],
                "messages": [dict(m) for m in self._messages.get(chat_id, [])],
            }

    def send_chat_message(self, chat_id: str, text: str) -> dict[str, Any]:
        with self._lock:
            ch = next((c for c in self._chats if c["id"] == chat_id), None)
            if not ch:
                raise RuntimeError(f"Чат Funpay {chat_id} не найден")
            msg = {
                "id": f"fpm-{uuid.uuid4().hex[:6]}",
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
                    "Здравствуйте! Товар в наличии?",
                    "!помощь",
                    "!продавец",
                    "Когда сможете отправить заказ?",
                ])
                msg = {
                    "id": f"fpm-{uuid.uuid4().hex[:6]}",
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
                deal_num = random.randint(85000, 99999)
                deal_id = f"#FP-{deal_num}"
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
                    "platform": "funpay",
                }
                self._deals.insert(0, deal)
                self.balance["pending"] = round(self.balance["pending"] + float(lot["price"]), 2)
                self.balance["value"] = round(self.balance["value"] + float(lot["price"]), 2)
                payload = dict(deal)
                ev_type = "deal"
            else:
                lot = self._items[0]
                rev = {
                    "id": f"fp-rev-{random.randint(10, 999)}",
                    "rating": 5,
                    "author": buyer,
                    "item": lot["name"],
                    "text": "Быстрая доставка и отличная поддержка!",
                    "date": format_iso_msk(iso_ago_utc(0)),
                    "platform": "funpay",
                }
                self._reviews.insert(0, rev)
                self.reviews_count += 1
                payload = dict(rev)
                ev_type = "review"

        if self._on_event:
            self._on_event(ev_type, payload)
        return {"ok": True, "kind": ev_type, "platform": "funpay"}


class FunpayLiveClient:
    """Live HTTP/HTML client for Funpay using golden_key cookie + BeautifulSoup."""

    BASE_URL = "https://funpay.com"

    def __init__(
        self,
        golden_key: str,
        user_agent: str = "",
        proxy: str = "",
        timeout: int = 20,
        on_new_deal: Callable[[dict[str, Any]], None] | None = None,
        on_log: Callable[[str, str], None] | None = None,
    ):
        self.golden_key = (golden_key or "").strip()
        self.user_agent = (user_agent or "").strip() or DEFAULT_FP_UA
        self.proxy = normalize_proxy(proxy)
        self.timeout = max(5, int(timeout or 20))
        self._on_new_deal = on_new_deal
        self._on_log = on_log

        self._stop_event = threading.Event()
        self._poll_thread: threading.Thread | None = None
        self._lock = threading.RLock()

        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": self.user_agent,
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8",
        })
        if self.proxy:
            self.session.proxies.update({
                "http": f"http://{self.proxy}",
                "https": f"http://{self.proxy}",
            })
        self.session.cookies.set("golden_key", self.golden_key, domain="funpay.com", path="/")

        self.user_id: str = ""
        self.username: str = ""
        self.csrf_token: str = ""
        self.balance_value: float = 0.0
        self.seen_order_ids: set[str] = set()
        self._chat_node_cache: dict[str, str] = {}
        self._deal_chat_cache: dict[str, str] = {}
        self._buyer_last_deal: dict[str, str] = {}

    def _log(self, level: str, msg: str) -> None:
        if self._on_log:
            self._on_log(level, msg)

    def _get(self, path: str) -> requests.Response:
        url = path if path.startswith("http") else f"{self.BASE_URL}{path}"
        try:
            resp = self.session.get(url, timeout=self.timeout)
        except requests.RequestException as e:
            raise RuntimeError(f"Ошибка сети при обращении к Funpay: {e}") from e
        self._check_response(resp)
        return resp

    def _post(self, path: str, data: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> requests.Response:
        url = path if path.startswith("http") else f"{self.BASE_URL}{path}"
        hdrs = {"X-Requested-With": "XMLHttpRequest", "Referer": self.BASE_URL}
        if headers:
            hdrs.update(headers)
        try:
            resp = self.session.post(url, data=data or {}, headers=hdrs, timeout=self.timeout)
        except requests.RequestException as e:
            raise RuntimeError(f"Ошибка сети при отправке запроса в Funpay: {e}") from e
        self._check_response(resp)
        return resp

    def _check_response(self, resp: requests.Response) -> None:
        low = (resp.text or "")[:2000].lower()
        if resp.status_code in (403, 503) and (
            "cloudflare" in low or "cf-browser-verification" in low or "just a moment" in low
        ):
            raise RuntimeError(
                "Funpay заблокировал запрос защитой Cloudflare; попробуйте обновить User-Agent или прокси"
            )
        if resp.status_code == 401 or "/account/login" in str(resp.url):
            raise RuntimeError("Сессия Funpay недействительна: проверьте golden_key")
        if resp.status_code >= 400:
            raise RuntimeError(f"Funpay вернул HTTP {resp.status_code}")

    def connect(self) -> dict[str, Any]:
        if not is_funpay_key_valid(self.golden_key):
            raise ValueError("Некорректный golden_key Funpay: ожидается ключ от 16 символов без пробелов")
        if self.user_agent and not is_user_agent_valid(self.user_agent):
            raise ValueError("Некорректный формат User-Agent")
        if self.proxy and not is_proxy_valid(self.proxy):
            raise ValueError("Некорректный формат прокси (ожидается ip:port или user:pass@ip:port)")

        resp = self._get("/")
        soup = BeautifulSoup(resp.text, "lxml")

        app_data_raw = ""
        body = soup.find("body")
        if body and body.has_attr("data-app-data"):
            app_data_raw = str(body["data-app-data"])
        elif soup.html and soup.html.has_attr("data-app-data"):
            app_data_raw = str(soup.html["data-app-data"])

        app_data: dict[str, Any] = {}
        if app_data_raw:
            try:
                app_data = json.loads(app_data_raw)
            except Exception:
                app_data = {}

        user_el = soup.select_one(".user-link-name")
        username = user_el.get_text(strip=True) if user_el else ""
        uid = str(app_data.get("userId") or "")
        self.csrf_token = str(app_data.get("csrf-token") or "")

        if not username and not uid:
            raise RuntimeError("Не удалось авторизоваться на Funpay: golden_key недействителен или истёк")

        self.username = username or f"fp_user_{uid}"
        self.user_id = uid
        bal_el = soup.select_one(".badge-balance")
        if bal_el:
            num_txt = re.sub(r"[^\d.,]", "", bal_el.get_text(strip=True)).replace(",", ".")
            try:
                self.balance_value = float(num_txt) if num_txt else 0.0
            except ValueError:
                self.balance_value = 0.0

        # Seed seen_order_ids from existing cached_orders + initial open orders snapshot
        cached = read_cached_orders()
        for k in cached.keys():
            if k.startswith("fp:"):
                self.seen_order_ids.add(_clean_deal_id(k[3:]))
        try:
            for d in self.list_deals("PAID"):
                self.seen_order_ids.add(_clean_deal_id(d["id"]))
        except Exception:
            pass

        self._stop_event.clear()
        self._poll_thread = threading.Thread(target=self._poll_loop, daemon=True, name="fp-live-poller")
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
                    self._log("WARN", f"[Funpay] Ошибка опроса заказов: {e}")

    def account_summary(self, paused: bool = False) -> dict[str, Any]:
        return {
            "id": self.user_id or self.username,
            "username": self.username,
            "email": "-",
            "rating": 5.0,
            "reviews_count": 0,
            "is_demo": False,
            "paused": paused,
            "platform": "funpay",
            "mode": "live",
            "balance": {
                "value": self.balance_value,
                "available": self.balance_value,
                "withdrawable": self.balance_value,
                "pending": 0.0,
                "frozen": 0.0,
            },
        }

    def list_items(self, status: str = "APPROVED") -> list[dict[str, Any]]:
        if not self.user_id:
            raise RuntimeError("Funpay не авторизован")
        resp = self._get(f"/users/{self.user_id}/")
        soup = BeautifulSoup(resp.text, "lxml")
        out: list[dict[str, Any]] = []
        for row in soup.select(".offer-list-row, a.tc-item"):
            href = str(row.get("href") or "")
            m = re.search(r"id=(\d+)", href)
            lot_id = m.group(1) if m else uuid.uuid4().hex[:8]
            title_el = row.select_one(".tc-desc-text")
            price_el = row.select_one(".tc-price")
            title = title_el.get_text(strip=True) if title_el else row.get_text(" ", strip=True)[:80]
            p_raw = re.sub(r"[^\d.]", "", price_el.get_text(strip=True)) if price_el else "0"
            try:
                price_val = float(p_raw or 0)
            except ValueError:
                price_val = 0.0
            out.append({
                "id": lot_id,
                "name": title,
                "description": "",
                "price": price_val,
                "status": "APPROVED",
                "priority": "DEFAULT",
                "views": 0,
                "category": "",
                "platform": "funpay",
            })
        if status and status not in ("ALL", "APPROVED"):
            return []
        return out

    def create_item(self, name: str, price: int | float, description: str = "", category: str = "") -> dict[str, Any]:
        raise RuntimeError(
            "Создание нового лота на живом аккаунте Funpay требует выбора игры и обязательных полей категории на сайте funpay.com"
        )

    def update_item(
        self,
        item_id: str,
        name: str | None = None,
        price: int | float | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        raise RuntimeError(
            "Изменение живого лота Funpay требует ID раздела (node_id); откройте редактирование лота на funpay.com"
        )

    def delete_item(self, item_id: str) -> dict[str, Any]:
        if not self.csrf_token:
            raise RuntimeError("Отсутствует CSRF-токен Funpay для удаления лота")
        self._post("/lots/offerSave", data={"offer_id": item_id, "deleted": "1", "csrf_token": self.csrf_token})
        return {"ok": True}

    def bump_item(self, item_id: str) -> dict[str, Any]:
        return self.bump_all()

    def bump_all(self) -> dict[str, Any]:
        if not self.user_id:
            raise RuntimeError("Funpay не авторизован")
        resp = self._get(f"/users/{self.user_id}/")
        soup = BeautifulSoup(resp.text, "lxml")
        node_ids: list[str] = []
        for link in soup.select('a[href*="/lots/"][href*="/trade"]'):
            m = re.search(r"/lots/(\d+)/trade", str(link.get("href") or ""))
            if m and m.group(1) not in node_ids:
                node_ids.append(m.group(1))
        if not node_ids:
            raise RuntimeError("На аккаунте Funpay не найдены разделы лотов для поднятия")
        bumped = 0
        for nid in node_ids[:10]:
            try:
                r = self._post("/lots/raise", data={"node_id": nid, "game_id": ""})
                if r.status_code == 200:
                    bumped += 1
            except Exception:
                pass
        if bumped == 0:
            raise RuntimeError("Funpay отклонил поднятие лотов (возможно, действует таймер ожидания)")
        return {"ok": True, "total": len(node_ids), "bumped": bumped}

    def restore_item(self, item_id: str) -> dict[str, Any]:
        raise RuntimeError("Восстановление неактивного лота Funpay в live-режиме выполняется в разделе /lots/<node>/trade")

    def restore_all(self) -> dict[str, Any]:
        return {"ok": True, "restored": 0}

    def market_check(self, item_id: str) -> dict[str, Any]:
        items = self.list_items("ALL")
        target = next((i for i in items if i["id"] == item_id), None)
        if not target:
            raise RuntimeError(f"Лот Funpay {item_id} не найден")
        return compute_market_check(target, [], "funpay")

    @staticmethod
    def _extract_node_from_soup(soup: BeautifulSoup) -> str:
        chat_link = soup.select_one('a[href*="/chat/?node="]')
        if chat_link:
            m = re.search(r"[?&]node=([^&#]+)", str(chat_link.get("href") or ""))
            if m:
                return m.group(1).strip()
        node_el = soup.select_one("[data-node]")
        if node_el and node_el.get("data-node"):
            return str(node_el.get("data-node")).strip()
        chat_el = soup.select_one(".chat[data-id], [data-chat-id]")
        if chat_el:
            val = chat_el.get("data-chat-id") or chat_el.get("data-id")
            if val:
                return str(val).strip()
        return ""

    def _resolve_chat_node_from_order_page(self, deal_id: str) -> str:
        clean_id = _clean_deal_id(deal_id)
        if not clean_id:
            return ""
        with self._lock:
            cached_node = self._deal_chat_cache.get(clean_id, "")
        if cached_node:
            return cached_node
        try:
            resp = self._get(f"/orders/{clean_id}/")
            soup = BeautifulSoup(resp.text, "lxml")
            node = self._extract_node_from_soup(soup)
            if node:
                with self._lock:
                    self._deal_chat_cache[clean_id] = node
            return node
        except Exception:
            return ""

    def _resolve_chat_node(
        self,
        chat_id: str,
        buyer: str = "",
        deal_id: str = "",
        fetch_chats: bool = True,
        fetch_order_page: bool = True,
    ) -> str:
        raw = str(chat_id or "").strip()
        if raw and not raw.startswith("fp-user:"):
            return raw

        buyer_name = raw[len("fp-user:"):].strip() if raw.startswith("fp-user:") else str(buyer or "").strip()
        buyer_key = buyer_name.lower() if buyer_name and buyer_name != "-" else ""
        clean_deal = _clean_deal_id(deal_id)

        with self._lock:
            if clean_deal and clean_deal in self._deal_chat_cache:
                return self._deal_chat_cache[clean_deal]
            if buyer_key and buyer_key in self._chat_node_cache:
                return self._chat_node_cache[buyer_key]
            if not clean_deal and buyer_key:
                clean_deal = self._buyer_last_deal.get(buyer_key, "")

        if fetch_chats and buyer_key:
            try:
                self.list_chats()
            except Exception:
                pass
            with self._lock:
                if buyer_key in self._chat_node_cache:
                    return self._chat_node_cache[buyer_key]

        if fetch_order_page and clean_deal:
            node = self._resolve_chat_node_from_order_page(clean_deal)
            if node:
                with self._lock:
                    if buyer_key:
                        self._chat_node_cache[buyer_key] = node
                return node

        return ""

    def list_deals(self, status: str = "ALL") -> list[dict[str, Any]]:
        resp = self._get("/orders/trade")
        soup = BeautifulSoup(resp.text, "lxml")
        parsed_rows: list[dict[str, Any]] = []
        needs_chat_lookup = False

        for row in soup.select(".tc-item"):
            oid_el = row.select_one(".tc-order")
            desc_el = row.select_one(".order-desc")
            user_el = row.select_one(".media-user-name")
            price_el = row.select_one(".tc-price")
            st_el = row.select_one(".tc-status")
            oid = oid_el.get_text(strip=True) if oid_el else ""
            if not oid:
                continue
            st_txt = (st_el.get_text(strip=True) if st_el else "").lower()
            if "закрыт" in st_txt or "closed" in st_txt:
                norm_st = "CONFIRMED"
            elif "возврат" in st_txt or "refund" in st_txt:
                norm_st = "ROLLED_BACK"
            else:
                norm_st = "PAID"
            if status and status != "ALL" and norm_st != status:
                continue
            p_raw = re.sub(r"[^\d.]", "", price_el.get_text(strip=True)) if price_el else "0"
            try:
                price_val = float(p_raw or 0)
            except ValueError:
                price_val = 0.0
            buyer = user_el.get_text(strip=True) if user_el else "-"
            clean_oid = _clean_deal_id(oid)

            row_node = ""
            if row.has_attr("data-node") and row.get("data-node"):
                row_node = str(row.get("data-node")).strip()
            if not row_node:
                row_node = self._extract_node_from_soup(row)
            if not row_node and buyer and buyer != "-":
                with self._lock:
                    row_node = self._deal_chat_cache.get(clean_oid, "") or self._chat_node_cache.get(buyer.lower(), "")
                if not row_node:
                    needs_chat_lookup = True

            if buyer and buyer != "-":
                with self._lock:
                    self._buyer_last_deal[buyer.lower()] = clean_oid
                    if row_node:
                        self._chat_node_cache[buyer.lower()] = row_node
                        self._deal_chat_cache[clean_oid] = row_node

            parsed_rows.append({
                "id": oid,
                "clean_id": clean_oid,
                "row_node": row_node,
                "status": norm_st,
                "buyer": buyer,
                "item_name": desc_el.get_text(" ", strip=True) if desc_el else "-",
                "price": price_val,
            })

        if needs_chat_lookup:
            try:
                self.list_chats()
            except Exception:
                pass

        deals: list[dict[str, Any]] = []
        for r in parsed_rows:
            node_id = r["row_node"]
            buyer = r["buyer"]
            if not node_id and buyer and buyer != "-":
                with self._lock:
                    node_id = self._deal_chat_cache.get(r["clean_id"], "") or self._chat_node_cache.get(buyer.lower(), "")
            if not node_id and r["status"] == "PAID":
                node_id = self._resolve_chat_node_from_order_page(r["clean_id"])
                if node_id and buyer and buyer != "-":
                    with self._lock:
                        self._chat_node_cache[buyer.lower()] = node_id
            chat_id = node_id if node_id else (f"fp-user:{buyer}" if buyer and buyer != "-" else "")
            deals.append({
                "id": r["id"],
                "chat_id": chat_id,
                "status": r["status"],
                "buyer": buyer,
                "item_name": r["item_name"],
                "price": r["price"],
                "created_at": format_iso_msk(now_msk_iso()),
                "has_problem": False,
                "platform": "funpay",
            })
        return deals

    def update_deal(self, deal_id: str, status: str) -> dict[str, Any]:
        if status == "ROLLED_BACK":
            clean = _clean_deal_id(deal_id)
            self._post("/orders/refund", data={"id": clean, "csrf_token": self.csrf_token})
            return {"ok": True}
        raise RuntimeError("На Funpay подтверждение выполнения заказа выполняет покупатель")

    def report_deal_problem(self, deal_id: str, description: str) -> dict[str, Any]:
        raise RuntimeError("Арбитраж по заказу Funpay открывается через форму поддержки на funpay.com")

    def list_chats(self) -> list[dict[str, Any]]:
        resp = self._get("/chat/")
        soup = BeautifulSoup(resp.text, "lxml")
        out: list[dict[str, Any]] = []
        for item in soup.select(".contact-item"):
            cid = str(item.get("data-id") or "").strip()
            if not cid:
                continue
            peer_el = item.select_one(".media-user-name")
            msg_el = item.select_one(".contact-item-message")
            time_el = item.select_one(".contact-item-time")
            unread = 1 if "unread" in (item.get("class") or []) else 0
            peer = peer_el.get_text(strip=True) if peer_el else cid
            if peer_el and peer:
                with self._lock:
                    self._chat_node_cache[peer.strip().lower()] = cid
            out.append({
                "id": cid,
                "peer": peer,
                "unread": unread,
                "last_text": msg_el.get_text(strip=True) if msg_el else "",
                "last_time": time_el.get_text(strip=True) if time_el else "",
                "platform": "funpay",
            })
        return out

    def get_chat_messages(self, chat_id: str) -> dict[str, Any]:
        node_id = self._resolve_chat_node(chat_id)
        if not node_id:
            buyer = chat_id[len("fp-user:"):].strip() if str(chat_id).startswith("fp-user:") else str(chat_id)
            raise RuntimeError(f"Не удалось определить ID чата Funpay для {buyer}")

        resp = self._get(f"/chat/?node={node_id}")
        soup = BeautifulSoup(resp.text, "lxml")
        msgs: list[dict[str, Any]] = []
        for m in soup.select(".chat-msg-item"):
            author_el = m.select_one(".chat-msg-author-link")
            txt_el = m.select_one(".chat-msg-text")
            time_el = m.select_one(".chat-msg-date")
            sender = author_el.get_text(strip=True) if author_el else "Система"
            msgs.append({
                "id": str(m.get("id") or uuid.uuid4().hex[:6]),
                "sender": sender,
                "is_me": sender == self.username,
                "text": txt_el.get_text(" ", strip=True) if txt_el else "",
                "images": [],
                "time": time_el.get_text(strip=True) if time_el else "",
            })
        peer_label = chat_id[len("fp-user:"):].strip() if str(chat_id).startswith("fp-user:") else node_id
        return {
            "chat_id": node_id,
            "peer": peer_label,
            "platform": "funpay",
            "fast_replies": Settings.get("fast_replies") or [],
            "messages": msgs,
        }

    def send_chat_message(self, chat_id: str, text: str) -> dict[str, Any]:
        if not self.csrf_token:
            raise RuntimeError("Отсутствует CSRF-токен Funpay")
        node_id = self._resolve_chat_node(chat_id)
        if not node_id:
            buyer = chat_id[len("fp-user:"):].strip() if str(chat_id).startswith("fp-user:") else str(chat_id)
            raise RuntimeError(f"Не удалось определить ID чата Funpay для {buyer}")

        req_payload = json.dumps({
            "action": "chat_message",
            "data": {"node": node_id, "last_message": -1, "content": text},
        })
        resp = self._post("/runner/", data={"objects": "[]", "request": req_payload, "csrf_token": self.csrf_token})
        ct = str(resp.headers.get("Content-Type") or "").lower()
        raw_txt = (resp.text or "").strip()
        if "json" in ct or raw_txt.startswith("{"):
            try:
                data = resp.json()
            except Exception as e:
                raise RuntimeError(f"Funpay вернул некорректный JSON при отправке сообщения: {e}") from e
            if isinstance(data, dict):
                top_err = data.get("error")
                resp_obj = data.get("response")
                resp_err = resp_obj.get("error") if isinstance(resp_obj, dict) else None
                resp_errs = resp_obj.get("errors") if isinstance(resp_obj, dict) else None
                msg_txt = (
                    (resp_obj.get("msg") or resp_obj.get("message") or "")
                    if isinstance(resp_obj, dict)
                    else ""
                ) or (data.get("msg") or data.get("message") or "")

                if top_err or resp_err or resp_errs:
                    detail = msg_txt or top_err or resp_err or resp_errs
                    raise RuntimeError(f"Funpay отклонил отправку сообщения: {detail}")
                if msg_txt and any(tok in str(msg_txt).lower() for tok in ("ошиб", "error", "нельзя", "запрещ", "banned")):
                    raise RuntimeError(f"Funpay отклонил отправку сообщения: {msg_txt}")
        return {"ok": True, "chat_id": node_id}

    def mark_chat_read(self, chat_id: str) -> dict[str, Any]:
        return {"ok": True}

    def list_reviews(self, rating: int | None = None) -> list[dict[str, Any]]:
        if not self.user_id:
            return []
        resp = self._get(f"/users/{self.user_id}/")
        soup = BeautifulSoup(resp.text, "lxml")
        out: list[dict[str, Any]] = []
        for rev in soup.select(".review-item"):
            txt_el = rev.select_one(".review-item-text")
            date_el = rev.select_one(".review-item-date")
            stars_el = rev.select_one(".rating")
            stars = 5
            if stars_el:
                cls = " ".join(stars_el.get("class") or [])
                m = re.search(r"rating-(\d)", cls)
                if m:
                    stars = int(m.group(1))
            if rating is not None and stars != int(rating):
                continue
            out.append({
                "id": uuid.uuid4().hex[:8],
                "rating": stars,
                "author": "Покупатель",
                "item": "-",
                "text": txt_el.get_text(" ", strip=True) if txt_el else "-",
                "date": date_el.get_text(strip=True) if date_el else "-",
                "platform": "funpay",
            })
        return out

    def get_transactions(self) -> list[dict[str, Any]]:
        return []


class FunpayAdapter(BaseMarketplaceAdapter):
    """Funpay marketplace adapter supporting Sandbox/Demo and Live golden_key sessions."""

    platform = "funpay"

    def __init__(
        self,
        warehouse: WarehouseManager | None = None,
        add_log_fn: Callable[[str, str], None] | None = None,
    ):
        super().__init__(warehouse=warehouse, add_log_fn=add_log_fn)
        self._client: FunpaySandboxClient | FunpayLiveClient | None = None
        self._lock = threading.RLock()
        self._seen_order_ids: set[str] = set()
        self._initialized_users: set[str] = set()

    def _require_client(self) -> FunpaySandboxClient | FunpayLiveClient:
        if not self._client or not self.connected:
            raise RuntimeError("Площадка Funpay не подключена")
        return self._client

    def _seed_seen_orders(self) -> None:
        cached = read_cached_orders()
        for k in cached.keys():
            if k.startswith("fp:"):
                self._seen_order_ids.add(_clean_deal_id(k[3:]))
        if isinstance(self._client, FunpaySandboxClient):
            for d in self._client.list_deals("ALL"):
                # Keep pre-seeded demo #FP-84210 deliverable if not yet delivered,
                # or mark already CONFIRMED/SENT ones as seen so they aren't auto-delivered.
                if d.get("status") != "PAID":
                    self._seen_order_ids.add(_clean_deal_id(d["id"]))

    def connect_demo(self) -> dict[str, Any]:
        with self._lock:
            self.disconnect()
            client = FunpaySandboxClient(on_event=self._on_sandbox_event)
            self._client = client
            self.connected = True
            self.mode = "demo"
            self.paused = False
            self.last_error = ""
            self._seen_order_ids.clear()
            self._seed_seen_orders()
            self.log("INFO", f"[Funpay] Демо-песочница запущена (@{client.username})")
            return {"ok": True, "account": self.account_summary()}

    def connect_live(self, creds: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            golden_key = str(creds.get("golden_key") or "").strip()
            user_agent = str(creds.get("user_agent") or "").strip()
            proxy = str(creds.get("proxy") or "").strip()

            cfg = Settings.get("config") or {}
            fp_cfg = (cfg.get("marketplaces") or {}).get("funpay") or {}
            timeout = int(fp_cfg.get("requests_timeout", 20))

            if not is_funpay_key_valid(golden_key):
                raise ValueError("Некорректный golden_key Funpay: ожидается ключ от 16 символов без пробелов")
            if user_agent and not is_user_agent_valid(user_agent):
                raise ValueError("Некорректный формат User-Agent")
            prx = normalize_proxy(proxy)
            if prx and not is_proxy_valid(prx):
                raise ValueError("Некорректный формат прокси (ожидается ip:port или user:pass@ip:port)")

            client = FunpayLiveClient(
                golden_key=golden_key,
                user_agent=user_agent,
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

            # Persist non-empty credentials to config["marketplaces"]["funpay"]
            cfg.setdefault("marketplaces", {}).setdefault("funpay", {})
            cfg["marketplaces"]["funpay"]["golden_key"] = golden_key
            cfg["marketplaces"]["funpay"]["user_agent"] = user_agent
            cfg["marketplaces"]["funpay"]["proxy"] = prx
            Settings.set("config", cfg)

            self.log("INFO", f"[Funpay] Подключен live-аккаунт @{client.username}")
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
            self.log("EVENT", f"[Funpay] ⭐ Новый отзыв ({payload.get('rating', 5)}/5) от {payload.get('author', '?')}")

    def _process_incoming_message(self, payload: dict[str, Any]) -> None:
        buyer = str(payload.get("buyer") or "?")
        text = str(payload.get("text") or "")
        chat_id = str(payload.get("chat_id") or "")
        self.metrics["messages_in"] += 1
        self.log("CHAT", f"[Funpay] {buyer}: {text[:90]}")
        if self.paused or not self._client:
            return

        cfg = Settings.get("config") or {}
        if is_blacklisted_user(buyer, cfg):
            self.log("WARN", f"[Funpay] ⛔ Сообщение от пользователя в ЧС: {buyer}")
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
            self.log("WARN", f"[Funpay] 🔔 Покупатель {buyer} вызвал продавца (!продавец)")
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
            self.log("AUTO", f"[Funpay] 💬 Ответ на команду {matched} для {buyer}")

    def _process_paid_order(self, deal: dict[str, Any]) -> None:
        raw_id = str(deal.get("id") or "")
        clean_id = _clean_deal_id(raw_id)
        if not clean_id:
            return
        cache_key = f"fp:{clean_id}"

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
            "platform": "funpay",
            "price": price,
            "net_price": round(price * 0.97, 2),
            "cost": 0.0,
            "status": status,
            "date": created_iso,
            "item_id": "",
            "item_name": item_name,
            "delivered": False,
        })
        self.log("DEAL", f"[Funpay] 💰 Новая сделка {raw_id}: {buyer} купил «{item_name}» за {price}₽")

        if self.paused or not self._client:
            return

        cfg = Settings.get("config") or {}
        if is_blacklisted_user(buyer, cfg):
            self.log("WARN", f"[Funpay] ⛔ Покупатель {buyer} в ЧС — автовыдача пропущена")
            if (cfg.get("extras") or {}).get("blacklist_block_auto", True):
                return

        fp_cfg = (cfg.get("marketplaces") or {}).get("funpay") or {}
        if not fp_cfg.get("auto_deliver", True):
            return

        is_live = isinstance(self._client, FunpayLiveClient)
        if is_live:
            resolved_chat_id = self._client._resolve_chat_node(chat_id, buyer=buyer, deal_id=clean_id)
            if not resolved_chat_id:
                self._seen_order_ids.discard(clean_id)
                self.metrics["alerts"] += 1
                self.log("ERR", f"[Funpay] Не удалось определить ID чата Funpay для {buyer} (заказ {raw_id})")
                return
            chat_id = resolved_chat_id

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
                        self.log("ERR", f"[Funpay] Ошибка отправки автовыдачи в чат {chat_id}: {e}")
                elif is_live:
                    self.warehouse.rollback_allocation(wh_res.get("record"))
                    self._seen_order_ids.discard(clean_id)
                    self.metrics["alerts"] += 1
                    self.log("ERR", f"[Funpay] Отсутствует ID чата Funpay для отправки автовыдачи (заказ {raw_id})")
                if sent_ok or (not chat_id and not is_live):
                    update_cached_order_fields(cache_key, {
                        "cost": float(wh_res.get("cost") or 0.0),
                        "delivered": True,
                    })
                    self.metrics["auto_deliveries"] += 1
                    self.log(
                        "AUTO",
                        f"[Funpay] 🏭 Склад [{wh_res['shelf_name']}] → {buyer}: выдано {wh_res['qty']} шт. (остаток: {wh_res['remaining']})",
                    )
                    if wh_res.get("partial"):
                        self.metrics["alerts"] += 1
                        self.log("WARN", f"[Funpay] ⚠️ Неполная выдача: требовалось {wh_res['requested_qty']} шт., выдано {wh_res['qty']} шт.")
                    if wh_res.get("low_stock"):
                        self.metrics["alerts"] += 1
                        self.log("WARN", f"[Funpay] ⚠️ Мало остатков на полке «{wh_res['shelf_name']}»: {wh_res['remaining']} шт.")
            else:
                self.metrics["alerts"] += 1
                self.log("WARN", f"[Funpay] 📦 Полка «{wh_res['shelf_name']}» пуста — выдача для «{item_name}» не выполнена!")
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
                        self.log("WARN", f"[Funpay] 📦 Нет остатков автовыдачи для «{item_name}»!")
                        break
                    good = goods[0]
                    try:
                        if chat_id:
                            self.send_chat_message(chat_id, good)
                        elif is_live:
                            raise RuntimeError("Отсутствует ID чата Funpay для отправки автовыдачи")
                        auto_deliveries[idx]["goods"].pop(0)
                        Settings.set("auto_deliveries", auto_deliveries)
                        update_cached_order_fields(cache_key, {"delivered": True})
                        self.metrics["auto_deliveries"] += 1
                        self.log("AUTO", f"[Funpay] 🚀 Автовыдача для {buyer}: «{good[:40]}»")
                    except Exception as e:
                        self._seen_order_ids.discard(clean_id)
                        self.metrics["alerts"] += 1
                        self.log("ERR", f"[Funpay] Ошибка автовыдачи: {e}")
                else:
                    msg_lines = ad.get("message") or []
                    text_out = "\n".join(msg_lines) if isinstance(msg_lines, list) else str(msg_lines)
                    if text_out:
                        try:
                            if chat_id:
                                self.send_chat_message(chat_id, text_out)
                            elif is_live:
                                raise RuntimeError("Отсутствует ID чата Funpay для отправки автовыдачи")
                            update_cached_order_fields(cache_key, {"delivered": True})
                            self.metrics["auto_deliveries"] += 1
                            self.log("AUTO", f"[Funpay] 🚀 Отправлена автовыдача покупателю {buyer}")
                        except Exception as e:
                            self._seen_order_ids.discard(clean_id)
                            self.metrics["alerts"] += 1
                            self.log("ERR", f"[Funpay] Ошибка автовыдачи: {e}")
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
        self.log("INFO", f"[Funpay] 🛍️ Создан лот «{name.strip()}» за {price}₽")
        return {"ok": True, "id": res.get("id", ""), "platform": self.platform}

    def update_item(
        self,
        item_id: str,
        name: str | None = None,
        price: int | float | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        self._require_client().update_item(item_id, name=name, price=price, description=description)
        self.log("INFO", f"[Funpay] ✏️ Обновлён лот {item_id}")
        return {"ok": True, "platform": self.platform}

    def delete_item(self, item_id: str) -> dict[str, Any]:
        self._require_client().delete_item(item_id)
        self.log("WARN", f"[Funpay] 🗑️ Удалён лот {item_id}")
        return {"ok": True, "platform": self.platform}

    def bump_item(self, item_id: str) -> dict[str, Any]:
        res = self._require_client().bump_item(item_id)
        self.metrics["bumps"] += 1
        self.log("AUTO", f"[Funpay] ⬆️ Поднят лот {item_id}")
        return {**res, "platform": self.platform}

    def bump_all(self) -> dict[str, Any]:
        res = self._require_client().bump_all()
        self.metrics["bumps"] += int(res.get("bumped") or 0)
        self.log("AUTO", f"[Funpay] ⬆️ Поднято лотов: {res.get('bumped', 0)}")
        return {**res, "platform": self.platform}

    def restore_item(self, item_id: str) -> dict[str, Any]:
        res = self._require_client().restore_item(item_id)
        self.metrics["restores"] += 1
        self.log("AUTO", f"[Funpay] ♻️ Восстановлен лот {item_id}")
        return {**res, "platform": self.platform}

    def restore_all(self) -> dict[str, Any]:
        res = self._require_client().restore_all()
        self.metrics["restores"] += int(res.get("restored") or 0)
        self.log("AUTO", f"[Funpay] ♻️ Восстановлено лотов: {res.get('restored', 0)}")
        return {**res, "platform": self.platform}

    def market_check(self, item_id: str) -> dict[str, Any]:
        return self._require_client().market_check(item_id)

    def list_deals(self, status: str = "ALL") -> list[dict[str, Any]]:
        return self._require_client().list_deals(status)

    def update_deal(self, deal_id: str, status: str) -> dict[str, Any]:
        res = self._require_client().update_deal(deal_id, status)
        update_cached_order_fields(f"fp:{_clean_deal_id(deal_id)}", {"status": status})
        self.log("DEAL", f"[Funpay] Сделка {deal_id} → {status}")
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
        self.log("WARN", f"[Funpay] Отправлена жалоба по сделке {deal_id}")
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
            raise RuntimeError("Отправка изображений в чат Funpay через API не поддерживается")
        clean = (text or "").strip()
        if not clean:
            raise ValueError("Текст сообщения не может быть пустым")
        res = self._require_client().send_chat_message(chat_id, clean)
        self.metrics["messages_out"] += 1
        self.log("CHAT", f"[Funpay] Я → чат {chat_id}: {clean[:60]}")
        return {**res, "platform": self.platform}

    def mark_chat_read(self, chat_id: str) -> dict[str, Any]:
        return self._require_client().mark_chat_read(chat_id)

    def list_reviews(self, rating: int | None = None) -> list[dict[str, Any]]:
        return self._require_client().list_reviews(rating)

    def get_transactions(self) -> list[dict[str, Any]]:
        return self._require_client().get_transactions()

    def simulate_event(self, kind: str = "random") -> dict[str, Any]:
        client = self._require_client()
        if not isinstance(client, FunpaySandboxClient):
            raise RuntimeError("Симуляция доступна только в Демо-режиме Funpay")
        return client.simulate_event(kind)
