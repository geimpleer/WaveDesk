from __future__ import annotations

import base64
import copy
import json
import os
import random
import re
import socket
import string
import threading
import time
from collections import Counter
from datetime import datetime, timedelta
from logging import getLogger

import curl_cffi
import pytz
import requests

from engine.config import Data, Settings

logger = getLogger("wavedesk.utils")
_cached_orders_lock = threading.RLock()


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


def read_cached_orders() -> dict:
    with _cached_orders_lock:
        raw = Data.get("cached_orders")
        return copy.deepcopy(raw) if isinstance(raw, dict) else {}


def upsert_cached_order(order_id: str, entry: dict) -> dict:
    with _cached_orders_lock:
        raw = Data.get("cached_orders")
        orders = copy.deepcopy(raw) if isinstance(raw, dict) else {}
        orders[str(order_id)] = copy.deepcopy(dict(entry))
        Data.set("cached_orders", orders)
        return orders


def update_cached_order_fields(order_id: str, patch: dict) -> None:
    with _cached_orders_lock:
        raw = Data.get("cached_orders")
        orders = copy.deepcopy(raw) if isinstance(raw, dict) else {}
        key = str(order_id)
        if key in orders and isinstance(orders[key], dict):
            orders[key].update(copy.deepcopy(patch))
            Data.set("cached_orders", orders)


def is_funpay_key_valid(key: str) -> bool:
    s = (key or "").strip()
    if len(s) < 16 or len(s) > 256:
        return False
    return bool(re.fullmatch(r"[A-Za-z0-9._-]+", s))


def mask_secret(val: str) -> str:
    s = (val or "").strip()
    if not s:
        return ""
    if len(s) < 6:
        return "*" * len(s)
    if len(s) < 12:
        return f"{s[:2]}***{s[-2:]}"
    return f"{s[:4]}...{s[-4:]}"


def get_lan_ipv4_addresses() -> list[str]:
    ips: list[str] = []

    def _add(ip: str) -> None:
        ip = (ip or "").strip()
        if not ip or ip.startswith("127.") or ip.startswith("169.254.") or ip == "0.0.0.0":
            return
        if ip not in ips:
            ips.append(ip)

    for target in ("8.8.8.8", "1.1.1.1", "192.168.1.1", "10.0.0.1"):
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(0.2)
            sock.connect((target, 80))
            _add(sock.getsockname()[0])
        except Exception:
            pass
        finally:
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass

    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            _add(info[4][0])
    except Exception:
        pass

    return ips


# --- Pure-Python ISO/IEC 18004 QR Code Generator (Byte mode, Versions 1-6) ---
_QR_GF_EXP = [0] * 512
_QR_GF_LOG = [0] * 256
_qr_x = 1
for _qr_i in range(255):
    _QR_GF_EXP[_qr_i] = _qr_x
    _QR_GF_LOG[_qr_x] = _qr_i
    _qr_x <<= 1
    if _qr_x & 0x100:
        _qr_x ^= 0x11D
for _qr_i in range(255, 512):
    _QR_GF_EXP[_qr_i] = _QR_GF_EXP[_qr_i - 255]

# (version, ecc_level, ecc_bits, max_bytes, total_data_cw, num_blocks, data_cw_per_block, ecc_cw_per_block)
_QR_SPECS = [
    (1, "M", 0b00, 14, 16, 1, 16, 10),
    (2, "M", 0b00, 26, 28, 1, 28, 16),
    (3, "M", 0b00, 42, 44, 1, 44, 26),
    (4, "M", 0b00, 62, 64, 2, 32, 18),
    (5, "M", 0b00, 84, 86, 2, 43, 24),
    (6, "M", 0b00, 106, 108, 4, 27, 16),
    (6, "L", 0b01, 134, 136, 2, 68, 18),
]


def _qr_gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _QR_GF_EXP[_QR_GF_LOG[a] + _QR_GF_LOG[b]]


