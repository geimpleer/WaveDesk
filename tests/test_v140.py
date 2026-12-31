from __future__ import annotations

import copy
import json
import os
import sys
import threading
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import __init__ as app_pkg
from backend.server import create_server
from engine.config import DATA, RUNTIME_DATA, Data, Settings


class _NoRedirectHandler(urllib.request.HTTPErrorProcessor):
    def http_response(self, request, response):
        return response

    https_response = http_response


class WaveDeskV140Tests(unittest.TestCase):
    def setUp(self):
        self._saved_settings = {f.name: copy.deepcopy(Settings.get(f.name)) for f in DATA}
        self._saved_data = {f.name: copy.deepcopy(Data.get(f.name)) for f in RUNTIME_DATA}

        cfg = copy.deepcopy(self._saved_settings["config"])
        cfg["network"] = {"lan_enabled": False, "port": 18420, "require_pin": True, "pin": ""}
        cfg["ui"]["theme"] = "obsidian"
        cfg["ui"]["snow_enabled"] = False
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

    def _req(self, path: str, payload: dict | None = None):
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(
            self.base + path,
            data=data,
            method="POST" if payload is not None else "GET",
            headers={"Content-Type": "application/json"},
        )
        resp = self._opener.open(req, timeout=8)
        try:
            return resp.status, resp.read().decode("utf-8")
        finally:
            resp.close()

    def _req_json(self, path: str, payload: dict | None = None):
        st, body = self._req(path, payload=payload)
        return st, json.loads(body)

    def test_v140_version_winter_theme_snow_and_ui_markers(self):
        self.assertEqual(app_pkg.VERSION, "1.4.0")
        st, health = self._req_json("/api/health")
        self.assertEqual(st, 200)
        self.assertEqual(health["version"], "1.4.0")

        # 5th Winter/Arctic theme + snow toggle
        st, th = self._req_json("/api/ui/theme", {"theme": "arctic"})
        self.assertEqual(st, 200)
        self.assertEqual(th["theme"], "winter")

        st, sn = self._req_json("/api/ui/snow", {"snow_enabled": True})
        self.assertEqual(st, 200)
        self.assertTrue(sn["snow_enabled"])

        st, auth = self._req_json("/api/auth/status")
        self.assertEqual(st, 200)
        self.assertEqual(auth["theme"], "winter")
        self.assertTrue(auth["snow_enabled"])

        st, html = self._req("/")
        self.assertEqual(st, 200)
        for marker in (
            "v1.4",
            "cmd-palette-backdrop",
            "mp-overview-card",
            "auto-reprice-card",
            "auto-telegram-card",
            'data-set-theme="winter"',
            "tg-snow-mode",
        ):
            self.assertIn(marker, html)

        st, css = self._req("/styles.css")
        self.assertEqual(st, 200)
        self.assertIn('data-theme="winter"', css)
        self.assertIn('data-snow="on"', css)

    def test_unified_overview_across_all_three_marketplaces(self):
        st, demo = self._req_json("/api/auth/login-demo", {})
        self.assertEqual(st, 200)
        self.assertTrue(demo["ok"])

        st, ov = self._req_json("/api/marketplaces/overview")
        self.assertEqual(st, 200)
        self.assertEqual(ov["connected_count"], 3)
        self.assertEqual(len(ov["platforms"]), 3)
        sum_bal = round(sum(p["balance"] for p in ov["platforms"]), 2)
        self.assertAlmostEqual(ov["total_balance"], sum_bal, places=2)
        self.assertGreater(ov["total_balance"], 0)

        st, dash = self._req_json("/api/dashboard")
        self.assertEqual(st, 200)
        self.assertIn("overview", dash)
        self.assertEqual(dash["overview"]["connected_count"], 3)

    def test_smart_auto_repricing_undercut_and_floor_protection(self):
        self._req_json("/api/auth/login-demo", {})

        st, saved = self._req_json("/api/automation/reprice/save", {
            "enabled": True,
            "step_rub": 2,
            "min_price": 100,
        })
        self.assertEqual(st, 200)
        self.assertTrue(saved["auto_reprice"]["enabled"])
        self.assertEqual(saved["auto_reprice"]["step_rub"], 2)
        self.assertEqual(saved["auto_reprice"]["min_price"], 100)

        # Run auto-repricing across all 3 marketplaces with floor protection
        st, res = self._req_json("/api/automation/reprice/run", {
            "platform": "all",
            "step_rub": 1,
            "min_price": 600,
        })
        self.assertEqual(st, 200)
        self.assertTrue(res["ok"])
        self.assertGreaterEqual(res["checked"], 3)
        for ch in res["changes"]:
            self.assertGreaterEqual(ch["new_price"], 600)
            self.assertLess(ch["new_price"], ch["old_price"])

    def test_telegram_settings_masking_demo_test_and_backup_security(self):
        self._req_json("/api/auth/login-demo", {})

        # Demo test without real credentials succeeds safely
        st, demo_test = self._req_json("/api/telegram/test", {})
        self.assertEqual(st, 200)
        self.assertTrue(demo_test["ok"])
        self.assertTrue(demo_test["demo"])

        # Save secret bot_token -> must be masked in automation & stripped from backup!
        secret_tok = "999888777:AAFakeSecretTelegramTokenXYZ123"
        st, saved = self._req_json("/api/telegram/settings", {
            "enabled": True,
            "bot_token": secret_tok,
            "chat_id": "123456789",
            "on_deal": True,
            "on_delivery": True,
            "on_low_stock": True,
            "on_message": False,
        })
        self.assertEqual(st, 200)
        self.assertTrue(saved["telegram_notify"]["has_token"])
        self.assertNotIn(secret_tok, json.dumps(saved))

        st, auto = self._req_json("/api/automation")
        self.assertEqual(st, 200)
        self.assertNotIn(secret_tok, json.dumps(auto))
        self.assertTrue(auto["extras"]["telegram_notify"]["has_token"])

        st, backup = self._req_json("/api/backup/export")
        self.assertEqual(st, 200)
        self.assertNotIn(secret_tok, json.dumps(backup))
        self.assertNotIn("bot_token", json.dumps(backup))

        # Re-importing backup must preserve local saved bot_token!
        st, imp = self._req_json("/api/backup/import", backup)
        self.assertEqual(st, 200)
        self.assertTrue(imp["ok"])
        cfg_after = Settings.get("config")
        self.assertEqual(cfg_after["extras"]["telegram_notify"]["bot_token"], secret_tok)


if __name__ == "__main__":
    unittest.main(verbosity=2)
