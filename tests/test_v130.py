from __future__ import annotations

import concurrent.futures
import copy
import json
import os
import re
import sys
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import __init__ as app_pkg
import backend.server as srv_mod
from backend.server import create_server
from engine.config import DATA, RUNTIME_DATA, Data, Settings
from engine.utils import generate_qr_svg, get_stats, read_cached_orders, upsert_cached_order


class _NoRedirectHandler(urllib.request.HTTPErrorProcessor):
    def http_response(self, request, response):
        return response

    https_response = http_response


class WaveDeskV130Tests(unittest.TestCase):
    def setUp(self):
        self._saved_settings = {f.name: copy.deepcopy(Settings.get(f.name)) for f in DATA}
        self._saved_data = {f.name: copy.deepcopy(Data.get(f.name)) for f in RUNTIME_DATA}

        # Clean isolated state for tests
        cfg = copy.deepcopy(self._saved_settings["config"])
        cfg["network"] = {"lan_enabled": False, "port": 18420, "require_pin": True, "pin": ""}
        cfg["ui"]["perf_mode"] = "auto"
        cfg["marketplaces"]["active"] = "playerok"
        Settings.set("config", cfg)
        Data.set("warehouse", {})
        Data.set("cached_orders", {})

        self.stop_ev = threading.Event()
        self.httpd, self.ctrl, self.port = create_server(port=0, on_shutdown=self.stop_ev.set)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.port}"
        self._opener = urllib.request.build_opener(_NoRedirectHandler())

    def tearDown(self):
        try:
            self.ctrl.shutdown()
        finally:
            self.httpd.shutdown()
            self.httpd.server_close()
            for name, val in self._saved_settings.items():
                Settings.set(name, val)
            for name, val in self._saved_data.items():
                Data.set(name, val)

    def _req(
        self,
        path: str,
        payload: dict | None = None,
        binary: bool = False,
        base_url: str | None = None,
        headers: dict[str, str] | None = None,
    ):
        url = (base_url or self.base) + path
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req_headers = {"Content-Type": "application/json"}
        if headers:
            req_headers.update(headers)
        req = urllib.request.Request(
            url,
            data=data,
            method="POST" if payload is not None else "GET",
            headers=req_headers,
        )
        resp = self._opener.open(req, timeout=8)
        try:
            raw = resp.read()
            body = raw if binary else raw.decode("utf-8")
            return resp.status, dict(resp.headers.items()), body
        finally:
            resp.close()

    def _req_json(
        self,
        path: str,
        payload: dict | None = None,
        base_url: str | None = None,
        headers: dict[str, str] | None = None,
    ):
        st, hdrs, body = self._req(path, payload=payload, base_url=base_url, headers=headers)
        return st, hdrs, json.loads(body)

    # 1. Version & Static/PWA Contracts
    def test_version_and_static_pwa_contracts(self):
        self.assertRegex(app_pkg.VERSION, r"^1\.\d+\.\d+$")

        st, _, health = self._req_json("/api/health")
        self.assertEqual(st, 200)
        self.assertTrue(health["ok"])
        self.assertEqual(health["version"], app_pkg.VERSION)

        st, _, auth = self._req_json("/api/auth/status")
        self.assertEqual(st, 200)
        self.assertEqual(auth["version"], app_pkg.VERSION)

        st, _, html = self._req("/")
        self.assertEqual(st, 200)
        major_minor = "v" + ".".join(app_pkg.VERSION.split(".")[:2])
        for marker in (
            major_minor,
            "manifest.webmanifest",
            "/icon.png",
            "lan-pin-backdrop",
            "mp-connect-backdrop",
            "lan-qr-backdrop",
            "mobile-bottom-nav",
            "sidebar-drawer",
        ):
            self.assertIn(marker, html)

        st, hdrs, manifest_raw = self._req("/manifest.webmanifest")
        self.assertEqual(st, 200)
        ct_manifest = next((v for k, v in hdrs.items() if k.lower() == "content-type"), "")
        self.assertIn("application/manifest+json", ct_manifest)
        manifest = json.loads(manifest_raw)
        self.assertEqual(manifest.get("display"), "standalone")
        self.assertTrue(any(ic.get("src") == "/icon.png" for ic in manifest.get("icons", [])))

        st, hdrs, icon_bytes = self._req("/icon.png", binary=True)
        self.assertEqual(st, 200)
        ct_icon = next((v for k, v in hdrs.items() if k.lower() == "content-type"), "")
        self.assertIn("image/png", ct_icon)
        self.assertTrue(icon_bytes.startswith(b"\x89PNG"))

        st, _, sw_js = self._req("/sw.js")
        self.assertEqual(st, 200)
        self.assertIn("/api/", sw_js)
        self.assertIn("/api/keepalive", sw_js)

        st, _, css = self._req("/styles.css")
        self.assertEqual(st, 200)
        for theme in ("obsidian", "terminal", "light", "emerald"):
            self.assertIn(f'data-theme="{theme}"', css)
        self.assertIn("360px", css)
        self.assertIn("@media (max-width: 860px)", css)
        self.assertIn("font-size: 16px", css)
        self.assertIn('data-perf="lite"', css)

        st, _, app_js = self._req("/app.js")
        self.assertEqual(st, 200)
        external_urls = re.findall(r'https?://[^\s"\'`]+', app_js)
        cdn_urls = [u for u in external_urls if "discord.gift" not in u]
        self.assertEqual(cdn_urls, [], f"Unexpected external CDN/URLs in app.js: {cdn_urls}")

    # 2. Multi-Marketplace: Funpay-only & GGSEL-only full sales cycle
    def test_funpay_only_full_sales_cycle(self):
        self.assertIsNone(self.ctrl.engine)

        st, _, conn = self._req_json("/api/marketplaces/connect", {"platform": "funpay", "mode": "demo"})
        self.assertEqual(st, 200)
        self.assertTrue(conn["ok"])
        self.assertEqual(conn["active_platform"], "funpay")
        self.assertIsNone(self.ctrl.engine)

        _, _, auth = self._req_json("/api/auth/status")
        self.assertTrue(auth["authenticated"])
        self.assertEqual(auth["active_platform"], "funpay")

        st, _, dash = self._req_json("/api/dashboard")
        self.assertEqual(st, 200)
        self.assertEqual(dash["account"]["platform"], "funpay")
        self.assertIn("stats", dash)

        # Configure warehouse stock for Steam Random Key
        self._req_json("/api/warehouse/shelf/save", {
            "id": "shelf-fp-keys",
            "name": "Funpay Keys",
            "kind": "keys",
            "match_phrases": ["steam random", "steam key"],
            "unit_cost": 40.0,
            "delivery_template": "Заказ #{deal_id} для {buyer}: {payload}",
        })
        self._req_json("/api/warehouse/ingest", {
            "raw_text": "FPK11-FPK22-FPK33\nFPK44-FPK55-FPK66\nFPK77-FPK88-FPK99",
            "target_shelf_id": "shelf-fp-keys",
        })

        # Items CRUD / toggle / restore / bump / market-check
        st, _, items_res = self._req_json("/api/items?status=APPROVED")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(len(items_res["items"]), 2)
        first_id = items_res["items"][0]["id"]

        st, _, created = self._req_json("/api/items/create", {
            "name": "Steam Random Key Test",
            "price": 220,
            "description": "Fast delivery",
        })
        self.assertEqual(st, 200)
        self.assertTrue(created["ok"])
        cid = created["id"]

        st, _, upd = self._req_json("/api/items/update", {
            "item_id": cid,
            "name": "Steam Random Key Updated",
            "price": 240,
            "description": "Updated",
        })
        self.assertEqual(st, 200)
        self.assertTrue(upd["ok"])

        st, _, deleted = self._req_json("/api/items/delete", {"item_id": cid})
        self.assertEqual(st, 200)
        self.assertTrue(deleted["ok"])

        st, _, bumped = self._req_json("/api/items/bump", {"item_id": first_id})
        self.assertEqual(st, 200)
        self.assertTrue(bumped["ok"])

        st, _, restored = self._req_json("/api/items/restore", {"item_id": "FP-103"})
        self.assertEqual(st, 200)
        self.assertTrue(restored["ok"])

        st, _, mkt = self._req_json("/api/items/market-check", {"item_id": first_id})
        self.assertEqual(st, 200)
        self.assertIn("min_price", mkt)
        self.assertGreaterEqual(len(mkt["competitors"]), 1)

        # Simulate deals + auto-delivery
        for _ in range(3):
            st, _, sim_d = self._req_json("/api/demo/simulate", {"kind": "deal", "platform": "funpay"})
            self.assertEqual(st, 200)
            self.assertTrue(sim_d["ok"])

        st, _, deals_res = self._req_json("/api/deals?status=ALL")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(len(deals_res["deals"]), 4)

        cached = read_cached_orders()
        fp_orders = [v for k, v in cached.items() if k.startswith("fp:")]
        self.assertGreaterEqual(len(fp_orders), 1)
        self.assertTrue(all(o.get("platform") == "funpay" for o in fp_orders))

        # Chats send / read
        st, _, chats_res = self._req_json("/api/chats")
        self.assertEqual(st, 200)
        chat_id = chats_res["chats"][0]["id"]
        st, _, msgs_res = self._req_json(f"/api/chats/messages?chat_id={chat_id}")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(len(msgs_res["messages"]), 1)

        st, _, sent = self._req_json("/api/chats/send", {"chat_id": chat_id, "text": "Спасибо за покупку!"})
        self.assertEqual(st, 200)
        self.assertTrue(sent["ok"])
        st, _, read_res = self._req_json("/api/chats/read", {"chat_id": chat_id})
        self.assertEqual(st, 200)
        self.assertTrue(read_res["ok"])

        # Reviews & stats
        self._req_json("/api/demo/simulate", {"kind": "review", "platform": "funpay"})
        st, _, rev_res = self._req_json("/api/reviews")
        self.assertEqual(st, 200)
        self.assertEqual(rev_res["platform"], "funpay")
        self.assertGreaterEqual(len(rev_res["reviews"]), 2)
        self.assertGreaterEqual(rev_res["stats"]["all"]["orders"], 1)

    def test_ggsel_only_full_sales_cycle_and_unsupported_bump(self):
        self.assertIsNone(self.ctrl.engine)

        st, _, conn = self._req_json("/api/marketplaces/connect", {"platform": "ggsel", "mode": "demo"})
        self.assertEqual(st, 200)
        self.assertTrue(conn["ok"])
        self.assertEqual(conn["active_platform"], "ggsel")

        _, _, auth = self._req_json("/api/auth/status")
        self.assertTrue(auth["authenticated"])

        # Unsupported bump returns structured HTTP 400 without crashing
        st, _, bump_err = self._req_json("/api/items/bump", {"item_id": "GG-301", "platform": "ggsel"})
        self.assertEqual(st, 400)
        self.assertTrue(bump_err.get("unsupported"))
        self.assertIn("GGSEL", bump_err.get("error", ""))

        st, _, bump_all_err = self._req_json("/api/items/bump-all", {"platform": "ggsel"})
        self.assertEqual(st, 400)
        self.assertTrue(bump_all_err.get("unsupported"))

        # Verify server still responds cleanly and full sales cycle works
        st, _, items_res = self._req_json("/api/items?status=APPROVED")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(len(items_res["items"]), 2)

        st, _, created = self._req_json("/api/items/create", {"name": "GGSEL Test Key", "price": 190})
        self.assertEqual(st, 200)
        cid = created["id"]
        self._req_json("/api/items/update", {"item_id": cid, "name": "GGSEL Test Key v2", "price": 195})
        self._req_json("/api/items/delete", {"item_id": cid})
        st, _, restored = self._req_json("/api/items/restore", {"item_id": "GG-303"})
        self.assertEqual(st, 200)
        self.assertTrue(restored["ok"])

        st, _, mkt = self._req_json("/api/items/market-check", {"item_id": "GG-301"})
        self.assertEqual(st, 200)
        self.assertIn("recommended_price", mkt)

        self._req_json("/api/warehouse/shelf/save", {
            "id": "shelf-gg-keys",
            "name": "GGSEL Keys",
            "kind": "keys",
            "match_phrases": ["steam key", "xbox game pass"],
            "unit_cost": 55.0,
        })
        self._req_json("/api/warehouse/ingest", {
            "raw_text": "GGK11-GGK22-GGK33\nGGK44-GGK55-GGK66",
            "target_shelf_id": "shelf-gg-keys",
        })

        st, _, sim_d = self._req_json("/api/demo/simulate", {"kind": "deal", "platform": "ggsel"})
        self.assertEqual(st, 200)
        self.assertTrue(sim_d["ok"])

        st, _, deals_res = self._req_json("/api/deals?status=ALL")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(len(deals_res["deals"]), 4)

        st, _, chats_res = self._req_json("/api/chats")
        self.assertEqual(st, 200)
        cid_chat = chats_res["chats"][0]["id"]
        self._req_json("/api/chats/send", {"chat_id": cid_chat, "text": "Код отправлен!"})
        self._req_json("/api/chats/read", {"chat_id": cid_chat})

        self._req_json("/api/demo/simulate", {"kind": "review", "platform": "ggsel"})
        st, _, rev_res = self._req_json("/api/reviews")
        self.assertEqual(st, 200)
        self.assertEqual(rev_res["platform"], "ggsel")
        self.assertGreaterEqual(rev_res["stats"]["all"]["orders"], 1)

    # 3. Multi-marketplace concurrency, stats filtering, safe backup & live error handling
    def test_multi_marketplace_concurrency_stats_backup_and_live_validation(self):
        st, _, demo = self._req_json("/api/auth/login-demo", {})
        self.assertEqual(st, 200)
        self.assertTrue(demo["ok"])
        self.assertIsNotNone(self.ctrl.engine)

        st, _, mp_list = self._req_json("/api/marketplaces")
        self.assertEqual(st, 200)
        by_id = {m["id"]: m for m in mp_list["marketplaces"]}
        for p in ("playerok", "funpay", "ggsel"):
            self.assertTrue(by_id[p]["connected"])
            self.assertEqual(by_id[p]["mode"], "demo")

        # Concurrent cached_orders updates across all 3 platforms without lost updates
        Data.set("cached_orders", {})
        tasks = [
            (f"{p}:{idx}", {
                "id": f"#{p}-{idx}",
                "platform": p,
                "price": 100.0 + idx,
                "net_price": 90.0 + idx,
                "cost": 20.0,
                "status": "CONFIRMED",
                "date": "2026-12-27T05:00:00+03:00",
                "item_name": f"{p}-item",
            })
            for p in ("playerok", "funpay", "ggsel")
            for idx in range(10)
        ]
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            futs = [pool.submit(upsert_cached_order, k, v) for k, v in tasks]
            for f in futs:
                f.result()

        merged = read_cached_orders()
        self.assertEqual(len(merged), 30)

        for p in ("playerok", "funpay", "ggsel"):
            st_p = get_stats(merged, platform=p)
            self.assertEqual(st_p["all"]["orders"], 10)
            self.assertEqual(st_p["all"]["completed"], 10)
            self.assertEqual(st_p["all"]["cost"], 200.0)
        st_all = get_stats(merged, platform="all")
        self.assertEqual(st_all["all"]["orders"], 30)
        self.assertEqual(st_all["all"]["cost"], 600.0)

        # Backup must omit all secret keys/values even when populated in config
        cfg = Settings.get("config")
        cfg["playerok"]["api"]["cookies"] = "token=secret_pk_tok"
        cfg["marketplaces"]["funpay"]["golden_key"] = "secret_fp_golden_key_123456"
        cfg["marketplaces"]["ggsel"]["api_key"] = "secret_gg_api_key_123456"
        cfg["network"]["pin"] = "654321"
        Settings.set("config", cfg)

        st, _, backup = self._req_json("/api/backup/export")
        self.assertEqual(st, 200)
        self.assertEqual(backup["format"], "wavedesk-backup-v1")
        serialized = json.dumps(backup, ensure_ascii=False)
        for forbidden in ("cookies", "golden_key", "api_key", "password", "token", "pin", "secret_pk_tok", "secret_fp_golden_key_123456", "secret_gg_api_key_123456", "654321"):
            self.assertNotIn(forbidden, serialized)

        # Live credential validation returns structured HTTP 400 without crashing
        st, _, fp_err = self._req_json("/api/marketplaces/connect", {
            "platform": "funpay",
            "mode": "live",
            "golden_key": "bad",
        })
        self.assertEqual(st, 400)
        self.assertIn("error", fp_err)

        st, _, gg_err = self._req_json("/api/marketplaces/connect", {
            "platform": "ggsel",
            "mode": "live",
            "seller_id": "not_a_number",
            "api_key": "123",
        })
        self.assertEqual(st, 400)
        self.assertIn("error", gg_err)

        st, _, health = self._req_json("/api/health")
        self.assertEqual(st, 200)
        self.assertTrue(health["ok"])

    # 4. Cross-platform artifacts, UI perf_mode, LAN access & PIN guard
    def test_cross_platform_artifacts_perf_and_lan_pin_guard(self):
        # Cross-platform files check
        with open(os.path.join(ROOT, "app.py"), "r", encoding="utf-8") as f:
            app_src = f.read()
        self.assertIn("def _find_app_browser", app_src)
        self.assertIn("darwin", app_src)
        self.assertIn("shutil.which", app_src)

        with open(os.path.join(ROOT, "WaveDesk.spec"), "r", encoding="utf-8") as f:
            spec_src = f.read()
        self.assertIn("SPECPATH", spec_src)
        self.assertNotIn("C:/Users/", spec_src)
        self.assertNotIn("C:\\Users\\", spec_src)

        for sh_name in ("install.sh", "start_app.sh"):
            sh_path = os.path.join(ROOT, sh_name)
            self.assertTrue(os.path.isfile(sh_path), f"Missing {sh_name}")
            with open(sh_path, "rb") as f:
                raw = f.read()
            self.assertNotIn(b"\r\n", raw, f"{sh_name} must use LF line endings")
            self.assertTrue(raw.startswith(b"#!/usr/bin/env bash"))

        # Performance mode persistence
        for mode in ("lite", "full", "auto"):
            st, _, res = self._req_json("/api/ui/perf", {"perf_mode": mode})
            self.assertEqual(st, 200)
            self.assertEqual(res["perf_mode"], mode)
            _, _, auth = self._req_json("/api/auth/status")
            self.assertEqual(auth["perf_mode"], mode)

        st, _, bad_perf = self._req_json("/api/ui/perf", {"perf_mode": "invalid"})
        self.assertEqual(st, 400)
        self.assertIn("error", bad_perf)

        # Pure-Python QR generator contract
        qr = generate_qr_svg("http://192.168.1.50:18420/")
        self.assertTrue(qr.startswith("<svg"))
        self.assertIn("</svg>", qr)

        # LAN enable + port collision avoidance + 6-digit PIN generation
        st, _, net = self._req_json("/api/network/settings", {
            "lan_enabled": True,
            "port": self.port,  # collides intentionally with primary port
            "require_pin": True,
            "regenerate_pin": True,
        })
        self.assertEqual(st, 200)
        self.assertTrue(net["lan_enabled"])
        self.assertTrue(net["lan_active"])
        self.assertNotEqual(net["port"], self.port)
        lan_port = net["port"]
        pin = net["pin"]
        self.assertEqual(len(pin), 6)
        self.assertTrue(pin.isdigit())
        if net["urls"]:
            self.assertTrue(net["qr_svg"].startswith("<svg"))

        lan_base = f"http://127.0.0.1:{lan_port}"

        # Non-loopback enforcement: simulate remote LAN client by clearing LOOPBACK_ADDRS
        with mock.patch.object(srv_mod, "LOOPBACK_ADDRS", frozenset()):
            st, _, h = self._req_json("/api/health", base_url=lan_base)
            self.assertEqual(st, 200)
            self.assertEqual(h["version"], app_pkg.VERSION)

            for protected in ("/api/auth/status", "/api/network/info", "/api/dashboard"):
                st, _, err = self._req_json(protected, base_url=lan_base)
                self.assertEqual(st, 401, f"Expected 401 for {protected}, got {st}")
                self.assertTrue(err.get("lan_auth_required"))
                self.assertNotIn(pin, json.dumps(err))

            # Wrong PIN -> 400
            st, _, bad_pin = self._req_json("/api/network/unlock", {"pin": "000000" if pin != "000000" else "111111"}, base_url=lan_base)
            self.assertEqual(st, 400)
            self.assertIn("error", bad_pin)

            # Valid PIN -> 200 + Set-Cookie + token
            st, hdrs, unlocked = self._req_json("/api/network/unlock", {"pin": pin}, base_url=lan_base)
            self.assertEqual(st, 200)
            self.assertTrue(unlocked["ok"])
            token = unlocked["token"]
            set_cookie = next((v for k, v in hdrs.items() if k.lower() == "set-cookie"), "")
            self.assertIn("pw_lan_token=", set_cookie)

            # Authorized via Cookie
            st, _, auth_cookie = self._req_json(
                "/api/auth/status",
                base_url=lan_base,
                headers={"Cookie": f"pw_lan_token={token}"},
            )
            self.assertEqual(st, 200)
            self.assertEqual(auth_cookie["version"], app_pkg.VERSION)
            self.assertEqual(auth_cookie["network"]["pin"], pin)

            # Authorized via X-WaveDesk-Token header
            st, _, info_hdr = self._req_json(
                "/api/network/info",
                base_url=lan_base,
                headers={"X-WaveDesk-Token": token},
            )
            self.assertEqual(st, 200)
            self.assertEqual(info_hdr["pin"], pin)

        # Cleanly disable LAN listener
        st, _, net_off = self._req_json("/api/network/settings", {"lan_enabled": False})
        self.assertEqual(st, 200)
        self.assertFalse(net_off["lan_active"])

    # 5. Regression: Funpay Live Chat node resolution & /runner/ JSON error guard
    def test_funpay_live_node_resolution_and_runner_error_guard(self):
        from engine.warehouse import WarehouseManager
        from marketplaces.funpay_adapter import FunpayAdapter, FunpayLiveClient

        class _FakeResp:
            def __init__(self, status_code: int, text: str, url: str = "https://funpay.com/", headers: dict | None = None):
                self.status_code = status_code
                self.text = text
                self.url = url
                self.headers = headers or {"Content-Type": "text/html; charset=utf-8"}

            def json(self):
                return json.loads(self.text)

        runner_calls: list[dict] = []
        runner_mode = {"fail": True}

        orders_html = """
        <html><body>
          <div class="tc-item">
            <div class="tc-order">#FP-99001</div>
            <div class="order-desc">Steam Random Key</div>
            <div class="media-user-name">BuyerX</div>
            <div class="tc-price">199 ₽</div>
            <div class="tc-status">Оплачен</div>
          </div>
        </body></html>
        """
        chats_html = """
        <html><body>
          <a class="contact-item" data-id="998877">
            <div class="media-user-name">BuyerX</div>
            <div class="contact-item-message">Привет</div>
            <div class="contact-item-time">12:00</div>
          </a>
        </body></html>
        """

        def fake_get(url, **kwargs):
            if "/orders/trade" in url:
                return _FakeResp(200, orders_html, url=url)
            if "/chat/" in url:
                return _FakeResp(200, chats_html, url=url)
            return _FakeResp(200, "<html></html>", url=url)

        def fake_post(url, data=None, headers=None, **kwargs):
            if "/runner/" in url:
                req_json = json.loads((data or {}).get("request") or "{}")
                runner_calls.append(req_json)
                if runner_mode["fail"]:
                    return _FakeResp(
                        200,
                        json.dumps({"response": {"error": "Chat closed"}}),
                        url=url,
                        headers={"Content-Type": "application/json"},
                    )
                return _FakeResp(
                    200,
                    json.dumps({"response": {"error": None}}),
                    url=url,
                    headers={"Content-Type": "application/json"},
                )
            return _FakeResp(200, "ok", url=url)

        wh = WarehouseManager()
        sh = wh.upsert_shelf(
            None,
            "Live Keys",
            "keys",
            ["steam random"],
            unit_cost=50.0,
            delivery_template="Ключ для {buyer}: {payload}",
        )
        wh.ingest_bulk("LIVE1-LIVE2-LIVE3", target_shelf_id=sh["id"])
        self.assertEqual(wh.snapshot()["total_stock"], 1)

        logs: list[tuple[str, str]] = []
        adapter = FunpayAdapter(warehouse=wh, add_log_fn=lambda lvl, msg: logs.append((lvl, msg)))
        client = FunpayLiveClient(golden_key="valid_golden_key_1234567890", on_log=adapter.log)
        client.user_id = "12345"
        client.username = "SellerLive"
        client.csrf_token = "csrf-tok-1"
        client.session.get = fake_get
        client.session.post = fake_post

        adapter._client = client
        adapter.connected = True
        adapter.mode = "live"

        try:
            deals = client.list_deals("PAID")
            self.assertEqual(len(deals), 1)
            self.assertEqual(deals[0]["chat_id"], "998877")
            self.assertNotEqual(deals[0]["chat_id"], "fp-user:BuyerX")

            # Unresolved buyer must raise RuntimeError without hitting /runner/
            runner_calls.clear()
            with self.assertRaises(RuntimeError):
                client.get_chat_messages("fp-user:UnknownBuyer")
            with self.assertRaises(RuntimeError):
                client.send_chat_message("fp-user:UnknownBuyer", "hi")
            self.assertEqual(runner_calls, [])

            # 1) /runner/ returns JSON error -> logs ERR, does NOT mark delivered, does NOT consume warehouse stock
            runner_mode["fail"] = True
            adapter._process_paid_order(deals[0])
            self.assertTrue(any(lvl == "ERR" for lvl, _ in logs))
            cached = read_cached_orders()
            self.assertIn("fp:FP-99001", cached)
            self.assertFalse(cached["fp:FP-99001"]["delivered"])
            self.assertEqual(wh.snapshot()["total_stock"], 1)

            # 2) /runner/ succeeds -> delivers once with node "998877" and marks delivered=True
            runner_mode["fail"] = False
            runner_calls.clear()
            adapter._process_paid_order(deals[0])
            self.assertEqual(len(runner_calls), 1)
            self.assertEqual(str(runner_calls[0]["data"]["node"]), "998877")
            cached_after = read_cached_orders()
            self.assertTrue(cached_after["fp:FP-99001"]["delivered"])
            self.assertEqual(wh.snapshot()["total_stock"], 0)
        finally:
            adapter.disconnect()

    # 6. Regression: Frontend XSS attribute escaping & inline onclick= hygiene
    def test_frontend_xss_escaping_and_no_inline_onclick(self):
        st, _, app_js = self._req("/app.js")
        self.assertEqual(st, 200)
        self.assertNotIn("onclick=", app_js)

        m = re.search(r"function escapeHtml\s*\([^)]*\)\s*\{[^}]*\}", app_js)
        self.assertIsNotNone(m, "escapeHtml function not found in app.js")
        fn_body = m.group(0)
        self.assertIn("&quot;", fn_body)
        self.assertIn("&#39;", fn_body)
        self.assertIn("&amp;", fn_body)
        self.assertIn("&lt;", fn_body)
        self.assertIn("&gt;", fn_body)

    # 7. Regression: Atomic reconnect preserves active demo engine & lan_enabled consistency on 127.0.0.1
    def test_atomic_reconnect_and_lan_enabled_consistency(self):
        st, _, demo = self._req_json("/api/auth/login-demo", {})
        self.assertEqual(st, 200)
        self.assertTrue(demo["ok"])
        orig_engine = self.ctrl.engine
        self.assertIsNotNone(orig_engine)

        # Failed live reconnect must NOT clobber active Playerok demo connection/engine
        st, _, err = self._req_json("/api/marketplaces/connect", {
            "platform": "playerok",
            "mode": "live",
            "cookies": "bad",
        })
        self.assertEqual(st, 400)
        self.assertIn("error", err)
        self.assertIs(self.ctrl.engine, orig_engine)

        st, _, mps = self._req_json("/api/marketplaces")
        self.assertEqual(st, 200)
        pk = next(m for m in mps["marketplaces"] if m["id"] == "playerok")
        self.assertTrue(pk["connected"])
        self.assertEqual(pk["mode"], "demo")

        # Even if config["network"]["lan_enabled"] is persisted as True on a 127.0.0.1-only server,
        # get_network_info() must report lan_enabled == lan_active == False.
        cfg = Settings.get("config")
        cfg["network"]["lan_enabled"] = True
        Settings.set("config", cfg)

        st, _, info = self._req_json("/api/network/info")
        self.assertEqual(st, 200)
        self.assertFalse(info["lan_active"])
        self.assertFalse(info["lan_enabled"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