def _qr_rs_gen(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        root = _QR_GF_EXP[i]
        nxt = [0] * (len(poly) + 1)
        for j, coef in enumerate(poly):
            nxt[j] ^= coef
            nxt[j + 1] ^= _qr_gf_mul(coef, root)
        poly = nxt
    return poly


def _qr_rs_encode(data: list[int], ecc_len: int) -> list[int]:
    gen = _qr_rs_gen(ecc_len)
    rem = list(data) + [0] * ecc_len
    for i in range(len(data)):
        coef = rem[i]
        if coef != 0:
            for j in range(1, len(gen)):
                rem[i + j] ^= _qr_gf_mul(gen[j], coef)
    return rem[len(data):]


def _qr_format_bits(ecc_bits: int, mask_id: int) -> int:
    data = (ecc_bits << 3) | mask_id
    rem = data << 10
    gen = 0x537
    for bit in range(14, 9, -1):
        if rem & (1 << bit):
            rem ^= gen << (bit - 10)
    return ((data << 10) | rem) ^ 0x5412


def _qr_penalty(mat: list[list[int]]) -> int:
    n = len(mat)
    score = 0
    # Rule 1: 5+ consecutive same color in row/col
    for r in range(n):
        run = 1
        for c in range(1, n):
            if mat[r][c] == mat[r][c - 1]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)
    for c in range(n):
        run = 1
        for r in range(1, n):
            if mat[r][c] == mat[r - 1][c]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)
    # Rule 2: 2x2 blocks
    for r in range(n - 1):
        for c in range(n - 1):
            v = mat[r][c]
            if v == mat[r][c + 1] == mat[r + 1][c] == mat[r + 1][c + 1]:
                score += 3
    # Rule 3: finder-like pattern 1011101 + 4 zeros
    pat1 = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0]
    pat2 = [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1]
    for r in range(n):
        row = mat[r]
        for c in range(n - 10):
            sl = row[c:c + 11]
            if sl == pat1 or sl == pat2:
                score += 40
    for c in range(n):
        for r in range(n - 10):
            sl = [mat[r + k][c] for k in range(11)]
            if sl == pat1 or sl == pat2:
                score += 40
    # Rule 4: dark ratio
    dark = sum(sum(row) for row in mat)
    pct = (dark * 100) // (n * n)
    prev_m = abs(pct - (pct % 5) - 50) // 5
    next_m = abs(pct + (5 - (pct % 5)) - 50) // 5
    score += min(prev_m, next_m) * 10
    return score


