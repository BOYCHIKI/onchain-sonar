import json
import unittest
import urllib.error
import urllib.request

from sonar import focus, tgbuttons
from sonar.app import App
from sonar.config import Config
from sonar.db import DB
from sonar.fixtures import FixtureTransport
from sonar.web.server import serve
from sonar.workers.alerts import process_alerts
from sonar.workers.tgpoll import TelegramPollWorker, process_update
from tests.helpers import make_app
from tests.test_alerts_web import TG

A = "0x" + "a" * 40
SOL = "S" * 44
MINT = "M" * 44


def hl(app, i, notional, ts=1000, addr=A, typ="OPEN"):
    app.db.add_event({"kind": "HL", "type": typ, "address": addr, "coin": "BTC", "side": "LONG", "size": 1, "notional": notional,
                      "entry_px": 95000, "leverage": 10, "liq_px": None, "upnl": 0, "title": typ, "ts": ts, "dedupe_key": f"f{i}"})


class FocusAlertTests(unittest.TestCase):
    def test_focus_bypasses_thresholds_marks_star_and_is_never_silent(self):
        app, tr = make_app(TG)
        app.cfg.update({"telegram": {"max_per_minute": 50, "min_quality": 70, "silent_below_score": 50}}, save=False)
        hl(app, 1, 1_000)                                    # jauh di bawah ambang & tanpa skor
        self.assertEqual(process_alerts(app, now=1010), 0)
        focus.set_focus(app, A, "Smart #1")
        hl(app, 2, 1_000, ts=1100)
        self.assertEqual(process_alerts(app, now=1110), 1)
        m = tr.telegram_sent[-1]
        self.assertIn("⭐", m["text"])
        self.assertNotIn("disable_notification", m)
        self.assertTrue(app.db.one("SELECT 1 AS x FROM wallets WHERE address=? AND watched=1", (A,)))

    def test_mute_blocks_alerts_but_focus_overrides(self):
        app, tr = make_app(TG)
        app.cfg.update({"telegram": {"max_per_minute": 50}}, save=False)
        focus.mute(app, A)
        hl(app, 1, 2_000_000)
        self.assertEqual(process_alerts(app, now=1010), 0)
        focus.mute(app, A, False)
        hl(app, 2, 2_000_000, ts=1100)
        self.assertEqual(process_alerts(app, now=1110), 1)

    def test_solana_wallet_focus_alerts_below_min(self):
        app, tr = make_app(TG)
        app.cfg.update({"telegram": {"max_per_minute": 50, "kirim_sol": True}, "solana": {"min_alert_usd": 100000}}, save=False)
        focus.set_focus(app, SOL, "sniper")
        self.assertTrue(app.db.one("SELECT 1 AS x FROM sol_watch WHERE address=?", (SOL,)))
        app.db.add_event({"kind": "SOLW", "type": "BUY", "address": SOL, "coin": "X", "notional": 50.0, "ts": 1000, "dedupe_key": "s1",
                          "title": "t", "detail": {"mint": MINT, "sig": "S" * 88}})
        self.assertEqual(process_alerts(app, now=1010), 1)
        self.assertIn("⭐", tr.telegram_sent[-1]["text"])


class ButtonTests(unittest.TestCase):
    def test_buttons_per_alert_kind_fit_telegram_limits(self):
        app, tr = make_app(TG)
        hl(app, 1, 2_000_000)
        process_alerts(app, now=1010)
        kb = tr.telegram_sent[0]["reply_markup"]["inline_keyboard"]
        datas = [b["callback_data"] for r in kb for b in r if "callback_data" in b]
        self.assertIn("F|h|" + A, datas)
        self.assertIn("M|h|" + A, datas)
        self.assertTrue(any(b.get("url", "").startswith("https://hypurrscan.io/") for r in kb for b in r))
        dev = {"kind": "DEV", "type": "DEV_SELL", "address": SOL, "coin": "T", "detail": {"mint": MINT, "chain": 101, "pct": 50.0}}
        m = tgbuttons.markup(app, dev)["inline_keyboard"]
        ds = [b["callback_data"] for r in m for b in r if "callback_data" in b]
        self.assertEqual(sorted(ds), sorted([f"D|s|{SOL}", f"T|s|{MINT}"]))
        evm = {"kind": "SIGNAL", "type": "MEME_NEW", "detail": {"source": "meme_new", "chain": "8453", "contract": "0x" + "1" * 40,
                                                                "url": "http://localhost/x"}}
        ds = [b["callback_data"] for r in tgbuttons.markup(app, evm)["inline_keyboard"] for b in r if "callback_data" in b]
        self.assertEqual(ds, ["T|e|8453|0x" + "1" * 40])
        for d in datas + ds:
            self.assertLessEqual(len(d.encode()), 64)
        self.assertIsNone(tgbuttons.markup(app, {"kind": "SIGNAL", "detail": {"source": "github_pr"}}))

    def test_non_https_urls_are_dropped(self):
        app, _ = make_app(TG)
        evm = {"kind": "SIGNAL", "detail": {"source": "meme_new", "chain": "999999", "contract": "0x" + "1" * 40, "url": "http://localhost/x"}}
        kb = tgbuttons.markup(app, evm)["inline_keyboard"]
        self.assertFalse(any("url" in b for r in kb for b in r))


