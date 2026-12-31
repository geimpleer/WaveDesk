from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from typing import Any

_JSON_IO_LOCK = threading.RLock()

IS_FROZEN = getattr(sys, "frozen", False)
_SOURCE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Read-only bundled resources (frontend/, assets/) live in _MEIPASS when packaged as .exe
BUNDLE_DIR = getattr(sys, "_MEIPASS", _SOURCE_ROOT) if IS_FROZEN else _SOURCE_ROOT
# Writable user data (bot_settings/, bot_data/, logs/, modules/, runtime/) stay next to WaveDesk.exe
BASE_DIR = os.path.dirname(os.path.abspath(sys.executable)) if IS_FROZEN else _SOURCE_ROOT


def resolve_path(rel_path: str) -> str:
    if os.path.isabs(rel_path):
        return rel_path
    return os.path.join(BASE_DIR, rel_path)


@dataclass
class SettingsFile:
    name: str
    path: str
    need_restore: bool
    default: list | dict


CONFIG = SettingsFile(
    name="config",
    path="bot_settings/config.json",
    need_restore=True,
    default={
        "playerok": {
            "api": {
                "cookies": "",
                "user_agent": "",
                "proxy": "",
                "requests_timeout": 30,
            },
            "watermark": {
                "enabled": True,
                "value": "WaveDesk",
            },
            "read_chat": True,
            "auto_restore_items": {
                "sold": True,
                "expired": False,
                "all": True,
            },
            "auto_complete_deals": {
                "enabled": False,
                "all": True,
            },
            "auto_bump_items": {
                "enabled": False,
                "interval": 3600,
                "all": False,
                "last_time": "",
            },
            "auto_withdrawal": {
                "enabled": False,
                "interval": 86400,
                "last_time": "",
                "credentials_type": "",
                "card_id": "",
                "sbp_bank_id": "",
                "sbp_phone_number": "",
                "usdt_address": "",
            },
        },
        "marketplaces": {
            "active": "playerok",
            "funpay": {
                "golden_key": "",
                "user_agent": "",
                "proxy": "",
                "requests_timeout": 20,
                "auto_raise_lots": False,
                "auto_deliver": True,
            },
            "ggsel": {
                "seller_id": "",
                "api_key": "",
                "proxy": "",
                "requests_timeout": 20,
                "auto_deliver": True,
            },
        },
        "network": {
            "lan_enabled": False,
            "port": 18420,
            "require_pin": True,
            "pin": "",
        },
        "ui": {
            "auto_login_saved": False,
            "sound_alerts": True,
            "max_log_lines": 200,
            "refresh_rate": 1.0,
            "theme": "obsidian",
            "perf_mode": "auto",
            "snow_enabled": False,
            "onboarding_welcome_done": False,
            "onboarding_tour_done": False,
            "completed_quests": [],
            "quests_hidden": False,
        },
        "extras": {
            "blacklist": [],
            "blacklist_block_auto": True,
            "work_schedule": {
                "enabled": False,
                "start_hour": 9,
                "end_hour": 23,
                "off_hours_message": "🌙 Сейчас нерабочее время (работаем с 09:00 до 23:00 МСК). Отвечу сразу как буду на месте!",
            },
            "auto_reprice": {
                "enabled": False,
                "step_rub": 1,
                "min_price": 50,
                "interval": 1800,
                "last_run": "",
            },
            "telegram_notify": {
                "enabled": False,
                "bot_token": "",
                "chat_id": "",
                "on_deal": True,
                "on_delivery": True,
                "on_low_stock": True,
                "on_message": False,
            },
        },
        "logs": {
            "max_file_size": 256,
        },
    },
)

