from __future__ import annotations

import threading
from collections import deque
from datetime import datetime
from typing import Any, Callable

from engine.config import Settings
from engine.utils import get_stats, read_cached_orders
from engine.warehouse import WarehouseManager
from marketplaces.base import PLATFORMS, BaseMarketplaceAdapter
from marketplaces.funpay_adapter import FunpayAdapter
from marketplaces.ggsel_adapter import GgselAdapter
from marketplaces.playerok_adapter import PlayerokAdapter


class MarketplaceManager:
    """Coordinates Playerok, Funpay, and GGSEL adapters with unified warehouse & stats."""

    def __init__(
        self,
        warehouse: WarehouseManager | None = None,
        add_log_fn: Callable[[str, str], None] | None = None,
    ):
        self._lock = threading.RLock()
        self.warehouse = warehouse if warehouse is not None else WarehouseManager()
        self._ext_add_log_fn = add_log_fn
        self._logs: deque[dict[str, str]] = deque(maxlen=400)

        self.adapters: dict[str, BaseMarketplaceAdapter] = {
            "playerok": PlayerokAdapter(warehouse=self.warehouse, add_log_fn=self.add_log),
            "funpay": FunpayAdapter(warehouse=self.warehouse, add_log_fn=self.add_log),
            "ggsel": GgselAdapter(warehouse=self.warehouse, add_log_fn=self.add_log),
        }

        cfg = Settings.get("config") or {}
        saved_active = str(((cfg.get("marketplaces") or {}).get("active")) or "playerok").strip().lower()
        self.active_platform: str = saved_active if saved_active in PLATFORMS else "playerok"

    def add_log(self, level: str, message: str) -> None:
        entry = {
            "time": datetime.now().strftime("%H:%M:%S"),
            "level": level,
            "message": message,
        }
        with self._lock:
            self._logs.append(entry)
        if self._ext_add_log_fn:
            try:
                self._ext_add_log_fn(level, message)
            except Exception:
                pass

    def get_recent_logs(self, limit: int = 80) -> list[dict[str, str]]:
        with self._lock:
            combined = list(self._logs)
        pl_eng = self.playerok_engine
        if pl_eng is not None:
            for item in pl_eng.get_recent_logs(limit=limit):
                combined.append({
                    "time": item.timestamp,
                    "level": item.level,
                    "message": item.message,
                })
        combined.sort(key=lambda x: x.get("time", ""))
        return list(reversed(combined[-limit:]))

    @property
    def playerok_engine(self):
        pl = self.adapters.get("playerok")
        if isinstance(pl, PlayerokAdapter):
            return pl.engine
        return None

    def get_adapter(self, platform: str | None = None) -> BaseMarketplaceAdapter:
        key = (platform or self.active_platform or "playerok").strip().lower()
        if key not in PLATFORMS:
            raise ValueError(f"Неизвестная площадка: {key}")
        return self.adapters[key]

    def any_connected(self) -> bool:
        return any(ad.connected for ad in self.adapters.values())

    def is_platform_connected(self, platform: str) -> bool:
        key = (platform or "").strip().lower()
        ad = self.adapters.get(key)
        return bool(ad and ad.connected)

    def select_platform(self, platform: str) -> str:
        key = (platform or "").strip().lower()
        if key not in PLATFORMS:
            raise ValueError(f"Неизвестная площадка: {platform}")
        with self._lock:
            self.active_platform = key
            cfg = Settings.get("config") or {}
            cfg.setdefault("marketplaces", {})["active"] = key
            Settings.set("config", cfg)
            return key

    def connect_platform(
        self,
        platform: str,
        mode: str = "demo",
        creds: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        adapter = self.get_adapter(platform)
        m = (mode or "demo").strip().lower()
        if m == "demo":
            res = adapter.connect_demo()
        elif m == "live":
            res = adapter.connect_live(creds or {})
        else:
            raise ValueError(f"Неизвестный режим подключения: {mode}")
        return {
            "ok": True,
            "platform": adapter.platform,
            "mode": adapter.mode,
            "account": res.get("account"),
            "marketplaces": self.list_statuses(),
        }

    def connect_all_demo(self) -> dict[str, Any]:
        with self._lock:
            results: dict[str, Any] = {}
            for p in PLATFORMS:
                results[p] = self.adapters[p].connect_demo()
            return {
                "ok": True,
                "active_platform": self.active_platform,
                "accounts": {p: results[p].get("account") for p in PLATFORMS},
                "marketplaces": self.list_statuses(),
            }

    def disconnect_platform(self, platform: str) -> dict[str, Any]:
        adapter = self.get_adapter(platform)
        adapter.disconnect()
        return {"ok": True, "platform": adapter.platform, "marketplaces": self.list_statuses()}

    def disconnect_all(self) -> None:
        with self._lock:
            for adapter in self.adapters.values():
                try:
                    adapter.disconnect()
                except Exception:
                    pass

    def list_statuses(self) -> list[dict[str, Any]]:
        return [self.adapters[p].status() for p in PLATFORMS]

    def unified_overview(self) -> dict[str, Any]:
        """Aggregated balance, activity, and status across Playerok, Funpay, and GGSEL."""
        cached = read_cached_orders()
        wh = self.warehouse.snapshot()
        total_balance = 0.0
        total_available = 0.0
        connected_count = 0
        platforms_list: list[dict[str, Any]] = []

        for p in PLATFORMS:
            ad = self.adapters[p]
            acc = ad.account_summary() if ad.connected else None
            bal = (acc or {}).get("balance") or {}
            val = float(bal.get("value") or 0.0)
            avail = float(bal.get("available") or 0.0)
            if ad.connected:
                connected_count += 1
                total_balance += val
                total_available += avail
            src_m = ad.engine.metrics if isinstance(ad, PlayerokAdapter) and ad.engine else ad.metrics
            p_stats = get_stats(cached, platform=p).get("all") or {}
            platforms_list.append({
                "id": p,
                "name": ad.meta["name"],
                "connected": ad.connected,
                "mode": ad.mode,
                "active": p == self.active_platform,
                "username": (acc or {}).get("username") or "",
                "balance": round(val, 2),
                "available": round(avail, 2),
                "deals_new": int(src_m.get("deals_new", 0)),
                "auto_deliveries": int(src_m.get("auto_deliveries", 0)),
                "net_profit": float(p_stats.get("net_profit", 0.0)),
            })

        return {
            "total_balance": round(total_balance, 2),
            "total_available": round(total_available, 2),
            "connected_count": connected_count,
            "total_platforms": len(PLATFORMS),
            "total_stock": int(wh.get("total_stock", 0)),
            "total_issued": int(wh.get("total_issued", 0)),
            "platforms": platforms_list,
        }

    def _merged_metrics(self, platform: str | None = None) -> dict[str, int]:
        keys = (
            "messages_in",
            "messages_out",
            "deals_new",
            "auto_deliveries",
            "bumps",
            "restores",
            "seller_calls",
            "alerts",
        )
        out = {k: 0 for k in keys}
        targets = (
            [self.get_adapter(platform)]
            if platform and platform != "all"
            else list(self.adapters.values())
        )
        for ad in targets:
            if not ad.connected:
                continue
            src = ad.engine.metrics if isinstance(ad, PlayerokAdapter) and ad.engine else ad.metrics
            for k in keys:
                out[k] += int(src.get(k, 0))
        return out

    def aggregated_dashboard(self, platform: str | None = None) -> dict[str, Any]:
        target_platform = (platform or self.active_platform or "playerok").strip().lower()
        if target_platform != "all" and target_platform not in PLATFORMS:
            target_platform = self.active_platform

        active_ad = self.get_adapter(self.active_platform)
        if target_platform != "all" and target_platform in PLATFORMS:
            focus_ad = self.get_adapter(target_platform)
        else:
            focus_ad = active_ad

        if not focus_ad.connected:
            # Fall back to first connected adapter for account card if focus isn't connected yet
            connected_ad = next((self.adapters[p] for p in PLATFORMS if self.adapters[p].connected), None)
        else:
            connected_ad = focus_ad

        cached = read_cached_orders()
        stats = get_stats(cached, platform="all" if target_platform == "all" else target_platform)
        per_platform_stats = {p: get_stats(cached, platform=p) for p in PLATFORMS}
        wh = self.warehouse.snapshot()

        cfg = Settings.get("config") or {}
        pl_cfg = cfg.get("playerok") or {}
        mp_cfg = cfg.get("marketplaces") or {}

        return {
            "active_platform": self.active_platform,
            "platform": target_platform,
            "marketplaces": self.list_statuses(),
            "overview": self.unified_overview(),
            "account": connected_ad.account_summary() if connected_ad else None,
            "listener_error": (
                connected_ad.engine.listener_error
                if isinstance(connected_ad, PlayerokAdapter) and connected_ad.engine
                else (connected_ad.last_error if connected_ad else "")
            ),
            "metrics": self._merged_metrics(platform="all" if target_platform == "all" else target_platform),
            "stats": stats,
            "per_platform_stats": per_platform_stats,
            "warehouse_summary": {
                "total_stock": wh["total_stock"],
                "total_issued": wh["total_issued"],
                "low_alerts": wh["low_alerts"],
            },
            "ui": cfg.get("ui", {}),
            "automation": {
                "auto_deliveries_count": len(Settings.get("auto_deliveries") or []),
                "auto_bump": bool((pl_cfg.get("auto_bump_items") or {}).get("enabled", False)),
                "auto_restore_sold": bool((pl_cfg.get("auto_restore_items") or {}).get("sold", True)),
                "auto_restore_expired": bool((pl_cfg.get("auto_restore_items") or {}).get("expired", False)),
                "auto_complete": bool((pl_cfg.get("auto_complete_deals") or {}).get("enabled", False)),
                "auto_withdrawal": bool((pl_cfg.get("auto_withdrawal") or {}).get("enabled", False)),
                "watermark": bool((pl_cfg.get("watermark") or {}).get("enabled", True)),
                "funpay_auto_deliver": bool((mp_cfg.get("funpay") or {}).get("auto_deliver", True)),
                "ggsel_auto_deliver": bool((mp_cfg.get("ggsel") or {}).get("auto_deliver", True)),
            },
            "logs": self.get_recent_logs(limit=80),
        }
