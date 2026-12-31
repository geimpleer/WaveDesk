from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from typing import Any

from engine.config import Settings


def get_telegram_config() -> dict[str, Any]:
    cfg = Settings.get("config") or {}
    extras = cfg.get("extras") or {}
    tg = extras.get("telegram_notify") or {}
    return {
        "enabled": bool(tg.get("enabled", False)),
        "bot_token": str(tg.get("bot_token") or "").strip(),
        "chat_id": str(tg.get("chat_id") or "").strip(),
        "on_deal": bool(tg.get("on_deal", True)),
        "on_delivery": bool(tg.get("on_delivery", True)),
        "on_low_stock": bool(tg.get("on_low_stock", True)),
        "on_message": bool(tg.get("on_message", False)),
    }


def send_telegram_message(
    bot_token: str,
    chat_id: str,
    text: str,
    timeout: float = 6.0,
) -> tuple[bool, str]:
    token = (bot_token or "").strip()
    cid = (chat_id or "").strip()
    if not token or ":" not in token:
        return False, "Укажите корректный Bot Token (формат 123456:ABC...)"
    if not cid:
        return False, "Укажите Chat ID получателя"

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps({
        "chat_id": cid,
        "text": text,
        "disable_web_page_preview": True,
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("ok"):
                return True, "Уведомление отправлено в Telegram"
            return False, str(data.get("description") or "Telegram API вернул ошибку")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode("utf-8"))
            return False, str(body.get("description") or f"HTTP {e.code}")
        except Exception:
            return False, f"HTTP {e.code}"
    except Exception as e:
        return False, f"Ошибка сети Telegram: {e}"


def dispatch_telegram_event(event_kind: str, text: str) -> bool:
    """Fires a non-blocking Telegram notification if configured and enabled for event_kind."""
    tg = get_telegram_config()
    if not tg["enabled"] or not tg["bot_token"] or not tg["chat_id"]:
        return False
    flag_map = {
        "deal": "on_deal",
        "delivery": "on_delivery",
        "low_stock": "on_low_stock",
        "message": "on_message",
    }
    flag_key = flag_map.get(event_kind)
    if flag_key and not tg.get(flag_key, False):
        return False

    def _worker():
        send_telegram_message(tg["bot_token"], tg["chat_id"], text)

    threading.Thread(target=_worker, daemon=True, name="wavedesk-tg-notify").start()
    return True