MESSAGES = SettingsFile(
    name="messages",
    path="bot_settings/messages.json",
    need_restore=True,
    default={
        "first_message": {
            "enabled": True,
            "text": [
                "👋 Привет, {user.username}, я помощник WaveDesk",
                "",
                "💡 Если вы хотите поговорить с продавцом, напишите команду !продавец",
            ],
        },
        "cmd_error": {
            "enabled": True,
            "text": ["❌ При вводе команды произошла ошибка: {error}"],
        },
        "cmd_seller": {
            "enabled": True,
            "text": [
                "💬 Продавец был вызван в этот чат. Ожидайте, пока он подключится к диалогу..."
            ],
        },
        "new_deal": {
            "enabled": False,
            "text": [
                "📋 Спасибо за покупку «{item.name}» за {item.price}₽",
                "",
                "Если меня нет на месте, напишите команду !продавец",
            ],
        },
        "deal_sent": {
            "enabled": False,
            "text": [
                "✅ Выполнение заказа подтверждено! Если возникли вопросы — напишите в этом чате."
            ],
        },
        "deal_confirmed": {
            "enabled": False,
            "text": [
                "🌟 Спасибо за успешную сделку! Буду рад отзыву. Жду вас снова!"
            ],
        },
        "deal_refunded": {
            "enabled": False,
            "text": [
                "📦 По заказу оформлен возврат. Надеюсь увидеть вас в магазине снова!"
            ],
        },
        "deal_has_problem": {
            "enabled": False,
            "text": [
                "🙏 Напишите, пожалуйста, с какой проблемой вы столкнулись — постараюсь быстро помочь.",
                "",
                "❗ Чтобы позвать продавца, отправьте !продавец",
            ],
        },
        "new_review": {
            "enabled": False,
            "text": [
                "✨ Спасибо за {review_rating}⭐ отзыв! Рад, что всё прошло отлично."
            ],
        },
    },
)

CUSTOM_COMMANDS = SettingsFile(
    name="custom_commands",
    path="bot_settings/custom_commands.json",
    need_restore=False,
    default={
        "!помощь": [
            "📌 Доступные команды:",
            "• !продавец — позвать продавца",
            "• !гарантия — условия гарантии",
        ],
        "!гарантия": [
            "🛡️ Гарантия действует на момент выдачи товара. При проблеме сразу напишите в этот чат!",
        ],
    },
)

AUTO_DELIVERIES = SettingsFile(
    name="auto_deliveries",
    path="bot_settings/auto_deliveries.json",
    need_restore=False,
    default=[],
)

AUTO_RESTORE_ITEMS = SettingsFile(
    name="auto_restore_items",
    path="bot_settings/auto_restore_items.json",
    need_restore=False,
    default={"included": [], "excluded": []},
)

AUTO_COMPLETE_DEALS = SettingsFile(
    name="auto_complete_deals",
    path="bot_settings/auto_complete_deals.json",
    need_restore=False,
    default={"included": [], "excluded": []},
)

AUTO_BUMP_ITEMS = SettingsFile(
    name="auto_bump_items",
    path="bot_settings/auto_bump_items.json",
    need_restore=False,
    default={"included": [], "excluded": []},
)

FAST_REPLIES = SettingsFile(
    name="fast_replies",
    path="bot_settings/fast_replies.json",
    need_restore=False,
    default=[
        "Здравствуйте! Сейчас проверю и отвечу вам.",
        "Товар отправлен, проверьте, пожалуйста, и подтвердите заказ.",
        "Спасибо за покупку! Буду благодарен за отзыв ⭐",
    ],
)

DATA = [
    CONFIG,
    MESSAGES,
    CUSTOM_COMMANDS,
    AUTO_DELIVERIES,
    AUTO_RESTORE_ITEMS,
    AUTO_COMPLETE_DEALS,
    AUTO_BUMP_ITEMS,
    FAST_REPLIES,
]


@dataclass
class DataFile:
    name: str
    path: str
    default: list | dict


INITIALIZED_USERS = DataFile("initialized_users", "bot_data/initialized_users.json", [])
SAVED_ITEMS = DataFile("saved_items", "bot_data/saved_items.json", [])
CACHED_ORDERS = DataFile("cached_orders", "bot_data/cached_orders.json", {})
PROFILES = DataFile("profiles", "bot_data/profiles.json", [])
WAREHOUSE = DataFile("warehouse", "bot_data/warehouse.json", {})

