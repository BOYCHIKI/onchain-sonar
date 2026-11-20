import json
import threading
import unittest
import urllib.error
import urllib.request

from tests.helpers import make_app
from sonar.app import App
from sonar.config import Config
from sonar.db import DB
from sonar.demo import seed
from sonar.fixtures import FixtureTransport
from sonar.web.server import serve
from sonar.workers.alerts import process_alerts

TG = {"telegram": {"lang": "id", "bot_token": "123:SECRET", "chat_id": "42", "min_notional_usd": 500000, "max_per_minute": 3}}


def ev(app, i, notional, kind="HL", ts=1000, **kw):
    return app.db.add_event({"kind": kind, "type": "OPEN", "address": "0x" + "a" * 40, "coin": "BTC", "side": "LONG",
                             "size": 1, "notional": notional, "entry_px": 95000, "leverage": 10, "liq_px": None, "upnl": 0,
                             "title": "BUKA LONG BTC", "ts": ts, "dedupe_key": f"k{i}", **kw})


class AlertTests(unittest.TestCase):
    def test_threshold_and_format(self):
        app, tr = make_app(TG)
        ev(app, 1, 100_000)   # di bawah ambang
        ev(app, 2, 2_000_000)
        self.assertEqual(process_alerts(app, now=1010), 1)
        self.assertEqual(len(tr.telegram_sent), 1)
        m = tr.telegram_sent[0]
        self.assertEqual(m["chat_id"], "42")
        self.assertEqual(m["parse_mode"], "HTML")
        self.assertIn("BUKA LONG BTC", m["text"])
        self.assertIn("$2.00M", m["text"])
        self.assertNotIn("NFA", m["text"])
        self.assertIn("Rp 36,5 M", m["text"])  # 2jt USD x 18254
        self.assertEqual(process_alerts(app, now=1011), 0)  # tidak dikirim ulang

    def test_dedupe_by_key(self):
        app, tr = make_app(TG)
        ev(app, 1, 2_000_000)
        process_alerts(app, now=1010)
        app.db.exec("UPDATE events SET alerted=0")  # paksa event yang sama diproses lagi
        process_alerts(app, now=1011)
        self.assertEqual(len(tr.telegram_sent), 1)

    def test_rate_limit_defers_not_drops(self):
        app, tr = make_app(TG)
        for i in range(5):
            ev(app, i, 2_000_000)
        self.assertEqual(process_alerts(app, now=1010), 3)
        self.assertEqual(process_alerts(app, now=1020), 0)   # masih dalam 60 dtk
        self.assertEqual(process_alerts(app, now=1100), 2)   # jendela lewat -> sisa terkirim
        self.assertEqual(len(tr.telegram_sent), 5)

    def test_unconfigured_marks_skipped(self):
        app, tr = make_app()
        ev(app, 1, 9e9)
        self.assertEqual(process_alerts(app, now=1010), 0)
        self.assertEqual(tr.telegram_sent, [])
        self.assertEqual(app.db.one("SELECT alerted FROM events")["alerted"], 2)

    def test_signal_alert_and_toggle(self):
        app, tr = make_app(TG)
        ev(app, 1, None, kind="SIGNAL", detail={"ticker": "KCNG", "contract": "0xabc", "chain": "8453"}, title="<b>x</b>")
        process_alerts(app, now=1010)
        self.assertIn("SINYAL PRA-LISTING", tr.telegram_sent[0]["text"])
        self.assertIn("&lt;b&gt;", tr.telegram_sent[0]["text"])  # HTML di-escape
        app.cfg.update({"telegram": {"kirim_sinyal": False}}, save=False)
        ev(app, 2, None, kind="SIGNAL", detail={"ticker": "ZZZ"})
        process_alerts(app, now=1011)
        self.assertEqual(len(tr.telegram_sent), 1)

    def test_stale_event_skipped_and_failure_does_not_crash(self):
        app, tr = make_app(TG)
        ev(app, 1, 2_000_000, ts=1)
        self.assertEqual(process_alerts(app, now=10_000), 0)
        ev(app, 2, 2_000_000, ts=10_000)
        tr.telegram_fail = True
        self.assertEqual(process_alerts(app, now=10_001), 0)
        self.assertEqual(app.db.one("SELECT alerted FROM events WHERE dedupe_key='k2'")["alerted"], 3)


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = App(Config(data={}), DB(":memory:"), transport=FixtureTransport())
        cls.app.demo = True
        cls.meta = seed(cls.app)
        cls.httpd = serve(cls.app, "127.0.0.1", 0, block=False)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def req(self, path, method="GET", body=None, headers=None, ctype="application/json"):
        h = dict(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body).encode()
        if method != "GET" and ctype:
            h["Content-Type"] = ctype
        r = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(r) as resp:
                raw = resp.read()
                return resp.status, (json.loads(raw) if resp.headers["Content-Type"].startswith("application/json") else raw)
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_pages_and_assets(self):
        for p in ("/", "/static/app.js", "/static/style.css"):
            code, body = self.req(p)
            self.assertEqual(code, 200, p)
            self.assertTrue(len(body) > 500)

    def test_get_endpoints_have_data(self):
        w = self.req("/api/whales")[1]["whales"]
        self.assertEqual(len(w), 8)
        checks = {"/api/overview": lambda d: d["stats"]["watched"] == 8 and d["events"] and d["consensus"],
                  "/api/events": lambda d: len(d["events"]) >= 10,
                  "/api/events?kind=SIGNAL&limit=2": lambda d: len(d["events"]) == 2,
                  "/api/consensus": lambda d: d["consensus"],
                  "/api/signals": lambda d: len(d["signals"]) >= 4,
                  "/api/tokens": lambda d: d["tokens"][0]["n_buyers"] >= 10,
                  "/api/tokens/1": lambda d: d["buyers"] and d["clusters"],
                  f"/api/whales/{w[0]['address']}": lambda d: d["positions"] and len(d["series"]) > 20,
                  f"/api/bedah?address={self.meta['BUY'][0]}&chain=8453": lambda d: len(d["steps"]) == 5,
                  "/api/config": lambda d: d["idr_rate"] == 18254 and d["etherscan"]["api_key"] == "********",
                  "/api/status": lambda d: d["demo"] is True, "/api/health": lambda d: d["ok"]}
        for path, fn in checks.items():
            code, d = self.req(path)
            self.assertEqual(code, 200, path)
            self.assertTrue(fn(d), path)

    def test_bad_requests(self):
        self.assertEqual(self.req("/api/nope")[0], 404)
        self.assertEqual(self.req("/api/whales/0x123")[0], 404)
        self.assertEqual(self.req("/api/tokens/999")[0], 404)
        self.assertEqual(self.req("/api/tokens", "POST", {"chain_id": 1, "contract": "bad"})[0], 400)
        self.assertEqual(self.req("/api/bedah?address=bad")[0], 400)
        self.assertEqual(self.req("/api/wallets", "POST", {"address": "zzz"})[0], 400)

    def test_security_guards(self):
        self.assertEqual(self.req("/api/wallets", "POST", {"address": "0x" + "1" * 40}, ctype="text/plain")[0], 415)
        self.assertEqual(self.req("/api/wallets", "POST", {"address": "0x" + "1" * 40}, headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.req("/api/health", headers={"Host": "evil.example"})[0], 403)
        for p in ("/static/../sonar.py", "/../sonar.py", "/static/%2e%2e/sonar.py"):
            self.assertEqual(self.req(p)[0], 404, p)

    def test_wallet_label_add_remove_and_config(self):
        a = "0x" + "7" * 40
        self.assertEqual(self.req("/api/wallets", "POST", {"address": a, "label": "teman"})[0], 200)
        w = [x for x in self.req("/api/whales")[1]["whales"] if x["address"] == a][0]
        self.assertEqual(w["label"], "teman")
        self.assertEqual(self.req(f"/api/wallets/{a}", "PATCH", {"label": "kawan"})[0], 200)
        self.assertEqual(self.req(f"/api/wallets/{a}", "DELETE", {})[0], 200)
        self.assertNotIn(a, [x["address"] for x in self.req("/api/whales")[1]["whales"]])
        code, c = self.req("/api/config", "POST", {"idr_rate": 16000, "etherscan": {"api_key": "********"}})
        self.assertEqual((code, c["idr_rate"]), (200, 16000))
        self.assertEqual(self.app.cfg.get("etherscan.api_key"), "DEMO")  # nilai bertopeng tidak menimpa
        self.req("/api/config", "POST", {"idr_rate": 18254})

    def test_token_add_and_rescan(self):
        code, d = self.req("/api/tokens", "POST", {"chain_id": 8453, "contract": self.meta["KCNG"]})
        self.assertEqual(code, 200)
        self.assertEqual(self.req(f"/api/tokens/{d['token']['id']}/scan", "POST", {})[0], 200)

    def test_telegram_test_endpoint(self):
        self.assertEqual(self.req("/api/telegram/test", "POST", {})[0], 400)  # belum dikonfigurasi


if __name__ == "__main__":
    unittest.main()
