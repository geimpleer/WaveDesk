from __future__ import annotations

import asyncio
import base64
import json
import os
import sys
import threading
import time
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend.server import create_server
from engine.config import Data, Settings
from engine.utils import get_stats
from engine.warehouse import WarehouseManager, classify_line, detect_order_qty
from playerokapi import parser as pl_parser
from playerokapi.enums import ItemDealStatuses, ItemStatuses
from playerokapi.listener.events import ItemPaidEvent, NewDealEvent


class DesktopBackendTests(unittest.TestCase):
    def setUp(self):
        self._orig_cfg = Settings.get("config")
        self._orig_ad = Settings.get("auto_deliveries")
        self._orig_cmds = Settings.get("custom_commands")
        self._orig_fast = Settings.get("fast_replies")
        self._orig_msgs = Settings.get("messages")
        self._orig_wh = Data.get("warehouse")
        self._orig_bump = Settings.get("auto_bump_items")
        self._orig_orders = Data.get("cached_orders")
        self.stop_ev = threading.Event()
        self.httpd, self.ctrl, self.port = create_server(port=0, on_shutdown=self.stop_ev.set)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self):
        self.ctrl.shutdown()
        self.httpd.shutdown()
        self.httpd.server_close()
        Settings.set("config", self._orig_cfg)
        Settings.set("auto_deliveries", self._orig_ad)
        Settings.set("custom_commands", self._orig_cmds)
        Settings.set("fast_replies", self._orig_fast)
        Settings.set("messages", self._orig_msgs)
        Data.set("warehouse", self._orig_wh)
        Settings.set("auto_bump_items", self._orig_bump)
        Data.set("cached_orders", self._orig_orders)

    def _req(self, path: str, payload: dict | None = None, binary: bool = False):
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(
            self.base + path,
            data=data,
            method="POST" if payload is not None else "GET",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            raw = r.read()
            body = raw if binary else raw.decode("utf-8")
            return r.status, r.headers.get("Content-Type", ""), body

    def test_real_playerokapi_parser_contracts(self):
        """Ensures AppController helpers match exact real playerokapi parser structures."""
        card_list = pl_parser.user_bank_card_list({
            "edges": [{"node": {"id": "c-real-1", "cardFirstSix": "220070", "cardLastFour": "1234", "cardType": "MIR", "isChosen": True}}],
            "pageInfo": {"startCursor": None, "endCursor": None, "hasPreviousPage": False, "hasNextPage": False},
            "totalCount": 1,
        })
        tpl_list = pl_parser.message_template_list({
            "edges": [{"node": {"id": "mt-real-1", "type": "ACTIVE_DEAL_PROBLEM", "title": "Тест", "text": "Описание", "sequence": 1, "createdAt": None, "group": None}}],
            "pageInfo": {"startCursor": None, "endCursor": None, "hasPreviousPage": False, "hasNextPage": False},
            "totalCount": 1,
        })

        class FakeRealAccount:
            def get_verified_cards(self):
                return card_list
            def get_message_templates(self):
                return tpl_list

        fake_eng = type("Eng", (), {"account": FakeRealAccount()})()
        cards = self.ctrl._extract_verified_cards(fake_eng)
        self.assertEqual(len(cards), 1)
        self.assertIn("220070", cards[0]["label"])
        self.assertIn("1234", cards[0]["label"])

        tpls = self.ctrl._extract_message_templates(fake_eng)
        self.assertEqual(len(tpls), 1)
        self.assertEqual(tpls[0].id, "mt-real-1")

    def test_warehouse_classification_cost_templates_and_roi(self):
        self.assertEqual(classify_line("ABCD1-EFGH2-IJKL3"), "keys")
        self.assertEqual(classify_line("user@mail.ru:secret123"), "accounts")
        self.assertEqual(classify_line("https://discord.gift/xyz123"), "links")
        self.assertEqual(classify_line("discord.gg/myinvite"), "links")
        self.assertEqual(classify_line("ROBUXCODE9988"), "codes")
        self.assertEqual(classify_line("просто заметка с пробелами"), "unsorted")
        self.assertEqual(detect_order_qty("Steam Random Key x3", 1), 3)
        self.assertEqual(detect_order_qty("5 шт ключей Steam", 1), 5)

        Data.set("warehouse", {})
        wh = WarehouseManager()
        sh = wh.upsert_shelf(
            "shelf-keys",
            "Ключи активации",
            "keys",
            ["steam random", "ключ"],
            default_qty=1,
            unit_cost=50.0,
            delivery_template="🎮 Заказ #{deal_id} для {buyer}:\n{payload}",
        )
        self.assertEqual(sh["unit_cost"], 50.0)

        res = wh.ingest_bulk(
            "AAAA1-BBBB2-CCCC3\n"
            "AAAA1-BBBB2-CCCC3\n"
            "DDDD1-EEEE2-FFFF3\n"
            "player1:pass1\n"
            "discord.gg/inv1\n"
            "PROMO123456\n"
            "[Valorant]\n"
            "val_acc1:val_pass1\n"
            "[AUTO]\n"
            "непонятная строка текста\n"
        )
        self.assertEqual(res["added"], 7)
        self.assertEqual(res["duplicates_skipped"], 1)
        self.assertIn("Valorant", res["by_shelf"])
        self.assertIn("Неразобранное", res["by_shelf"])

        alloc = wh.allocate_for_order("Steam Random Key x3", "alex_play", "deal-777")
        self.assertTrue(alloc["fulfilled"])
        self.assertTrue(alloc["partial"])
        self.assertEqual(alloc["qty"], 2)
        self.assertEqual(alloc["cost"], 100.0)
        self.assertIn("alex_play", alloc["formatted_message"])
        self.assertIn("#deal-777", alloc["formatted_message"])
        self.assertTrue(wh.should_block_restore("Steam Random Key"))

        res2 = wh.ingest_bulk("AAAA1-BBBB2-CCCC3")
        self.assertEqual(res2["added"], 0)
        self.assertEqual(res2["duplicates_skipped"], 1)

        alloc_val = wh.allocate_for_order("Аккаунт Valorant", "mira_gg", "deal-778")
        self.assertTrue(alloc_val["fulfilled"])
        self.assertEqual(alloc_val["payload"], "val_acc1:val_pass1")

        # Net profit + ROI check
        orders = {
            "d1": {
                "id": "d1",
                "price": 300.0,
                "net_price": 280.0,
                "cost": 100.0,
                "status": "CONFIRMED",
                "date": "2026-12-01T12:00:00+03:00",
                "item_name": "Steam Key",
            }
        }
        st = get_stats(orders)
        self.assertEqual(st["all"]["cost"], 100.0)
        self.assertEqual(st["all"]["net_profit"], 180.0)
        self.assertEqual(st["all"]["roi_pct"], 180.0)

    def test_frontend_and_full_api_flow(self):
        Data.set("warehouse", {})
        Data.set("cached_orders", {})
        for p, marker in [("/", "WaveDesk"), ("/styles.css", "color-scheme: dark"), ("/app.js", "openMarketCheck")]:
            st, _ct, body = self._req(p)
            self.assertEqual(st, 200)
            self.assertIn(marker, body)

        st, _ct, ico = self._req("/favicon.ico", binary=True)
        self.assertEqual(st, 200)
        self.assertGreater(len(ico), 100)

        # First-run onboarding & theme state API (works before login)
        _, _, raw = self._req("/api/auth/status")
        auth_st = json.loads(raw)
        self.assertIn("onboarding", auth_st)
        self.assertIn("theme", auth_st)
        _, _, raw = self._req("/api/ui/theme", {"theme": "terminal"})
        self.assertEqual(json.loads(raw)["theme"], "terminal")
        _, _, raw = self._req("/api/ui/theme", {"theme": "obsidian"})
        self.assertEqual(json.loads(raw)["theme"], "obsidian")
        _, _, raw = self._req("/api/ui/onboarding", {"welcome_done": True, "tour_done": False, "complete_quest": "load_stock"})
        ob = json.loads(raw)["onboarding"]
        self.assertTrue(ob["welcome_done"])
        self.assertFalse(ob["tour_done"])
        self.assertIn("load_stock", ob["completed_quests"])
        _, _, raw = self._req("/api/ui/onboarding", {"reset": True, "reset_quests": True})
        ob_reset = json.loads(raw)["onboarding"]
        self.assertFalse(ob_reset["welcome_done"])
        self.assertFalse(ob_reset["tour_done"])
        self.assertEqual(ob_reset["completed_quests"], [])

        _, _, raw = self._req("/api/auth/login-demo", {})
        self.assertTrue(json.loads(raw)["ok"])

        _, _, raw = self._req("/api/warehouse/ingest", {
            "raw_text": "KEY11-KEY22-KEY33\nbrawl_user:pass99\nhttps://discord.gift/ab12",
            "target_shelf_id": "AUTO",
        })
        self.assertEqual(json.loads(raw)["added"], 3)

        eng = self.ctrl.engine
        deal = eng.account.get_deal("deal-9001")
        chat = eng.account.get_chat("chat-3")
        sold_item = eng.account.get_item("itm-1")
        sold_item.status = ItemStatuses.SOLD
        asyncio.run(eng.on_new_deal(NewDealEvent(deal, chat)))
        asyncio.run(eng.on_item_paid(ItemPaidEvent(deal, chat)))
        self.assertEqual(sold_item.status, ItemStatuses.SOLD)

        # Market Spy check
        _, _, raw = self._req("/api/items/market-check", {"item_id": "itm-1"})
        mkt = json.loads(raw)
        self.assertEqual(mkt["min_price"], 649.0)
        self.assertEqual(mkt["recommended_price"], 648)
        self.assertGreaterEqual(len(mkt["competitors"]), 3)

        # Diagnostics check
        _, _, raw = self._req("/api/diagnostics")
        diag = json.loads(raw)
        self.assertTrue(diag["ok"])
        self.assertGreaterEqual(len(diag["checks"]), 3)

        # Safe Backup export/import (no cookies leaked)
        _, _, raw = self._req("/api/backup/export")
        backup = json.loads(raw)
        self.assertEqual(backup["format"], "wavedesk-backup-v1")
        self.assertNotIn("cookies", json.dumps(backup))
        _, _, raw = self._req("/api/backup/import", backup)
        self.assertTrue(json.loads(raw)["ok"])

        # Chat photo upload
        png_1x1 = base64.b64encode(
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4"
            b"\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
        ).decode()
        _, _, raw = self._req("/api/chats/send", {
            "chat_id": "chat-1",
            "text": "Скриншот",
            "image_base64": f"data:image/png;base64,{png_1x1}",
            "filename": "test.png",
        })
        self.assertTrue(json.loads(raw)["ok"])

        # Items CRUD & CSV
        _, _, raw = self._req("/api/items/create", {"name": "Test Item x2", "price": 250, "description": "desc"})
        created_id = json.loads(raw)["id"]
        self._req("/api/items/update", {"item_id": created_id, "name": "Test Item Updated", "price": 300, "description": "new"})
        self._req("/api/items/delete", {"item_id": created_id})
        self._req("/api/deals/problem", {"deal_id": "deal-9001", "description": "Тест проблемы"})
        _, _, csv_deals = self._req("/api/deals/export.csv")
        self.assertIn("deal-9001", csv_deals)

        _, _, raw = self._req("/api/auth/logout", {})
        self.assertTrue(json.loads(raw)["ok"])

    def test_keepalive_sse_stream_lifecycle(self):
        self.assertEqual(self.ctrl.active_streams, 0)
        resp = urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/keepalive", timeout=5)
        try:
            first_line = resp.readline().decode("utf-8")
            self.assertIn("event: ready", first_line)
            self.assertTrue(self.ctrl.ever_connected)
            self.assertTrue(self.ctrl.had_stream)
            self.assertEqual(self.ctrl.active_streams, 1)
        finally:
            resp.close()
        deadline = time.time() + 4.0
        while self.ctrl.active_streams > 0 and time.time() < deadline:
            time.sleep(0.1)
        self.assertEqual(self.ctrl.active_streams, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