RUNTIME_DATA = [INITIALIZED_USERS, SAVED_ITEMS, CACHED_ORDERS, PROFILES, WAREHOUSE]


def validate_config(config: Any, default: Any) -> bool:
    if not isinstance(config, dict) or not isinstance(default, dict):
        return False
    for key, value in default.items():
        if key not in config:
            return False
        if type(config[key]) is not type(value):
            return False
        if isinstance(value, dict) and not validate_config(config[key], value):
            return False
    return True


def restore_config(config: dict, default: dict) -> dict:
    restored = copy.deepcopy(config) if isinstance(config, dict) else {}

    def _merge(target: dict, template: dict) -> dict:
        for key, value in template.items():
            if key not in target or type(target[key]) is not type(value):
                target[key] = copy.deepcopy(value)
            elif isinstance(value, dict) and isinstance(target[key], dict):
                _merge(target[key], value)
        for key in list(target.keys()):
            if key not in template:
                del target[key]
        return target

    return _merge(restored, default)


def _is_retryable_io_error(exc: OSError) -> bool:
    return isinstance(exc, PermissionError) or getattr(exc, "winerror", None) in (5, 32)


def _atomic_write_json(abs_path: str, payload: list | dict) -> None:
    folder = os.path.dirname(abs_path)
    with _JSON_IO_LOCK:
        os.makedirs(folder, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(dir=folder, suffix=".tmp", prefix=".pw_")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=4, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            for attempt in range(20):
                try:
                    os.replace(tmp_path, abs_path)
                    break
                except OSError as exc:
                    if _is_retryable_io_error(exc) and attempt < 19:
                        time.sleep(min(0.015 * (attempt + 1), 0.1))
                        continue
                    raise
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass


def _read_or_create_json(
    path: str,
    default: list | dict,
    need_restore: bool = False,
) -> list | dict:
    abs_path = resolve_path(path)
    folder = os.path.dirname(abs_path)
    with _JSON_IO_LOCK:
        os.makedirs(folder, exist_ok=True)
        try:
            loaded = None
            for attempt in range(20):
                try:
                    with open(abs_path, "r", encoding="utf-8") as f:
                        loaded = json.load(f)
                    break
                except OSError as exc:
                    if _is_retryable_io_error(exc) and attempt < 19:
                        time.sleep(min(0.015 * (attempt + 1), 0.1))
                        continue
                    raise
            if isinstance(default, dict) and need_restore and not validate_config(loaded, default):
                loaded = restore_config(loaded, default)
                _atomic_write_json(abs_path, loaded)
            return loaded
        except (FileNotFoundError, json.JSONDecodeError):
            data_copy = copy.deepcopy(default)
            _atomic_write_json(abs_path, data_copy)
            return data_copy


class Settings:
    @staticmethod
    def get(name: str, data: list[SettingsFile] = DATA) -> dict | list | None:
        item = next((f for f in data if f.name == name), None)
        if not item:
            return None
        return _read_or_create_json(item.path, item.default, item.need_restore)

    @staticmethod
    def set(name: str, new: list | dict, data: list[SettingsFile] = DATA) -> None:
        item = next((f for f in data if f.name == name), None)
        if not item:
            return
        _atomic_write_json(resolve_path(item.path), new)


class Data:
    @staticmethod
    def get(name: str, data: list[DataFile] = RUNTIME_DATA) -> dict | list | None:
        item = next((f for f in data if f.name == name), None)
        if not item:
            return None
        return _read_or_create_json(item.path, item.default, need_restore=False)

    @staticmethod
    def set(name: str, new: list | dict, data: list[DataFile] = RUNTIME_DATA) -> None:
        item = next((f for f in data if f.name == name), None)
        if not item:
            return
        _atomic_write_json(resolve_path(item.path), new)
