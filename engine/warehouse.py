from __future__ import annotations

import os
import re
import threading
import uuid
from datetime import datetime
from typing import Any

from engine.config import Data

_KEY_PAT = re.compile(r"^[A-Za-z0-9]{4,6}(?:-[A-Za-z0-9]{4,6}){2,5}$")
_LINK_PAT = re.compile(r"^(?:https?://|discord\.(?:gift|gg)/|t\.me/)", re.IGNORECASE)
_CODE_PAT = re.compile(r"^[A-Za-z0-9_-]{8,48}$")
_QTY_PAT = re.compile(r"(?:^|\s)(?:[xх]\s*(\d{1,2})|(\d{1,2})\s*(?:шт\.?|штук|ключ(?:а|ей)?|акк(?:а|ов)?|код(?:а|ов)?))(?:\s|$|[.,!])", re.IGNORECASE)

DEFAULT_SHELVES = [
    {
        "id": "shelf-keys",
        "name": "Ключи активации",
        "kind": "keys",
        "match_phrases": ["ключ", "key", "steam random"],
        "default_qty": 1,
        "unit_cost": 0.0,
        "delivery_template": "",
        "low_stock_threshold": 3,
        "stop_restore_on_empty": True,
        "out_of_stock_message": "",
        "items": [],
    },
    {
        "id": "shelf-accounts",
        "name": "Аккаунты",
        "kind": "accounts",
        "match_phrases": ["аккаунт", "account", "brawl"],
        "default_qty": 1,
        "unit_cost": 0.0,
        "delivery_template": "",
        "low_stock_threshold": 3,
        "stop_restore_on_empty": True,
        "out_of_stock_message": "",
        "items": [],
    },
    {
        "id": "shelf-links",
        "name": "Гифты и ссылки",
        "kind": "links",
        "match_phrases": ["gift", "гифт", "ссылка", "nitro"],
        "default_qty": 1,
        "unit_cost": 0.0,
        "delivery_template": "",
        "low_stock_threshold": 3,
        "stop_restore_on_empty": True,
        "out_of_stock_message": "",
        "items": [],
    },
    {
        "id": "shelf-codes",
        "name": "Коды и промо",
        "kind": "codes",
        "match_phrases": ["robux", "код", "промокод", "promo"],
        "default_qty": 1,
        "unit_cost": 0.0,
        "delivery_template": "",
        "low_stock_threshold": 3,
        "stop_restore_on_empty": True,
        "out_of_stock_message": "",
        "items": [],
    },
]


def classify_line(line: str) -> str:
    """Detects item payload type automatically from raw text line."""
    s = line.strip()
    if _LINK_PAT.match(s):
        return "links"
    if _KEY_PAT.match(s):
        return "keys"
    if not s.lower().startswith(("http://", "https://")) and any(sep in s for sep in (":", "|", ";")):
        for sep in (":", "|", ";"):
            if sep in s:
                left, right = s.split(sep, 1)
                if left.strip() and right.strip():
                    return "accounts"
    if _CODE_PAT.match(s):
        return "codes"
    return "unsorted"


def detect_order_qty(item_name: str, default_qty: int = 1) -> int:
    m = _QTY_PAT.search(item_name or "")
    if m:
        raw = m.group(1) or m.group(2)
        if raw:
            return max(1, min(50, int(raw)))
    return max(1, min(50, int(default_qty or 1)))