class CallbackTests(unittest.TestCase):
    def upd(self, data, chat=42, mid=7, markup=None):
        return {"update_id": 5, "callback_query": {"id": "cb1", "data": data, "message": {
            "message_id": mid, "chat": {"id": chat}, "reply_markup": markup or {"inline_keyboard": [[{"text": "⭐ Focus", "callback_data": data}]]}}}}

    def test_click_sets_focus_answers_and_flips_button(self):
        app, tr = make_app(TG)
        self.assertTrue(process_update(app, self.upd("F|h|" + A)))
        self.assertTrue(focus.is_focus(app.db, A))
        self.assertIn("Focus", tr.telegram_answers[0]["text"])
        flipped = tr.telegram_markup_edits[0]["reply_markup"]["inline_keyboard"][0][0]
        self.assertEqual(flipped["callback_data"], "U|h|" + A)
        process_update(app, self.upd("U|h|" + A))
        self.assertFalse(focus.is_focus(app.db, A))

    def test_click_from_other_chat_is_ignored(self):
        app, tr = make_app(TG)
        self.assertFalse(process_update(app, self.upd("F|h|" + A, chat=999)))
        self.assertFalse(focus.is_focus(app.db, A))
        self.assertEqual(tr.telegram_markup_edits, [])

    def test_watch_token_and_track_dev_and_bad_input(self):
        app, tr = make_app(TG)
        process_update(app, self.upd("T|s|" + MINT))
        self.assertTrue(app.db.one("SELECT 1 AS x FROM sol_tokens WHERE mint=?", (MINT,)))
        process_update(app, self.upd("T|e|8453|0x" + "1" * 40))
        self.assertTrue(app.db.one("SELECT 1 AS x FROM tokens WHERE chain_id=8453"))
        process_update(app, self.upd("D|e|0x" + "2" * 40))
        self.assertTrue(app.db.one("SELECT 1 AS x FROM dev_watch WHERE address=?", ("0x" + "2" * 40,)))
        toast, state = focus.handle_callback(app, "F|h|not-an-address")
        self.assertIsNone(state)
        self.assertEqual(focus.handle_callback(app, "zzz")[1], None)

    def test_poll_worker_consumes_updates_and_advances_offset(self):
        app, tr = make_app(TG)
        tr.telegram_updates = [self.upd("F|h|" + A)]
        TelegramPollWorker(app).tick()
        self.assertTrue(focus.is_focus(app.db, A))
        self.assertEqual(app.db.kv_get("tg_offset"), 6)
        TelegramPollWorker(app).tick()                      # tidak ada update baru: tidak memproses ulang
        self.assertEqual(len(tr.telegram_answers), 1)


class FocusApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = App(Config(data={}), DB(":memory:"), transport=FixtureTransport())
        cls.httpd = serve(cls.app, "127.0.0.1", 0, block=False)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def req(self, path, method="GET", body=None):
        r = urllib.request.Request(self.base + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                                   headers={"Content-Type": "application/json"} if method != "GET" else {})
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_add_list_remove_and_validation(self):
        self.assertEqual(self.req("/api/focus", "POST", {"address": "nope"})[0], 400)
        self.assertEqual(self.req("/api/focus", "POST", {"address": A, "label": "Whale A"})[0], 200)
        self.assertEqual(self.req("/api/focus", "POST", {"address": SOL})[0], 200)
        rows = self.req("/api/focus")[1]["focus"]
        self.assertEqual({(r["kind"], r["address"]) for r in rows}, {("h", A), ("s", SOL)})
        self.assertEqual(self.req("/api/focus/" + A, "DELETE")[0], 200)
        self.assertEqual([r["address"] for r in self.req("/api/focus")[1]["focus"]], [SOL])


if __name__ == "__main__":
    unittest.main()