def generate_qr_svg(text: str) -> str:
    """Generates a deterministic, scannable ISO 18004 QR code SVG (Byte mode, V1-V6)."""
    raw_bytes = (text or "").encode("utf-8")
    spec = next((s for s in _QR_SPECS if len(raw_bytes) <= s[3]), None)
    if spec is None:
        raw_bytes = raw_bytes[: _QR_SPECS[-1][3]]
        spec = _QR_SPECS[-1]

    version, _lvl, ecc_bits, _cap, total_data_cw, num_blocks, data_cw_blk, ecc_cw_blk = spec
    size = version * 4 + 17

    # Encode bit stream (Mode 0100 + 8-bit length + UTF-8 bytes)
    bits: list[int] = []

    def _push(val: int, width: int) -> None:
        for b in range(width - 1, -1, -1):
            bits.append((val >> b) & 1)

    _push(0b0100, 4)
    _push(len(raw_bytes), 8)
    for byte in raw_bytes:
        _push(byte, 8)

    max_bits = total_data_cw * 8
    term = min(4, max_bits - len(bits))
    bits.extend([0] * term)
    while len(bits) % 8 != 0:
        bits.append(0)
    data_cws = [
        int("".join(str(b) for b in bits[i:i + 8]), 2)
        for i in range(0, len(bits), 8)
    ]
    pad_bytes = (0xEC, 0x11)
    pad_idx = 0
    while len(data_cws) < total_data_cw:
        data_cws.append(pad_bytes[pad_idx % 2])
        pad_idx += 1

    # Split into blocks, compute RS ECC, interleave
    data_blocks: list[list[int]] = []
    ecc_blocks: list[list[int]] = []
    for b_idx in range(num_blocks):
        blk = data_cws[b_idx * data_cw_blk : (b_idx + 1) * data_cw_blk]
        data_blocks.append(blk)
        ecc_blocks.append(_qr_rs_encode(blk, ecc_cw_blk))

    codewords: list[int] = []
    for i in range(data_cw_blk):
        for blk in data_blocks:
            codewords.append(blk[i])
    for i in range(ecc_cw_blk):
        for blk in ecc_blocks:
            codewords.append(blk[i])

    stream_bits: list[int] = []
    for cw in codewords:
        for b in range(7, -1, -1):
            stream_bits.append((cw >> b) & 1)
    if version >= 2:
        stream_bits.extend([0] * 7)

    # Build base matrix & reserved mask
    base = [[0] * size for _ in range(size)]
    reserved = [[False] * size for _ in range(size)]

    def _set_func(r: int, c: int, val: int) -> None:
        if 0 <= r < size and 0 <= c < size:
            base[r][c] = val
            reserved[r][c] = True

    def _draw_finder(r0: int, c0: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                rr, cc = r0 + dr, c0 + dc
                if not (0 <= rr < size and 0 <= cc < size):
                    continue
                if dr in (-1, 7) or dc in (-1, 7):
                    _set_func(rr, cc, 0)
                elif dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4):
                    _set_func(rr, cc, 1)
                else:
                    _set_func(rr, cc, 0)

    _draw_finder(0, 0)
    _draw_finder(0, size - 7)
    _draw_finder(size - 7, 0)

    if version >= 2:
        ac = size - 7
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                val = 1 if (abs(dr) == 2 or abs(dc) == 2 or (dr == 0 and dc == 0)) else 0
                _set_func(ac + dr, ac + dc, val)

    for i in range(8, size - 8):
        val = 1 if i % 2 == 0 else 0
        if not reserved[6][i]:
            _set_func(6, i, val)
        if not reserved[i][6]:
            _set_func(i, 6, val)

    _set_func(4 * version + 9, 8, 1)

    # Reserve format info cells
    for i in range(9):
        if i != 6:
            reserved[8][i] = True
            reserved[i][8] = True
    for i in range(8):
        reserved[8][size - 1 - i] = True
    for i in range(7):
        reserved[size - 1 - i][8] = True

    # Place data bits
    bit_idx = 0
    col = size - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for c_off in (0, 1):
                cc = col - c_off
                if not reserved[r][cc]:
                    bit = stream_bits[bit_idx] if bit_idx < len(stream_bits) else 0
                    base[r][cc] = bit
                    bit_idx += 1
        col -= 2
        upward = not upward

    # Evaluate all 8 mask patterns
    mask_fns = [
        lambda r, c: (r + c) % 2 == 0,
        lambda r, c: r % 2 == 0,
        lambda r, c: c % 3 == 0,
        lambda r, c: (r + c) % 3 == 0,
        lambda r, c: (r // 2 + c // 3) % 2 == 0,
        lambda r, c: ((r * c) % 2 + (r * c) % 3) == 0,
        lambda r, c: (((r * c) % 2 + (r * c) % 3) % 2) == 0,
        lambda r, c: (((r + c) % 2 + (r * c) % 3) % 2) == 0,
    ]

    best_mat = None
    best_score = 10**9
    for mask_id, mfn in enumerate(mask_fns):
        cand = [list(row) for row in base]
        for r in range(size):
            for c in range(size):
                if not reserved[r][c] and mfn(r, c):
                    cand[r][c] ^= 1
        fmt = _qr_format_bits(ecc_bits, mask_id)
        # Place format bits (MSB 14 .. LSB 0)
        f_bits = [(fmt >> i) & 1 for i in range(14, -1, -1)]
        # Copy 1: around top-left finder
        coords1 = [
            (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
            (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
        ]
        # Copy 2: bottom-left & top-right
        coords2 = [
            (size - 1, 8), (size - 2, 8), (size - 3, 8), (size - 4, 8),
            (size - 5, 8), (size - 6, 8), (size - 7, 8),
            (8, size - 8), (8, size - 7), (8, size - 6), (8, size - 5),
            (8, size - 4), (8, size - 3), (8, size - 2), (8, size - 1),
        ]
        for idx_f, (fr, fc) in enumerate(coords1):
            cand[fr][fc] = f_bits[idx_f]
        for idx_f, (fr, fc) in enumerate(coords2):
            cand[fr][fc] = f_bits[idx_f]

        sc = _qr_penalty(cand)
        if sc < best_score:
            best_score = sc
            best_mat = cand

    quiet = 4
    total = size + quiet * 2
    rects = []
    for r in range(size):
        row = best_mat[r]
        c = 0
        while c < size:
            if row[c]:
                start_c = c
                while c < size and row[c]:
                    c += 1
                rects.append(f"M{start_c + quiet},{r + quiet}h{c - start_c}v1h-{c - start_c}z")
            else:
                c += 1
    path_d = "".join(rects)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} {total}" '
        f'width="220" height="220" shape-rendering="crispEdges" role="img" aria-label="QR code">'
        f'<rect width="{total}" height="{total}" fill="#ffffff"/>'
        f'<path d="{path_d}" fill="#0f172a"/>'
        f'</svg>'
    )


def get_stats(cached_orders: dict | None = None, platform: str | None = None) -> dict:
    if cached_orders is None:
        cached_orders = read_cached_orders()

    msk = pytz.timezone("Europe/Moscow")
    now = datetime.now(msk)
    periods = {
        "day": now - timedelta(days=1),
        "week": now - timedelta(days=7),
        "month": now - timedelta(days=30),
        "all": None,
    }

    def _parse_dt(s: str) -> datetime:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = msk.localize(dt)
        return dt

    orders_list = list(cached_orders.values())
    if platform and platform != "all":
        orders_list = [o for o in orders_list if o.get("platform", "playerok") == platform]

    result = {}
    for key, since in periods.items():
        if since is None:
            subset = orders_list
        else:
            subset = [o for o in orders_list if _parse_dt(o["date"]) >= since]
        active = [
            o for o in subset
            if not str(o.get("status", "")).startswith("CONFIRMED")
            and not str(o.get("status", "")).startswith("ROLLED_BACK")
        ]
        completed = [o for o in subset if str(o.get("status", "")).startswith("CONFIRMED")]
        refunded = [o for o in subset if str(o.get("status", "")).startswith("ROLLED_BACK")]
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