class WarehouseManager:
    """Thread-safe smart inventory manager with auto-sorting, deduplication, and issuance log."""

    def __init__(self):
        self._lock = threading.RLock()

    def _load(self) -> dict[str, Any]:
        wh = Data.get("warehouse")
        if not isinstance(wh, dict) or "shelves" not in wh:
            wh = {
                "shelves": [dict(s, items=list(s["items"]), match_phrases=list(s["match_phrases"])) for s in DEFAULT_SHELVES],
                "issued": [],
            }
            Data.set("warehouse", wh)
        wh.setdefault("shelves", [])
        wh.setdefault("issued", [])
        return wh

    def _save(self, wh: dict[str, Any]) -> None:
        Data.set("warehouse", wh)

    def snapshot(self, search: str = "") -> dict[str, Any]:
        with self._lock:
            wh = self._load()
            shelves_out = []
            low_alerts = []
            total_stock = 0
            for sh in wh["shelves"]:
                cnt = len(sh.get("items") or [])
                total_stock += cnt
                thr = int(sh.get("low_stock_threshold", 3))
                if cnt <= thr:
                    low_alerts.append({"shelf_id": sh["id"], "name": sh["name"], "count": cnt})
                shelves_out.append({
                    **sh,
                    "count": cnt,
                    "preview": (sh.get("items") or [])[:25],
                })
            issued = list(wh.get("issued") or [])
            if search.strip():
                q = search.strip().lower()
                issued = [
                    r for r in issued
                    if q in (r.get("buyer") or "").lower()
                    or q in (r.get("deal_id") or "").lower()
                    or q in (r.get("item_name") or "").lower()
                    or q in (r.get("payload") or "").lower()
                    or q in (r.get("shelf_name") or "").lower()
                ]
            return {
                "shelves": shelves_out,
                "issued": issued[:150],
                "total_stock": total_stock,
                "total_issued": len(wh.get("issued") or []),
                "low_alerts": low_alerts,
            }

    def upsert_shelf(
        self,
        shelf_id: str | None,
        name: str,
        kind: str,
        match_phrases: list[str],
        default_qty: int = 1,
        low_stock_threshold: int = 3,
        stop_restore_on_empty: bool = True,
        out_of_stock_message: str = "",
        unit_cost: float = 0.0,
        delivery_template: str = "",
    ) -> dict:
        with self._lock:
            wh = self._load()
            clean_phrases = [p.strip() for p in match_phrases if p.strip()]
            if shelf_id:
                existing = next((s for s in wh["shelves"] if s["id"] == shelf_id), None)
                if existing:
                    existing["name"] = name.strip() or existing["name"]
                    existing["kind"] = kind or existing.get("kind", "keys")
                    existing["match_phrases"] = clean_phrases
                    existing["default_qty"] = max(1, int(default_qty or 1))
                    existing["unit_cost"] = max(0.0, float(unit_cost or 0.0))
                    existing["delivery_template"] = (delivery_template or "").strip()
                    existing["low_stock_threshold"] = max(0, int(low_stock_threshold or 0))
                    existing["stop_restore_on_empty"] = bool(stop_restore_on_empty)
                    existing["out_of_stock_message"] = out_of_stock_message.strip()
                    self._save(wh)
                    return existing

            new_shelf = {
                "id": f"shelf-{uuid.uuid4().hex[:6]}",
                "name": name.strip() or "Новая полка",
                "kind": kind or "keys",
                "match_phrases": clean_phrases,
                "default_qty": max(1, int(default_qty or 1)),
                "unit_cost": max(0.0, float(unit_cost or 0.0)),
                "delivery_template": (delivery_template or "").strip(),
                "low_stock_threshold": max(0, int(low_stock_threshold or 0)),
                "stop_restore_on_empty": bool(stop_restore_on_empty),
                "out_of_stock_message": out_of_stock_message.strip(),
                "items": [],
            }
            wh["shelves"].append(new_shelf)
            self._save(wh)
            return new_shelf

    def delete_shelf(self, shelf_id: str) -> None:
        with self._lock:
            wh = self._load()
            wh["shelves"] = [s for s in wh["shelves"] if s["id"] != shelf_id]
            self._save(wh)

    def clear_shelf_items(self, shelf_id: str) -> None:
        with self._lock:
            wh = self._load()
            sh = next((s for s in wh["shelves"] if s["id"] == shelf_id), None)
            if sh:
                sh["items"] = []
                self._save(wh)

    def remove_shelf_item(self, shelf_id: str, index: int) -> None:
        with self._lock:
            wh = self._load()
            sh = next((s for s in wh["shelves"] if s["id"] == shelf_id), None)
            if sh and 0 <= index < len(sh.get("items") or []):
                sh["items"].pop(index)
                self._save(wh)

    def ingest_bulk(self, raw_text: str, target_shelf_id: str = "AUTO") -> dict[str, Any]:
        """Auto-sorts and deduplicates bulk keys/accounts/links into matching shelves."""
        with self._lock:
            wh = self._load()
            known_values: set[str] = set()
            for sh in wh["shelves"]:
                for val in sh.get("items") or []:
                    known_values.add(val.strip())
            for rec in wh.get("issued") or []:
                for line in str(rec.get("payload") or "").splitlines():
                    if line.strip():
                        known_values.add(line.strip())

            active_override_id: str | None = None if target_shelf_id == "AUTO" else target_shelf_id
            added_by_shelf: dict[str, int] = {}
            added = 0
            duplicates = 0

            for raw_line in (raw_text or "").splitlines():
                line = raw_line.strip()
                if not line:
                    continue

                # Inline tag switch: [Shelf Name] or #keyword (only when target is AUTO)
                if target_shelf_id == "AUTO":
                    if (line.startswith("[") and line.endswith("]") and len(line) > 2) or (line.startswith("#") and " " not in line and len(line) > 1):
                        raw_tag = line.strip("[]#").strip()
                        tag = raw_tag.lower()
                        if tag in ("auto", "авто"):
                            active_override_id = None
                            continue
                        matched_sh = next(
                            (
                                s for s in wh["shelves"]
                                if tag in s["name"].lower() or any(tag in p.lower() for p in (s.get("match_phrases") or []))
                            ),
                            None,
                        )
                        if matched_sh:
                            active_override_id = matched_sh["id"]
                        else:
                            created_sh = {
                                "id": f"shelf-{uuid.uuid4().hex[:6]}",
                                "name": raw_tag,
                                "kind": "custom",
                                "match_phrases": [tag],
                                "default_qty": 1,
                                "low_stock_threshold": 3,
                                "stop_restore_on_empty": True,
                                "out_of_stock_message": "",
                                "items": [],
                            }
                            wh["shelves"].append(created_sh)
                            active_override_id = created_sh["id"]
                        continue

                if line in known_values:
                    duplicates += 1
                    continue

                target = None
                if active_override_id:
                    target = next((s for s in wh["shelves"] if s["id"] == active_override_id), None)
                if target is None:
                    kind = classify_line(line)
                    target = next((s for s in wh["shelves"] if s.get("kind") == kind), None)
                    if target is None:
                        shelf_title = "Неразобранное" if kind == "unsorted" else f"Полка ({kind})"
                        new_sh = {
                            "id": f"shelf-{uuid.uuid4().hex[:6]}",
                            "name": shelf_title,
                            "kind": kind,
                            "match_phrases": [],
                            "default_qty": 1,
                            "low_stock_threshold": 3,
                            "stop_restore_on_empty": True,
                            "out_of_stock_message": "",
                            "items": [],
                        }
                        wh["shelves"].append(new_sh)
                        target = new_sh

                target.setdefault("items", []).append(line)
                known_values.add(line)
                added += 1
                added_by_shelf[target["name"]] = added_by_shelf.get(target["name"], 0) + 1

            self._save(wh)
            return {
                "added": added,
                "duplicates_skipped": duplicates,
                "by_shelf": added_by_shelf,
            }

    def find_matching_shelf(self, item_name: str, wh: dict | None = None) -> dict | None:
        wh = wh or self._load()
        low = (item_name or "").lower()
        default_ids = {"shelf-keys", "shelf-accounts", "shelf-links", "shelf-codes"}
        scored: list[tuple[tuple[int, int, int], dict]] = []
        for sh in wh["shelves"]:
            matched_lens = [
                len(p) for p in (sh.get("match_phrases") or [])
                if p.lower() in low or low == p.lower()
            ]
            if not matched_lens:
                continue
            tier = 0 if sh.get("id") in default_ids else 1
            best_len = max(matched_lens)
            has_stock = 1 if len(sh.get("items") or []) > 0 else 0
            scored.append(((tier, best_len, has_stock), sh))
        if not scored:
            return None
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return scored[0][1]

    def should_block_restore(self, item_name: str) -> bool:
        with self._lock:
            wh = self._load()
            sh = self.find_matching_shelf(item_name, wh)
            if not sh:
                return False
            return bool(sh.get("stop_restore_on_empty", True)) and len(sh.get("items") or []) == 0

    def allocate_for_order(self, item_name: str, buyer: str, deal_id: str) -> dict[str, Any] | None:
        """Atomically pops N items from the matched shelf and logs them to issued history."""
        with self._lock:
            wh = self._load()
            sh = self.find_matching_shelf(item_name, wh)
            if not sh:
                return None

            qty = detect_order_qty(item_name, int(sh.get("default_qty", 1)))
            stock = sh.get("items") or []
            if len(stock) == 0:
                return {
                    "matched": True,
                    "fulfilled": False,
                    "shelf_name": sh["name"],
                    "remaining": 0,
                    "out_of_stock_message": sh.get("out_of_stock_message", ""),
                    "low_stock": True,
                }

            take = stock[:qty]
            del stock[:qty]
            payload = "\n".join(take)
            rem = len(stock)
            unit_cost = float(sh.get("unit_cost") or 0.0)
            total_cost = round(unit_cost * len(take), 2)
            tpl = (sh.get("delivery_template") or "").strip()
            if tpl:
                class _SafeMap(dict):
                    def __missing__(self, k):
                        return "{" + k + "}"
                formatted_message = tpl.format_map(_SafeMap(
                    payload=payload,
                    key=payload,
                    buyer=buyer,
                    deal_id=str(deal_id),
                    item=item_name,
                    qty=len(take),
                    remaining=rem,
                ))
            else:
                formatted_message = payload

            record = {
                "id": f"iss-{uuid.uuid4().hex[:6]}",
                "timestamp": datetime.now().strftime("%d.%m.%Y %H:%M:%S"),
                "shelf_id": sh["id"],
                "shelf_name": sh["name"],
                "deal_id": str(deal_id),
                "buyer": buyer,
                "item_name": item_name,
                "qty": len(take),
                "cost": total_cost,
                "payload": payload,
            }
            wh["issued"].insert(0, record)
            wh["issued"] = wh["issued"][:2000]
            self._save(wh)

            thr = int(sh.get("low_stock_threshold", 3))
            return {
                "matched": True,
                "fulfilled": True,
                "partial": len(take) < qty,
                "requested_qty": qty,
                "shelf_name": sh["name"],
                "payload": payload,
                "formatted_message": formatted_message,
                "cost": total_cost,
                "qty": len(take),
                "remaining": rem,
                "low_stock": rem <= thr,
                "record": record,
            }

    def rollback_allocation(self, record: dict | None) -> bool:
        """Restores items from a previously allocated record back onto its shelf."""
        if not isinstance(record, dict):
            return False
        rec_id = record.get("id")
        shelf_id = record.get("shelf_id")
        if not rec_id or not shelf_id:
            return False
        with self._lock:
            wh = self._load()
            issued = wh.get("issued") or []
            idx = next((i for i, r in enumerate(issued) if r.get("id") == rec_id), None)
            if idx is None:
                return False
            sh = next((s for s in (wh.get("shelves") or []) if s.get("id") == shelf_id), None)
            if sh is None:
                return False
            issued.pop(idx)
            restored_lines = [
                line for line in str(record.get("payload") or "").splitlines() if line.strip()
            ]
            sh["items"] = restored_lines + list(sh.get("items") or [])
            self._save(wh)
            return True

    def export_issued_csv(self) -> str:
        import csv
        import io

        with self._lock:
            wh = self._load()
            buf = io.StringIO()
            writer = csv.writer(buf, delimiter=";")
            writer.writerow(["ID", "Дата", "Полка", "Покупатель", "Сделка", "Товар", "Кол-во", "Выданные данные"])
            for r in wh.get("issued") or []:
                writer.writerow([
                    r.get("id", ""),
                    r.get("timestamp", ""),
                    r.get("shelf_name", ""),
                    r.get("buyer", ""),
                    r.get("deal_id", ""),
                    r.get("item_name", ""),
                    r.get("qty", 1),
                    (r.get("payload") or "").replace("\n", " | "),
                ])
            return "\ufeff" + buf.getvalue()
