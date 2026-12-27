from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Callable

import pytz

from engine.config import Settings
from engine.warehouse import WarehouseManager

PLATFORMS: tuple[str, ...] = ("playerok", "funpay", "ggsel")


@dataclass
class MarketplaceCapabilities:
    lots: bool = True
    create_lot_live: bool = False
    deals: bool = True
    auto_delivery: bool = True
    chats: bool = True
    chat_images: bool = False
    reviews: bool = True
    bump: bool = False
    restore: bool = True
    market_check: bool = True
    withdraw: bool = False

    def to_dict(self) -> dict[str, bool]:
        return asdict(self)


PLATFORM_META: dict[str, dict[str, Any]] = {
    "playerok": {
        "id": "playerok",
        "name": "Playerok",
        "badge_color": "#6366f1",
        "auth_fields": ["cookies", "user_agent", "proxy"],
        "auth_hint": "Cookie-строка (token=...) или JSON из Cookie-Editor",
        "capabilities": MarketplaceCapabilities(
            lots=True,
            create_lot_live=False,
            deals=True,
            auto_delivery=True,
            chats=True,
            chat_images=True,
            reviews=True,
            bump=True,
            restore=True,
            market_check=True,
            withdraw=True,
        ).to_dict(),
    },
    "funpay": {
        "id": "funpay",
        "name": "Funpay",
        "badge_color": "#3b82f6",
        "auth_fields": ["golden_key", "user_agent", "proxy"],
        "auth_hint": "Cookie golden_key из браузера (funpay.com)",
        "capabilities": MarketplaceCapabilities(
            lots=True,
            create_lot_live=False,
            deals=True,
            auto_delivery=True,
            chats=True,
            chat_images=False,
            reviews=True,
            bump=True,
            restore=True,
            market_check=True,
            withdraw=False,
        ).to_dict(),
    },
    "ggsel": {
        "id": "ggsel",
        "name": "GGSEL",
        "badge_color": "#10b981",
        "auth_fields": ["seller_id", "api_key", "proxy"],
        "auth_hint": "Seller ID и API Key из личного кабинета Digiseller / GGSEL",
        "capabilities": MarketplaceCapabilities(
            lots=True,
            create_lot_live=False,
            deals=True,
            auto_delivery=True,
            chats=True,
            chat_images=False,
            reviews=True,
            bump=False,
            restore=True,
            market_check=True,
            withdraw=False,
        ).to_dict(),
    },
}


def now_msk_iso() -> str:
    return datetime.now(pytz.timezone("Europe/Moscow")).isoformat()


def iso_ago_utc(minutes: int = 0) -> str:
    from datetime import timedelta

    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")


def is_blacklisted_user(username: str, cfg: dict | None = None) -> bool:
    cfg = cfg or (Settings.get("config") or {})
    extras = cfg.get("extras") or {}
    bl = [str(u).strip().lower().lstrip("@") for u in (extras.get("blacklist") or []) if str(u).strip()]
    return (username or "").strip().lower().lstrip("@") in bl


def compute_market_check(
    my_item: dict[str, Any],
    competitors: list[dict[str, Any]],
    platform: str,
) -> dict[str, Any]:
    my_price = float(my_item.get("price") or 0)
    clean_comp = [c for c in competitors if float(c.get("price") or 0) > 0]
    prices = sorted(float(c["price"]) for c in clean_comp)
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
        "item": {
            "id": my_item.get("id", ""),
            "name": my_item.get("name", ""),
            "price": my_price,
        },
        "min_price": min_p,
        "avg_price": avg_p,
        "median_price": med_p,
        "recommended_price": rec_p,
        "position_estimate": cheaper_count + 1,
        "total_checked": len(clean_comp),
        "competitors": sorted(clean_comp, key=lambda x: float(x.get("price") or 0))[:8],
        "platform": platform,
    }


