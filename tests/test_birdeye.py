import json
import unittest
import urllib.error
import urllib.request

from sonar import labels
from sonar.app import App
from sonar.clients.birdeye import BirdeyeError
from sonar.config import MASK, Config
from sonar.db import DB
from sonar.fixtures import FixtureTransport
from sonar.web.server import serve
from sonar.workers.birdeye import BirdeyeWorker, process_birdeye, usage
from tests.helpers import make_app

KEY = "bd_test_key_456"
NOW = 1_760_000_000


def w(i):
    return chr(ord("A") + i) * 44


def row(i, pnl=250_000.0, trades=40):
    return {"owner": w(i), "total_value": 900_000.0, "trade_count": trades, "volume_usd": 1_200_000.0, "realized_pnl": pnl, "unrealized_pnl": 0}


def bd_app(**cfg):
    app, tr = make_app({"birdeye": {"enabled": True, "api_key": KEY, **cfg}})
    tr.birdeye_data = [row(0, 2_500_000), row(1, 480_000), row(2, -1200)]
    return app, tr


class ClientTests(unittest.TestCase):
    def test_request_shape(self):
        app, tr = bd_app()
        rows = app.birdeye().leaderboard("realized_pnl", "7d", limit=500, min_trade=10, min_volume_usd=10000, from_value=1)
        self.assertEqual(len(rows), 3)
        r = tr.birdeye_requests[0]
        self.assertEqual(r["path"], "/wallet/v2/leaderboard")
        self.assertEqual(r["headers"].get("X-API-KEY"), KEY)
        self.assertEqual(r["headers"].get("x-chain"), "solana")
        q = r["query"]
        self.assertEqual((q["sort_by"], q["interval"], q["min_trade"]), ("realized_pnl", "7d", "10"))
        self.assertEqual(q["limit"], "100")                       # dibatasi maks 100
        self.assertEqual(float(q["from_value"]), 100000.0)        # batas bawah Birdeye dihormati

    def test_validation_and_errors_never_leak_key(self):
        app, tr = bd_app()
        for kw in ({"sort_by": "nope"}, {"interval": "5y"}):
            with self.assertRaises(ValueError):
                app.birdeye().leaderboard(**kw)
        with self.assertRaises(BirdeyeError):
            make_app()[0].birdeye().leaderboard()
        for status in (401, 403, 429, 500):
            tr.birdeye_fail = status
            with self.assertRaises(BirdeyeError) as cm:
                app.birdeye().leaderboard()
            self.assertNotIn(KEY, str(cm.exception))

    def test_key_masked_in_public_config(self):
        c = Config(data={"birdeye": {"api_key": KEY}})
        self.assertEqual(c.public()["birdeye"]["api_key"], MASK)


class WorkerTests(unittest.TestCase):
    def test_disabled_does_nothing(self):
        app, tr = make_app()
        self.assertEqual(process_birdeye(app, now=NOW), {"skipped": "disabled"})
        self.assertEqual(tr.birdeye_requests, [])

    def test_labels_top_wallets_and_stores_list_and_counts_cu(self):
        app, tr = bd_app(label_top=2)
        labels.set_label(app.db, w(1), "My pick", "whale", "user")
        r = process_birdeye(app, now=NOW)
        self.assertEqual((r["rows"], r["labelled"], r["used"]), (3, 1, 25))             # w(1) berlabel pengguna -> tidak ditimpa; w(2) di luar top 2
        self.assertEqual(labels.name_of(app.db, w(0)), "Birdeye #1 7d +$2.5M")
        self.assertEqual(labels.label_of(app.db, w(0))["kind"], "smart")
        self.assertEqual(labels.name_of(app.db, w(1)), "My pick")
        self.assertEqual(labels.name_of(app.db, w(2)), "")
        top = app.db.kv_get("birdeye_top")
        self.assertEqual([t["rank"] for t in top], [1, 2, 3])
        self.assertEqual(usage(app.db, NOW), 25)

    def test_interval_gate_and_force(self):
        app, tr = bd_app()
        process_birdeye(app, now=NOW)
        self.assertEqual(process_birdeye(app, now=NOW + 3600), {"skipped": "interval"})
        self.assertEqual(len(tr.birdeye_requests), 1)
        self.assertEqual(process_birdeye(app, now=NOW + 3600, force=True)["rows"], 3)
        self.assertEqual(process_birdeye(app, now=NOW + 25 * 3600)["rows"], 3)          # lewat 24 jam: jalan lagi

    def test_budget_guard_stops_before_spending(self):
        app, tr = bd_app(monthly_cu_budget=60)
        process_birdeye(app, now=NOW, force=True)
        process_birdeye(app, now=NOW + 1, force=True)
        r = process_birdeye(app, now=NOW + 2, force=True)                                # 50 terpakai, +25 > 60
        self.assertEqual((r["skipped"], r["used"]), ("budget", 50))
        self.assertEqual(len(tr.birdeye_requests), 2)
        nxt_month = NOW + 40 * 86400
        self.assertEqual(process_birdeye(app, now=nxt_month, force=True)["rows"], 3)     # bulan baru: kuota di-reset

    def test_failure_does_not_consume_budget_and_surfaces_in_worker_status(self):
        app, tr = bd_app()
        tr.birdeye_fail = 429
        wk = BirdeyeWorker(app)
        wk.run_once()
        self.assertIn("rate limit", wk.status["last_error"])
        self.assertEqual(usage(app.db), 0)
        self.assertEqual(app.db.kv_get("birdeye_last", 0), 0)                            # gagal -> boleh dicoba lagi segera

    def test_optional_track_top_adds_solana_watch_once(self):
        app, tr = bd_app(track_top=2)
        process_birdeye(app, now=NOW)
        self.assertEqual(sorted(r["address"] for r in app.db.q("SELECT address FROM sol_watch")), sorted([w(0), w(1)]))
        process_birdeye(app, now=NOW + 1, force=True)
        self.assertEqual(len(app.db.q("SELECT address FROM sol_watch")), 2)


class BirdeyeApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tr = FixtureTransport()
        cls.tr.birdeye_data = [row(0, 1_000_000)]
        cls.app = App(Config(data={"birdeye": {"enabled": True, "api_key": KEY}}), DB(":memory:"), transport=cls.tr)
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

    def test_status_run_and_error(self):
        code, d = self.req("/api/birdeye")
        self.assertEqual((code, d["configured"], d["used"], d["top"]), (200, True, 0, []))
        code, r = self.req("/api/birdeye/run", "POST", {})
        self.assertEqual((code, r["rows"]), (200, 1))
        d = self.req("/api/birdeye")[1]
        self.assertEqual((d["used"], len(d["top"]), d["top"][0]["owner"]), (25, 1, w(0)))
        self.assertNotIn(KEY, json.dumps(d))
        self.tr.birdeye_fail = 401
        self.assertEqual(self.req("/api/birdeye/run", "POST", {})[0], 502)


if __name__ == "__main__":
    unittest.main()
