from __future__ import annotations

import base64
import json
import os
import random
import re
import string
import time
from collections import Counter
from datetime import datetime, timedelta
from logging import getLogger

import curl_cffi
import pytz
import requests

from engine.config import Data, Settings

logger = getLogger("wavedesk.utils")


def strip_html(text: str | None) -> str:
    return re.sub(r"<[^>]+>", "", text or "")


def normalize_cookie_input(raw: str) -> str:
    """Normalizes Header String or Cookie-Editor JSON into a semicolon cookie string."""
    raw = (raw or "").strip()
    if not raw:
        return ""

    if raw.startswith("[") or raw.startswith("{"):
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            parsed = parsed.get("cookies", [parsed])
        if not isinstance(parsed, list):
            return ""
        parts = []
        for cookie in parsed:
            if not isinstance(cookie, dict):
                continue
            name = str(cookie.get("name", "")).strip()
            value = str(cookie.get("value", "")).strip()
            domain = str(cookie.get("domain", "")).lower()
            if not name or not value:
                continue
            if domain and "playerok.com" not in domain:
                continue
            parts.append(f"{name}={value}")
        return "; ".join(parts)

    return raw.replace("\r", "").replace("\n", "").strip()


def parse_cookies_dict(cookie_str: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for part in (cookie_str or "").split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        k, v = k.strip(), v.strip()
        if k and v:
            result[k] = v
    return result


def is_token_valid(token: str) -> bool:
    if not token or not re.match(r"^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$", token):
        return False
    try:
        for part in token.split("."):
            padding = "=" * (-len(part) % 4)
            base64.urlsafe_b64decode(part + padding)
        return True
    except Exception:
        return False


def is_cookies_valid(cookie_str: str) -> bool:
    cookies = parse_cookies_dict(cookie_str)
    if not cookies:
        return False
    token = cookies.get("token", "")
    return is_token_valid(token)


def mask_cookie(cookie_str: str) -> str:
    cookies = parse_cookies_dict(cookie_str)
    tok = cookies.get("token", "")
    if len(tok) > 16:
        return f"{tok[:8]}...{tok[-6:]} ({len(cookies)} cookies)"
    return f"{len(cookies)} cookies"


def is_user_agent_valid(ua: str) -> bool:
    if not ua or not (10 <= len(ua) <= 512):
        return False
    allowed = string.ascii_letters + string.digits + string.punctuation + " "
    return all(c in allowed for c in ua)


def normalize_proxy(proxy: str) -> str:
    proxy = (proxy or "").strip()
    proxy = proxy.replace("https://", "").replace("http://", "")
    if proxy.count(":") == 3 and "@" not in proxy:
        ip, port, user, passwd = proxy.split(":")
        proxy = f"{user}:{passwd}@{ip}:{port}"
    return proxy


def is_proxy_valid(proxy: str) -> bool:
    if not proxy:
        return True
    ip_pat = r"(?:25[0-5]|2[0-4]\d|1\d{2}|[1-9]?\d)"
    p1 = re.compile(rf"^{ip_pat}\.{ip_pat}\.{ip_pat}\.{ip_pat}:(\d+)$")
    p2 = re.compile(rf"^[^:@]+:[^:@]+@{ip_pat}\.{ip_pat}\.{ip_pat}\.{ip_pat}:(\d+)$")
    m = p1.match(proxy) or p2.match(proxy)
    if not m:
        return False
    port = int(m.group(1))
    return 1 <= port <= 65535


def is_proxy_working(proxy: str, test_url: str = "https://playerok.com", timeout: int = 8) -> bool:
    if not proxy:
        return True
    proxies = {"http": f"http://{proxy}", "https": f"http://{proxy}"}
    try:
        resp = requests.get(test_url, proxies=proxies, timeout=timeout)
        return resp.status_code < 404
    except Exception:
        return False


def mask_proxy(proxy: str) -> str:
    if not proxy:
        return "Без прокси"
    if "@" in proxy:
        creds, host = proxy.split("@", 1)
        user = creds.split(":", 1)[0]
        return f"{user[:3]}***@{host}"
    return proxy


def patch_requests() -> None:
    if getattr(curl_cffi.Session.request, "_pw_patched", False):
        return
    orig_request = curl_cffi.Session.request

    def _request(self, method, url, **kwargs):
        statuses = {429: "Too Many Requests", 502: "Bad Gateway", 503: "Service Unavailable"}
        for attempt in range(4):
            resp = orig_request(self, method, url, **kwargs)
            head = (resp.text or "")[:1200].lower()
            err = None
            if resp.status_code in statuses:
                err = statuses[resp.status_code]
            else:
                for msg in statuses.values():
                    if msg.lower() in head:
                        err = msg
                        break
            if not err:
                return resp
            retry_hdr = resp.headers.get("Retry-After")
            try:
                delay = float(retry_hdr) if retry_hdr else min(45.0, 4.0 * (2 ** attempt))
            except Exception:
                delay = min(45.0, 4.0 * (2 ** attempt))
            delay += random.uniform(0.2, 0.7)
            logger.debug(f"{url} — {err}. Повтор через {delay:.1f} сек.")
            time.sleep(delay)
        return resp

    _request._pw_patched = True  # type: ignore[attr-defined]
    curl_cffi.Session.request = _request  # type: ignore[method-assign]


def format_iso_msk(iso_dt: str | None) -> str:
    if not iso_dt:
        return "-"
    try:
        if iso_dt.endswith("Z"):
            iso_dt = iso_dt[:-1] + "+00:00"
        dt = datetime.fromisoformat(iso_dt)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=pytz.UTC)
        return dt.astimezone(pytz.timezone("Europe/Moscow")).strftime("%d.%m %H:%M")
    except Exception:
        return str(iso_dt)[:16]