class BaseMarketplaceAdapter(ABC):
    """Unified marketplace adapter contract for Playerok, Funpay, and GGSEL."""

    platform: str = ""

    def __init__(
        self,
        warehouse: WarehouseManager | None = None,
        add_log_fn: Callable[[str, str], None] | None = None,
    ):
        self.warehouse = warehouse if warehouse is not None else WarehouseManager()
        self._add_log_fn = add_log_fn
        self.mode: str = "off"  # "off" | "demo" | "live"
        self.connected: bool = False
        self.paused: bool = False
        self.last_error: str = ""
        self.metrics: dict[str, int] = {
            "messages_in": 0,
            "messages_out": 0,
            "deals_new": 0,
            "auto_deliveries": 0,
            "bumps": 0,
            "restores": 0,
            "seller_calls": 0,
            "alerts": 0,
        }

    def log(self, level: str, message: str) -> None:
        if self._add_log_fn:
            try:
                self._add_log_fn(level, message)
            except Exception:
                pass

    @property
    def meta(self) -> dict[str, Any]:
        return PLATFORM_META[self.platform]

    @property
    def capabilities(self) -> dict[str, bool]:
        return dict(self.meta["capabilities"])

    def status(self) -> dict[str, Any]:
        return {
            "id": self.platform,
            "name": self.meta["name"],
            "badge_color": self.meta["badge_color"],
            "auth_fields": list(self.meta["auth_fields"]),
            "auth_hint": self.meta["auth_hint"],
            "mode": self.mode,
            "connected": self.connected,
            "paused": self.paused,
            "capabilities": self.capabilities,
            "account": self.account_summary() if self.connected else None,
            "error": self.last_error,
        }

    def toggle_pause(self) -> bool:
        self.paused = not self.paused
        state = "приостановлена" if self.paused else "возобновлена"
        self.log("WARN" if self.paused else "INFO", f"[{self.meta['name']}] Автоматизация {state}")
        return self.paused

    @abstractmethod
    def connect_demo(self) -> dict[str, Any]: ...

    @abstractmethod
    def connect_live(self, creds: dict[str, Any]) -> dict[str, Any]: ...

    @abstractmethod
    def disconnect(self) -> None: ...

    @abstractmethod
    def account_summary(self) -> dict[str, Any] | None: ...

    @abstractmethod
    def list_items(self, status: str = "APPROVED") -> list[dict[str, Any]]: ...

    @abstractmethod
    def create_item(
        self,
        name: str,
        price: int | float,
        description: str = "",
        category: str = "",
    ) -> dict[str, Any]: ...

    @abstractmethod
    def update_item(
        self,
        item_id: str,
        name: str | None = None,
        price: int | float | None = None,
        description: str | None = None,
    ) -> dict[str, Any]: ...

    @abstractmethod
    def delete_item(self, item_id: str) -> dict[str, Any]: ...

    @abstractmethod
    def bump_item(self, item_id: str) -> dict[str, Any]: ...

    @abstractmethod
    def bump_all(self) -> dict[str, Any]: ...

    @abstractmethod
    def restore_item(self, item_id: str) -> dict[str, Any]: ...

    @abstractmethod
    def restore_all(self) -> dict[str, Any]: ...

    @abstractmethod
    def market_check(self, item_id: str) -> dict[str, Any]: ...

    @abstractmethod
    def list_deals(self, status: str = "ALL") -> list[dict[str, Any]]: ...

    @abstractmethod
    def update_deal(self, deal_id: str, status: str) -> dict[str, Any]: ...

    @abstractmethod
    def report_deal_problem(
        self,
        deal_id: str,
        description: str,
        template_id: str | None = None,
    ) -> dict[str, Any]: ...

    def get_problem_templates(self) -> list[dict[str, Any]]:
        return []

    @abstractmethod
    def list_chats(self) -> list[dict[str, Any]]: ...

    @abstractmethod
    def get_chat_messages(self, chat_id: str) -> dict[str, Any]: ...

    @abstractmethod
    def send_chat_message(
        self,
        chat_id: str,
        text: str,
        image_base64: str = "",
        filename: str = "image.png",
    ) -> dict[str, Any]: ...

    @abstractmethod
    def mark_chat_read(self, chat_id: str) -> dict[str, Any]: ...

    @abstractmethod
    def list_reviews(self, rating: int | None = None) -> list[dict[str, Any]]: ...

    @abstractmethod
    def get_transactions(self) -> list[dict[str, Any]]: ...

    @abstractmethod
    def simulate_event(self, kind: str = "random") -> dict[str, Any]: ...
