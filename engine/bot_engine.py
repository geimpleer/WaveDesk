from __future__ import annotations

import asyncio
import copy
import os
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from logging import getLogger
from typing import Any

import pytz

from engine.config import DATA, Data, Settings, resolve_path
from engine.utils import (
    read_cached_orders,
    update_cached_order_fields,
    upsert_cached_order,
)
from engine.handlers import (
    add_bot_event_handler,
    add_playerok_event_handler,
    call_bot_event,
    call_playerok_event,
    remove_bot_event_handlers,
    remove_playerok_event_handlers,
)
from engine.msg_types import msg_account, msg_chat, msg_deal, msg_item, msg_user_from_chat
from engine.warehouse import WarehouseManager
from playerokapi.enums import ItemDealStatuses, ItemStatuses, PriorityTypes, TransactionProviderIds
from playerokapi.exceptions import RequestFailedError, RequestPlayerokError
from playerokapi.listener.events import EventTypes
from playerokapi.listener.listener import EventListener
from playerokapi.types import FileObject, ItemProfile, MyItem, UserProfile

logger = getLogger("wavedesk.engine")


@dataclass
class LogEntry:
    timestamp: str
    level: str  # INFO, WARN, ERR, EVENT, DEAL, CHAT, AUTO
    message: str


class PlayerokBotEngine:
    """Core local automation engine for WaveDesk."""

    def __init__(self, account: Any, is_demo: bool = False, warehouse: WarehouseManager | None = None):
        self.account = account
        self.playerok_account = account
        self.is_demo = is_demo

        self.started_at = datetime.now()
        self.paused = False
        self.listener_error = ""
        self._stop_event = threading.Event()
        self._lock = threading.RLock()
        self._listener: Any = None
        self._saved_chats: dict[str, Any] = {}
        self._bot_handlers: dict[str, list] = {}
        self._pl_handlers: dict = {}

        self.logs: deque[LogEntry] = deque(maxlen=400)
        self.warehouse = warehouse if warehouse is not None else WarehouseManager()
        self.metrics = {
            "messages_in": 0,
            "messages_out": 0,
            "deals_new": 0,
            "auto_deliveries": 0,
            "bumps": 0,
            "restores": 0,
            "seller_calls": 0,
            "alerts": 0,
        }

        self.reload_configs()
        self.initialized_users: list[str] = Data.get("initialized_users") or []
        self.saved_items: list[dict] = Data.get("saved_items") or []
        self.cached_orders: dict = read_cached_orders()

    def _is_blacklisted(self, username: str) -> bool:
        extras = self.config.get("extras") or {}
        bl = [str(u).strip().lower().lstrip("@") for u in (extras.get("blacklist") or []) if str(u).strip()]
        return (username or "").strip().lower().lstrip("@") in bl

    def _is_off_hours(self) -> tuple[bool, str]:
        ws = (self.config.get("extras") or {}).get("work_schedule") or {}
        if not ws.get("enabled"):
            return False, ""
        now_h = datetime.now(pytz.timezone("Europe/Moscow")).hour
        start_h = int(ws.get("start_hour", 9))
        end_h = int(ws.get("end_hour", 23))
        if start_h <= end_h:
            in_work = start_h <= now_h < end_h
        else:
            in_work = now_h >= start_h or now_h < end_h
        return (not in_work), str(ws.get("off_hours_message", ""))

    def reload_configs(self) -> None:
        self.config = Settings.get("config")
        self.messages = Settings.get("messages")
        self.custom_commands = Settings.get("custom_commands")
        self.auto_deliveries = Settings.get("auto_deliveries")
        self.auto_restore_items = Settings.get("auto_restore_items")
        self.auto_complete_deals = Settings.get("auto_complete_deals")
        self.auto_bump_items = Settings.get("auto_bump_items")

    def add_log(self, level: str, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        entry = LogEntry(timestamp=ts, level=level, message=message)
        with self._lock:
            self.logs.append(entry)
        try:
            log_dir = resolve_path("logs")
            os.makedirs(log_dir, exist_ok=True)
            log_path = os.path.join(log_dir, "latest.log")
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(f"[{datetime.now().strftime('%d.%m.%Y %H:%M:%S')}] {level:<5} | {message}\n")
        except Exception:
            pass

    def get_recent_logs(self, limit: int = 20) -> list[LogEntry]:
        with self._lock:
            return list(self.logs)[-limit:]

    def stop(self) -> None:
        self._stop_event.set()
        if self._bot_handlers:
            remove_bot_event_handlers(self._bot_handlers)
            self._bot_handlers.clear()
        if self._pl_handlers:
            remove_playerok_event_handlers(self._pl_handlers)
            self._pl_handlers.clear()
        if self._listener and getattr(self._listener, "ws", None):
            try:
                self._listener.ws.close()
            except Exception:
                pass
        if self.is_demo and hasattr(self.account, "stop"):
            self.account.stop()

    def toggle_pause(self) -> bool:
        self.paused = not self.paused
        state = "приостановлена" if self.paused else "возобновлена"
        self.add_log("WARN" if self.paused else "INFO", f"Автоматизация {state}")
        return self.paused

    def _do_call_event(self, last_time: str, interval: int) -> bool:
        if not last_time:
            return True
        try:
            return datetime.now() >= datetime.fromisoformat(last_time) + timedelta(seconds=interval)
        except Exception:
            return True

    def _format_msg_text(self, text: str, **kwargs) -> str:
        class SafeDict(dict):
            def __missing__(self, key):
                if "." in key:
                    parts = key.split(".")
                    obj = self.get(parts[0])
                    if obj is None:
                        return "{" + key + "}"
                    try:
                        for part in parts[1:]:
                            obj = getattr(obj, part) if hasattr(obj, part) else obj[part]
                        return obj
                    except Exception:
                        return "{" + key + "}"
                return "{" + key + "}"

        return text.format_map(SafeDict(**kwargs))

    def msg(self, message_name: str, **kwargs) -> str | None:
        kwargs["account"] = msg_account(self.account.profile)
        messages = Settings.get("messages") or {}
        mess = messages.get(message_name, {})
        if not mess.get("enabled"):
            return None
        lines = mess.get("text", [])
        if not lines:
            return None
        try:
            return self._format_msg_text("\n".join(lines), **kwargs)
        except Exception:
            return None

    def send_message(
        self,
        chat_id: str,
        text: str | None = None,
        photo_file_paths: list[str] | None = None,
        mark_chat_as_read: bool | None = None,
        exclude_watermark: bool = False,
        max_attempts: int = 2,
    ):
        photo_file_paths = photo_file_paths or []
        if not text and not photo_file_paths:
            return None
        self.reload_configs()
        payload_text = text
        wm = self.config["playerok"]["watermark"]
        if payload_text and wm.get("enabled") and wm.get("value") and not exclude_watermark:
            payload_text += f"\n{wm['value']}"
        if mark_chat_as_read is None:
            mark_chat_as_read = bool(self.config["playerok"].get("read_chat", True))

        last_err = None
        for _ in range(max_attempts):
            try:
                sent = self.account.send_message(
                    chat_id=chat_id,
                    text=payload_text,
                    photo_file_paths=photo_file_paths,
                    mark_chat_as_read=mark_chat_as_read,
                )
                self.metrics["messages_out"] += 1
                return sent
            except Exception as e:
                last_err = e
                time.sleep(0.5)
        self.add_log("ERR", f"Ошибка отправки сообщения в чат {chat_id}: {last_err}")
        return None

    def _match_list(self, item_name: str, cfg_all: bool, rules: dict) -> bool:
        name_l = (item_name or "").lower()
        included = any(
            any(p.lower() in name_l or name_l == p.lower() for p in grp)
            for grp in (rules.get("included") or [])
        )
        excluded = any(
            any(p.lower() in name_l or name_l == p.lower() for p in grp)
            for grp in (rules.get("excluded") or [])
        )
        return (cfg_all and not excluded) or (not cfg_all and included)

    def _serialize_item(self, item: ItemProfile) -> dict:
        prio = getattr(item, "priority", None)
        st = getattr(item, "status", None)
        sel_t = getattr(item, "seller_type", None)
        return {
            "id": item.id,
            "slug": getattr(item, "slug", ""),
            "priority": prio.name if prio else None,
            "status": st.name if st else None,
            "name": item.name,
            "price": item.price,
            "raw_price": item.raw_price,
            "seller_type": sel_t.name if sel_t else None,
            "attachment": {
                "id": getattr(item.attachment, "id", ""),
                "url": getattr(item.attachment, "url", ""),
                "filename": getattr(item.attachment, "filename", ""),
                "mime": getattr(item.attachment, "mime", ""),
            } if getattr(item, "attachment", None) else {"id": "", "url": "", "filename": "", "mime": ""},
            "user": {
                "id": item.user.id,
                "username": item.user.username,
                "role": item.user.role.name if getattr(item.user, "role", None) else None,
                "avatar_url": getattr(item.user, "avatar_url", ""),
                "is_online": getattr(item.user, "is_online", False),
                "is_blocked": getattr(item.user, "is_blocked", False),
                "rating": getattr(item.user, "rating", 0),
                "reviews_count": getattr(item.user, "reviews_count", 0),
                "support_chat_id": getattr(item.user, "support_chat_id", None),
                "system_chat_id": getattr(item.user, "system_chat_id", None),
                "created_at": getattr(item.user, "created_at", None),
            } if getattr(item, "user", None) else None,
            "approval_date": getattr(item, "approval_date", None),
            "priority_position": getattr(item, "priority_position", None),
            "views_counter": getattr(item, "views_counter", 0),
            "fee_multiplier": getattr(item, "fee_multiplier", 1.0),
            "created_at": getattr(item, "created_at", None),
        }

    def get_my_items(
        self,
        statuses: list[ItemStatuses] | None = None,
        count: int = -1,
    ) -> list[ItemProfile]:
        if statuses is None:
            statuses = [ItemStatuses.APPROVED]
        my_items: list[ItemProfile] = []
        svd_items: list[dict] = []
        next_cursor = None
        try:
            while True:
                itm_list = self.account.get_my_items(
                    after_cursor=next_cursor,
                    statuses=statuses,
                    count=count if count != -1 else 24,
                )
                for itm in itm_list.items:
                    svd_items.append(self._serialize_item(itm))
                    my_items.append(itm)
                    if count != -1 and len(my_items) >= count:
                        return my_items
                if not itm_list.page_info or not itm_list.page_info.has_next_page:
                    break
                next_cursor = itm_list.page_info.end_cursor
                time.sleep(0.3)
            if svd_items:
                self.saved_items = svd_items
                Data.set("saved_items", svd_items)
        except (RequestPlayerokError, RequestFailedError):
            if not my_items:
                raise
        return my_items

    def bump_item(self, item: ItemProfile | MyItem, force: bool = False) -> bool:
        name_short = (item.name or "?")[:32]
        try:
            self.reload_configs()
            if not force and not self._match_list(
                item.name,
                self.config["playerok"]["auto_bump_items"]["all"],
                self.auto_bump_items,
            ):
                return False
            if not isinstance(item, MyItem) and hasattr(self.account, "get_item"):
                item = self.account.get_item(item.id)
            statuses = self.account.get_item_priority_statuses(item.id, item.raw_price)
            prem = next((s for s in statuses if s.type == PriorityTypes.PREMIUM or (s.price or 0) > 0), None)
            if not prem:
                raise RuntimeError("Премиум статус приоритета не найден")
            self.account.increase_item_priority_status(item.id, prem.id)
            self.metrics["bumps"] += 1
            self.add_log("AUTO", f"⬆️ Поднят лот «{name_short}»")
            return True
        except Exception as e:
            self.add_log("ERR", f"Ошибка поднятия «{name_short}»: {e}")
            return False

    def bump_items(self, force: bool = False) -> tuple[bool, int, int, str | None]:
        try:
            self.reload_configs()
            self.config["playerok"]["auto_bump_items"]["last_time"] = datetime.now().isoformat()
            Settings.set("config", self.config)
            items = self.get_my_items(statuses=[ItemStatuses.APPROVED])
            candidates = [i for i in items if i.priority != PriorityTypes.DEFAULT]
            cnt = sum(1 for it in candidates if self.bump_item(it, force=force))
            return True, len(candidates), cnt, None
        except Exception as e:
            self.add_log("ERR", f"Ошибка массового поднятия: {e}")
            return False, 0, 0, str(e)

    def restore_item(self, item: ItemProfile | MyItem, force: bool = False) -> bool:
        name_short = (item.name or "?")[:32]
        try:
            self.reload_configs()
            if not force and not self._match_list(
                item.name,
                self.config["playerok"]["auto_restore_items"]["all"],
                self.auto_restore_items,
            ):
                return False
            if not isinstance(item, MyItem) and hasattr(self.account, "get_item"):
                item = self.account.get_item(item.id)
            statuses = self.account.get_item_priority_statuses(item.id, item.raw_price)
            pr_status = next(
                (s for s in statuses if s.type == PriorityTypes.DEFAULT or (s.price or 0) == 0),
                statuses[0],
            )
            self.account.publish_item(item.id, pr_status.id)
            self.metrics["restores"] += 1
            self.add_log("AUTO", f"♻️ Восстановлен лот «{name_short}»")
            return True
        except Exception as e:
            self.add_log("ERR", f"Ошибка восстановления «{name_short}»: {e}")
            return False

    def restore_expired_items(self, force: bool = False) -> int:
        cnt = 0
        try:
            items = self.get_my_items(statuses=[ItemStatuses.EXPIRED])
            seen = set()
            for item in items:
                if item.id in seen:
                    continue
                seen.add(item.id)
                if self.restore_item(item, force=force):
                    cnt += 1
        except Exception as e:
            self.add_log("ERR", f"Ошибка восстановления истёкших лотов: {e}")
        return cnt

    def request_withdrawal(self) -> tuple[bool, float, str | None]:
        balance = 0.0
        try:
            self.reload_configs()
            self.config["playerok"]["auto_withdrawal"]["last_time"] = datetime.now().isoformat()
            Settings.set("config", self.config)
            self.account = self.account.get()
            balance = float(self.account.profile.balance.withdrawable or 0)
            if balance <= 500:
                raise RuntimeError("Минимальная сумма для автовывода > 500₽")

            aw = self.config["playerok"]["auto_withdrawal"]
            ctype = aw.get("credentials_type")
            if ctype == "card":
                provider = TransactionProviderIds.BANK_CARD_RU
                dest = aw.get("card_id", "")
                sbp_id = None
            elif ctype == "sbp":
                provider = TransactionProviderIds.SBP
                dest = aw.get("sbp_phone_number", "")
                sbp_id = aw.get("sbp_bank_id")
            elif ctype == "usdt":
                provider = TransactionProviderIds.USDT
                dest = aw.get("usdt_address", "")
                sbp_id = None
            else:
                raise RuntimeError("Не выбран способ вывода средств")

            if not dest:
                raise RuntimeError("Не заполнены реквизиты вывода")

            self.account.request_withdrawal(
                provider=provider,
                account=dest,
                value=balance,
                sbp_bank_member_id=sbp_id,
            )
            self.add_log("AUTO", f"💸 Заявка на вывод {balance}₽ создана")
            return True, balance, None
        except Exception as e:
            self.add_log("ERR", f"Ошибка вывода ({balance}₽): {e}")
            return False, 0.0, str(e)

    def refresh_account(self) -> None:
        try:
            self.account = self.playerok_account = self.account.get()
        except Exception as e:
            self.add_log("ERR", f"Ошибка обновления профиля: {e}")

    async def on_new_message(self, event) -> None:
        msg = event.message
        chat = event.chat
        if not msg or not msg.user:
            return
        author = msg.user.username or "?"
        text = msg.text or ("*Изображение*" if getattr(msg, "images", None) else "")
        self.add_log("CHAT", f"{author}: {text[:90]}")
        if msg.user.id == self.account.id:
            return

        self.metrics["messages_in"] += 1
        if self.paused:
            return

        is_support = chat.id in (self.account.system_chat_id, self.account.support_chat_id)
        if is_support or msg.text is None:
            return

        self.reload_configs()
        if self._is_blacklisted(author):
            self.add_log("WARN", f"⛔ Сообщение от пользователя в ЧС: {author}")
            if (self.config.get("extras") or {}).get("blacklist_block_auto", True):
                return

        if msg.user.id not in self.initialized_users:
            self.initialized_users.append(msg.user.id)
            Data.set("initialized_users", self.initialized_users)
            off_hours, off_msg = self._is_off_hours()
            if off_hours and off_msg:
                self.send_message(chat.id, off_msg)
            else:
                welcome = self.msg(
                    "first_message",
                    user=msg_user_from_chat(chat, self.account.id),
                    chat=msg_chat(chat),
                )
                if welcome:
                    self.send_message(chat.id, welcome)

        txt_low = msg.text.strip().lower()
        if txt_low in ("!продавец", "!seller"):
            self.metrics["seller_calls"] += 1
            self.metrics["alerts"] += 1
            self.add_log("WARN", f"🔔 Покупатель {author} вызвал продавца (!продавец)")
            reply = self.msg(
                "cmd_seller",
                user=msg_user_from_chat(chat, self.account.id),
                chat=msg_chat(chat),
            )
            if reply:
                self.send_message(chat.id, reply)
            return

        matched_key = next((k for k in self.custom_commands.keys() if k.lower() == txt_low), None)
        if matched_key:
            lines = self.custom_commands[matched_key]
            formatted = self._format_msg_text(
                "\n".join(lines) if isinstance(lines, list) else str(lines),
                account=msg_account(self.account.profile),
                user=msg_user_from_chat(chat, self.account.id),
                chat=msg_chat(chat),
            )
            self.send_message(chat.id, formatted)
            self.add_log("AUTO", f"💬 Ответ на команду {matched_key} для {author}")

    async def on_new_deal(self, event) -> None:
        deal = event.deal
        chat = event.chat
        if not deal or (deal.user and deal.user.id == self.account.id):
            return

        if not getattr(deal.item, "name", None) and hasattr(self.account, "get_item"):
            try:
                deal.item = self.account.get_item(deal.item.id)
            except Exception:
                pass

        self.metrics["deals_new"] += 1
        self.metrics["alerts"] += 1
        buyer = deal.user.username if deal.user else "?"
        item_name = deal.item.name if deal.item else "?"
        price = float(deal.item.price or 0) if deal.item else 0.0
        raw_p = getattr(deal.item, "raw_price", None)
        net_price = float(raw_p) if raw_p is not None else round(price / float(getattr(deal.item, "fee_multiplier", None) or 1.06), 2)

        order_entry = {
            "id": deal.id,
            "platform": "playerok",
            "price": price,
            "net_price": net_price,
            "cost": 0.0,
            "status": deal.status.name if deal.status else "PAID",
            "date": datetime.now(pytz.timezone("Europe/Moscow")).isoformat(),
            "item_id": deal.item.id if deal.item else "",
            "item_name": item_name,
        }
        self.cached_orders = upsert_cached_order(deal.id, order_entry)
        self.add_log("DEAL", f"💰 Новая сделка: {buyer} купил «{item_name}» за {price}₽")

        if self.paused:
            return

        self.reload_configs()
        if self._is_blacklisted(buyer):
            self.add_log("WARN", f"⛔ Покупатель {buyer} в ЧС — автовыдача пропущена")
            if (self.config.get("extras") or {}).get("blacklist_block_auto", True):
                return

        deal_msg = self.msg(
            "new_deal",
            user=msg_user_from_chat(chat, self.account.id),
            chat=msg_chat(chat),
            deal=msg_deal(deal),
            item=msg_item(deal.item),
        )
        if deal_msg:
            self.send_message(chat.id, deal_msg)

        is_support = chat.id in (self.account.system_chat_id, self.account.support_chat_id)
        if deal.user and deal.user.id not in self.initialized_users and not is_support:
            self.initialized_users.append(deal.user.id)
            Data.set("initialized_users", self.initialized_users)
            welcome = self.msg(
                "first_message",
                user=msg_user_from_chat(chat, self.account.id),
                chat=msg_chat(chat),
                deal=msg_deal(deal),
                item=msg_item(deal.item),
            )
            if welcome:
                self.send_message(chat.id, welcome)

        # 1. Smart Warehouse allocation first
        wh_res = self.warehouse.allocate_for_order(item_name, buyer, deal.id)
        if wh_res is not None:
            if wh_res["fulfilled"]:
                update_cached_order_fields(deal.id, {"cost": float(wh_res.get("cost") or 0.0)})
                self.cached_orders = read_cached_orders()
                if self.send_message(chat.id, wh_res["formatted_message"]):
                    self.metrics["auto_deliveries"] += 1
                    self.add_log(
                        "AUTO",
                        f"🏭 Склад [{wh_res['shelf_name']}] → {buyer}: выдано {wh_res['qty']} шт. (остаток: {wh_res['remaining']})",
                    )
                    if wh_res.get("partial"):
                        self.metrics["alerts"] += 1
                        self.add_log("WARN", f"⚠️ Неполная выдача: требовалось {wh_res['requested_qty']} шт., на полке хватило только на {wh_res['qty']} шт.")
                    if wh_res.get("low_stock"):
                        self.metrics["alerts"] += 1
                        self.add_log("WARN", f"⚠️ Мало остатков на полке «{wh_res['shelf_name']}»: {wh_res['remaining']} шт.")
            else:
                self.metrics["alerts"] += 1
                self.add_log("WARN", f"📦 Полка «{wh_res['shelf_name']}» пуста — выдача для «{item_name}» не выполнена!")
                if wh_res.get("out_of_stock_message"):
                    self.send_message(chat.id, wh_res["out_of_stock_message"])
        else:
            # 2. Fallback to legacy Auto-delivery rules
            for idx, ad in enumerate(list(self.auto_deliveries)):
                phrases = ad.get("keyphrases") or []
                if any(p.lower() in item_name.lower() or item_name.lower() == p.lower() for p in phrases):
                    if ad.get("piece"):
                        goods = ad.get("goods") or []
                        if not goods:
                            self.add_log("WARN", f"📦 Нет остатков автовыдачи для «{item_name}»!")
                            break
                        good = goods[0]
                        if self.send_message(chat.id, good):
                            self.auto_deliveries[idx]["goods"].pop(0)
                            Settings.set("auto_deliveries", self.auto_deliveries)
                            self.metrics["auto_deliveries"] += 1
                            self.add_log(
                                "AUTO",
                                f"🚀 Автовыдача для {buyer}: «{good[:40]}» (осталось {len(self.auto_deliveries[idx]['goods'])})",
                            )
                    else:
                        msg_lines = ad.get("message") or []
                        text_out = "\n".join(msg_lines) if isinstance(msg_lines, list) else str(msg_lines)
                        if text_out and self.send_message(chat.id, text_out):
                            self.metrics["auto_deliveries"] += 1
                            self.add_log("AUTO", f"🚀 Отправлена автовыдача покупателю {buyer}")
                    break

        # Auto-complete
        if self.config["playerok"]["auto_complete_deals"]["enabled"]:
            if self._match_list(
                item_name,
                self.config["playerok"]["auto_complete_deals"]["all"],
                self.auto_complete_deals,
            ):
                try:
                    self.account.update_deal(deal.id, ItemDealStatuses.SENT)
                    self.add_log("AUTO", f"☑️ Сделка {deal.id} отмечена выполненной")
                except Exception as e:
                    self.add_log("ERR", f"Ошибка автоподтверждения сделки {deal.id}: {e}")

    async def on_item_paid(self, event) -> None:
        if self.paused or not event.deal:
            return
        if event.deal.user and event.deal.user.id == self.account.id:
            return
        self.reload_configs()
        if not self.config["playerok"]["auto_restore_items"]["sold"]:
            return
        try:
            item_name = event.deal.item.name
            if not item_name and hasattr(self.account, "get_item"):
                event.deal.item = self.account.get_item(event.deal.item.id)
                item_name = event.deal.item.name
            if self.warehouse.should_block_restore(item_name):
                self.add_log("WARN", f"🛑 Восстановление «{item_name}» остановлено: полка склада пуста (0 шт.)")
                return
            items = self.get_my_items(count=12, statuses=[ItemStatuses.SOLD])
            sold_item = next((i for i in items if i.name == item_name), None)
            if sold_item:
                self.restore_item(sold_item)
        except Exception as e:
            self.add_log("ERR", f"Ошибка автовосстановления проданного лота: {e}")

    async def on_item_sent(self, event) -> None:
        if self.paused or not event.deal or (event.deal.user and event.deal.user.id == self.account.id):
            return
        txt = self.msg(
            "deal_sent",
            user=msg_user_from_chat(event.chat, self.account.id),
            chat=msg_chat(event.chat),
            deal=msg_deal(event.deal),
            item=msg_item(event.deal.item),
        )
        if txt:
            self.send_message(event.chat.id, txt)

    async def on_deal_confirmed(self, event) -> None:
        if not event.deal or (event.deal.user and event.deal.user.id == self.account.id):
            return
        self.add_log("DEAL", f"✅ Сделка {event.deal.id} подтверждена покупателем")
        if self.paused:
            return
        txt = self.msg(
            "deal_confirmed",
            user=msg_user_from_chat(event.chat, self.account.id),
            chat=msg_chat(event.chat),
            deal=msg_deal(event.deal),
            item=msg_item(event.deal.item),
        )
        if txt:
            self.send_message(event.chat.id, txt)

    async def on_deal_rolled_back(self, event) -> None:
        if not event.deal or (event.deal.user and event.deal.user.id == self.account.id):
            return
        self.add_log("WARN", f"📦 Возврат по сделке {event.deal.id}")
        if self.paused:
            return
        txt = self.msg(
            "deal_refunded",
            user=msg_user_from_chat(event.chat, self.account.id),
            chat=msg_chat(event.chat),
            deal=msg_deal(event.deal),
            item=msg_item(event.deal.item),
        )
        if txt:
            self.send_message(event.chat.id, txt)

    async def on_deal_has_problem(self, event) -> None:
        if not event.deal or (event.deal.user and event.deal.user.id == self.account.id):
            return
        buyer = event.deal.user.username if event.deal.user else "?"
        self.add_log("WARN", f"🤬 Жалоба в сделке {event.deal.id} от {buyer}")
        if self.paused:
            return
        txt = self.msg(
            "deal_has_problem",
            user=msg_user_from_chat(event.chat, self.account.id),
            chat=msg_chat(event.chat),
            deal=msg_deal(event.deal),
            item=msg_item(event.deal.item),
        )
        if txt:
            self.send_message(event.chat.id, txt)

    async def on_new_review(self, event) -> None:
        if not event.deal or not getattr(event.deal, "review", None):
            return
        if event.deal.user and event.deal.user.id == self.account.id:
            return
        rev = event.deal.review
        self.add_log("EVENT", f"⭐ Новый отзыв ({rev.rating}/5) от {rev.creator.username}: {rev.text or '-'}")
        if self.paused:
            return
        txt = self.msg(
            "new_review",
            user=msg_user_from_chat(event.chat, self.account.id),
            chat=msg_chat(event.chat),
            deal=msg_deal(event.deal),
            item=msg_item(event.deal.item),
            review_rating=rev.rating,
        )
        if txt:
            self.send_message(event.chat.id, txt)

    async def on_deal_status_changed(self, event) -> None:
        if not event.deal or (event.deal.user and event.deal.user.id == self.account.id):
            return
        if event.deal.status:
            update_cached_order_fields(event.deal.id, {"status": event.deal.status.name})
            self.cached_orders = read_cached_orders()
        self.add_log("DEAL", f"🔄 Сделка {event.deal.id}: статус -> {event.deal.status.name if event.deal.status else '?'}")

    def start(self) -> None:
        self._bot_handlers = {"ON_PLAYEROK_BOT_INIT": [self._on_init]}
        self._pl_handlers = {
            EventTypes.NEW_MESSAGE: [lambda _b, e: self.on_new_message(e)],
            EventTypes.NEW_DEAL: [lambda _b, e: self.on_new_deal(e)],
            EventTypes.ITEM_PAID: [lambda _b, e: self.on_item_paid(e)],
            EventTypes.ITEM_SENT: [lambda _b, e: self.on_item_sent(e)],
            EventTypes.DEAL_CONFIRMED: [lambda _b, e: self.on_deal_confirmed(e)],
            EventTypes.DEAL_ROLLED_BACK: [lambda _b, e: self.on_deal_rolled_back(e)],
            EventTypes.DEAL_HAS_PROBLEM: [lambda _b, e: self.on_deal_has_problem(e)],
            EventTypes.NEW_REVIEW: [lambda _b, e: self.on_new_review(e)],
            EventTypes.DEAL_STATUS_CHANGED: [lambda _b, e: self.on_deal_status_changed(e)],
        }
        add_bot_event_handler("ON_PLAYEROK_BOT_INIT", self._bot_handlers["ON_PLAYEROK_BOT_INIT"][0], 0)
        for ev, funcs in self._pl_handlers.items():
            add_playerok_event_handler(ev, funcs[0], 0)

        mode_label = "ДЕМО-РЕЖИМ" if self.is_demo else "LIVE"
        self.add_log("INFO", f"Запуск WaveDesk ({mode_label}) для @{self.account.username}")

        threading.Thread(target=self._scheduler_loop, daemon=True, name="pw-scheduler").start()
        threading.Thread(target=self._listener_thread, daemon=True, name="pw-listener").start()

        asyncio.run(call_bot_event("ON_PLAYEROK_BOT_INIT", [self]))

    async def _on_init(self, _bot: Any) -> None:
        self.add_log("INFO", "Слушатель событий и планировщик активны")

    def _scheduler_loop(self) -> None:
        tick = 0
        while not self._stop_event.wait(3.0):
            tick += 3
            try:
                self.reload_configs()
                if not self.paused:
                    if tick % 45 == 0 and self.config["playerok"]["auto_restore_items"]["expired"]:
                        self.restore_expired_items()
                    ab = self.config["playerok"]["auto_bump_items"]
                    if ab["enabled"] and self._do_call_event(ab.get("last_time", ""), int(ab.get("interval", 3600))):
                        self.bump_items()
                    aw = self.config["playerok"]["auto_withdrawal"]
                    if aw["enabled"] and self._do_call_event(aw.get("last_time", ""), int(aw.get("interval", 86400))):
                        self.request_withdrawal()
                if tick % 1800 == 0:
                    self.refresh_account()
            except Exception as e:
                self.add_log("ERR", f"Ошибка планировщика: {e}")

    def _listener_thread(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            while not self._stop_event.is_set():
                try:
                    if self.is_demo:
                        for event in self.account.listen_events(self._stop_event):
                            if self._stop_event.is_set():
                                break
                            self.listener_error = ""
                            loop.run_until_complete(call_playerok_event(event.type, [self, event]))
                    else:
                        self._listener = EventListener(self.account)
                        for event in self._listener.listen():
                            if self._stop_event.is_set():
                                break
                            self.listener_error = ""
                            loop.run_until_complete(call_playerok_event(event.type, [self, event]))
                except Exception as e:
                    if not self._stop_event.is_set():
                        self.listener_error = str(e)
                        self.add_log("ERR", f"Потеряно соединение слушателя ({e}), переподключение через 5с...")
                        self._stop_event.wait(5.0)
        finally:
            loop.close()