def get_clipboard_text() -> str:
    try:
        import pyperclip
        return pyperclip.paste() or ""
    except Exception:
        return ""


def get_stats(cached_orders: dict | None = None) -> dict:
    if cached_orders is None:
        cached_orders = Data.get("cached_orders") or {}

    msk = pytz.timezone("Europe/Moscow")
    now = datetime.now(msk)
    periods = {
        "day": now - timedelta(days=1),
        "week": now - timedelta(days=7),
        "month": now - timedelta(days=30),
        "all": None,
    }

    def _parse_dt(s: str) -> datetime:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = msk.localize(dt)
        return dt

    orders_list = list(cached_orders.values())
    result = {}
    for key, since in periods.items():
        if since is None:
            subset = orders_list
        else:
            subset = [o for o in orders_list if _parse_dt(o["date"]) >= since]
        active = [
            o for o in subset
            if not o["status"].startswith("CONFIRMED") and not o["status"].startswith("ROLLED_BACK")
        ]
        completed = [o for o in subset if o["status"].startswith("CONFIRMED")]
        refunded = [o for o in subset if o["status"].startswith("ROLLED_BACK")]
        profit = round(sum(float(o.get("price") or 0) for o in completed), 2)
        net_revenue = round(sum(float(o.get("net_price") or (float(o.get("price") or 0) * 0.94)) for o in completed), 2)
        cost = round(sum(float(o.get("cost") or 0) for o in completed), 2)
        net_profit = round(net_revenue - cost, 2)
        roi_pct = round((net_profit / cost) * 100.0, 1) if cost > 0 else None
        best = Counter(o.get("item_name", "-") for o in subset).most_common(1)[0][0] if subset else "-"
        result[key] = {
            "orders": len(subset),
            "active": len(active),
            "completed": len(completed),
            "refunded": len(refunded),
            "profit": profit,
            "net_revenue": net_revenue,
            "cost": cost,
            "net_profit": net_profit,
            "roi_pct": roi_pct,
            "best": best,
        }
    return result


def save_profile_snapshot(username: str, cookies: str, user_agent: str, proxy: str) -> None:
    profiles: list[dict] = Data.get("profiles") or []
    now_str = datetime.now().strftime("%d.%m.%Y %H:%M")
    existing = next((p for p in profiles if p.get("username") == username), None)
    entry = {
        "username": username,
        "cookies": cookies,
        "user_agent": user_agent,
        "proxy": proxy,
        "last_login": now_str,
    }
    if existing:
        existing.update(entry)
    else:
        profiles.insert(0, entry)
    Data.set("profiles", profiles)

    config = Settings.get("config")
    config["playerok"]["api"]["cookies"] = cookies
    config["playerok"]["api"]["user_agent"] = user_agent
    config["playerok"]["api"]["proxy"] = proxy
    Settings.set("config", config)
