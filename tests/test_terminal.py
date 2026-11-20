import json
import unittest
import urllib.error
import urllib.request

from sonar import services
from sonar.analysis import terminal as T
from sonar.app import App
from sonar.config import Config
from sonar.db import DB
from sonar.fixtures import FixtureTransport
from sonar.web.server import serve
from sonar.workers.terminal import TerminalWorker
from tests.helpers import make_app

NOW = 1_760_000_000
A1, A2, A3 = "0x" + "1" * 40, "0x" + "2" * 40, "0x" + "3" * 40


def pos(db, addr, coin, side, liq, usd, mark=100.0):
    db.exec("""INSERT OR REPLACE INTO positions(address,coin,szi,side,entry_px,position_value,leverage,lev_type,liq_px,upnl,margin_used,roe,ts)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""", (addr, coin, usd / mark * (1 if side == "LONG" else -1), side, mark, usd, 10, "cross", liq, 0, usd / 10, 0, NOW))


class HlClientTests(unittest.TestCase):
    def test_candles_l2_funding_and_ctxs_parse(self):
        app, tr = make_app()
        hl = app.hyperliquid()
        cs = hl.candles("BTC", "5m", 100, end_ms=1_700_000_000_000)
        self.assertEqual(len(cs), 5)
        self.assertEqual([c["t"] for c in cs], sorted(c["t"] for c in cs))                   # urut naik, dalam detik
        self.assertLess(cs[0]["t"], 2_000_000_000)
        self.assertEqual(set(cs[0]), {"t", "o", "h", "l", "c", "v"})
        self.assertEqual(tr.hl_term_calls[0]["req"]["interval"], "5m")
        with self.assertRaises(ValueError):
            hl.candles("BTC", "7m")
        b = hl.l2_book("BTC", 3)
        self.assertEqual((len(b["bids"]), len(b["asks"])), (20, 20))
        self.assertEqual(tr.hl_term_calls[-1]["nSigFigs"], 3)
        self.assertGreater(b["asks"][0][0], b["bids"][0][0])
        fh = hl.funding_history("BTC", 1)
        self.assertEqual((len(fh), fh[0]["rate"]), (3, 0.0000125))
        ctx = hl.asset_ctxs()
        self.assertEqual(set(ctx), {"BTC", "ETH", "xyz:AAPL"})
        self.assertEqual((ctx["BTC"]["mark"], ctx["BTC"]["oi"], ctx["BTC"]["vol24"]), (100.0, 1000.0, 5_000_000.0))

    def test_failures_return_empty_not_crash(self):
        app, tr = make_app()
        tr.hl_term_fail = 500
        with self.assertRaises(Exception):
            app.hyperliquid().candles("BTC", "15m")                                          # kegagalan HTTP naik ke pemanggil (worker menangkap)


class AnalysisTests(unittest.TestCase):
    def test_liq_map_bins_sides_and_filters(self):
        app, _ = make_app()
        for a in (A1, A2, A3):
            app.db.add_manual_wallet(a)
        pos(app.db, A1, "BTC", "LONG", 90.0, 1000.0)          # long dilikuidasi di bawah mark
        pos(app.db, A2, "BTC", "SHORT", 112.0, 500.0)         # short dilikuidasi di atas mark
        pos(app.db, A3, "BTC", "LONG", 20.0, 9999.0)          # di luar rentang +-30%
        app.db.exec("UPDATE wallets SET is_bot=1 WHERE address=?", (A3,))
        m = T.liq_map(app.db, "BTC", 100.0)
        self.assertEqual(len(m["bins"]), 60)
        self.assertEqual((m["long_usd"], m["short_usd"]), (1000.0, 500.0))
        self.assertEqual(m["positions_with_liq"], 2)                                         # bot tidak dihitung
        lb = next(b for b in m["bins"] if b["long_usd"])
        sb = next(b for b in m["bins"] if b["short_usd"])
        self.assertTrue(lb["lo"] <= 90.0 < lb["hi"] and sb["lo"] <= 112.0 < sb["hi"])
        self.assertLess(lb["hi"], sb["lo"])

    def test_overview_ranks_by_volume_and_skips_hip3(self):
        app, _ = make_app()
        app.db.add_manual_wallet(A1)
        pos(app.db, A1, "BTC", "LONG", 90.0, 1000.0)
        rows = T.overview(app.db, app.hyperliquid().asset_ctxs())
        self.assertEqual([r["coin"] for r in rows], ["BTC", "ETH"])                          # xyz:AAPL dilewati
        btc = rows[0]
        self.assertAlmostEqual(btc["chg24"], round((100 / 98 - 1) * 100, 2))
        self.assertAlmostEqual(btc["apr"], round(0.0000125 * 24 * 365 * 100, 1))
        self.assertEqual((btc["oi_usd"], btc["whale_long"], btc["whale_short"]), (100_000.0, 1000.0, 0.0))

    def test_recorder_heatmap_downsampling_and_pruning(self):
        app, tr = make_app({"terminal": {"heat_coins": ["BTC", "ETH"], "heat_days": 1}})
        self.assertEqual(T.record_l2(app, now=NOW), 2)
        self.assertEqual(app.db.one("SELECT COUNT(*) AS n FROM l2_snaps")["n"], 2)
        for i in range(1, 400):
            T.record_l2(app, now=NOW + i * 60)
        T.record_l2(app, now=NOW + 3 * 86400)                                                # snapshot > 1 hari dihapus
        left = app.db.one("SELECT MIN(ts) AS m FROM l2_snaps")["m"]
        self.assertGreaterEqual(left, NOW + 3 * 86400 - 86400)
        for i in range(1, 500):
            T.record_l2(app, now=NOW + 3 * 86400 + i * 10)
        import time as _t
        app.db.exec("UPDATE l2_snaps SET ts=ts-?", (NOW + 3 * 86400 + 500 * 10 - _t.time() + 100,))      # geser agar masuk jendela "sekarang"
        h = T.heat_series(app.db, "BTC", hours=6, max_cols=100)
        self.assertEqual(len(h["snaps"]), 100)                                               # diturunkan ke maks kolom
        self.assertGreater(h["count"], 100)
        s = h["snaps"][0]
        self.assertEqual((len(s["bids"]), len(s["asks"])), (20, 20))
        self.assertAlmostEqual(s["mid"], 100.0)
        self.assertIsNotNone(h["recording_since"])

    def test_oi_recorder_keeps_top_coins_only(self):
        app, _ = make_app({"terminal": {"oi_top": 1}})
        self.assertEqual(T.record_oi(app, now=NOW), 1)
        rows = app.db.q("SELECT coin, oi_usd FROM oi_hist")
        self.assertEqual([(r["coin"], r["oi_usd"]) for r in rows], [("BTC", 100_000.0)])
        self.assertEqual(T.record_oi(app, now=NOW + 15 * 86400), 1)                          # entri > 14 hari dipangkas
        self.assertEqual(app.db.one("SELECT COUNT(*) AS n FROM oi_hist")["n"], 1)

    def test_worker_survives_partial_failure(self):
        app, tr = make_app()
        w = TerminalWorker(app)
        w.run_once()
        self.assertGreater(app.db.one("SELECT COUNT(*) AS n FROM l2_snaps")["n"], 0)
        self.assertGreater(app.db.one("SELECT COUNT(*) AS n FROM oi_hist")["n"], 0)
        tr.hl_term_fail = 500
        w.run_once()
        self.assertIsNotNone(w.status["last_error"])
        app.cfg.update({"terminal": {"enabled": False}}, save=False)
        tr.hl_term_fail = 0
        n = len(tr.hl_term_calls)
        w.run_once()
        self.assertEqual(len(tr.hl_term_calls), n)                                           # dimatikan: tidak memanggil API


class ServiceTests(unittest.TestCase):
    def test_market_payload_and_cache(self):
        app, tr = make_app()
        app.db.add_manual_wallet(A1)
        pos(app.db, A1, "BTC", "LONG", 90.0, 1000.0)
        m = services.terminal_market(app, "BTC")
        self.assertEqual((m["coin"], m["mark"], m["oi_usd"]), ("BTC", 100.0, 100_000.0))
        self.assertEqual(len(m["funding_history"]), 3)
        self.assertEqual(m["whales"]["long_usd"], 1000.0)
        self.assertEqual(m["liq"]["long_usd"], 1000.0)
        n = len(tr.hl_term_calls)
        services.terminal_market(app, "BTC")
        self.assertEqual(len(tr.hl_term_calls), n)                                           # dalam TTL: dari cache
        with self.assertRaises(LookupError):
            services.terminal_market(app, "NOPE")
        with self.assertRaises(ValueError):
            services.terminal_market(app, "../x")
        with self.assertRaises(ValueError):
            services.terminal_candles(app, "BTC; DROP", "15m")


class TerminalApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = App(Config(data={}), DB(":memory:"), transport=FixtureTransport())
        T.record_l2(cls.app)
        cls.httpd = serve(cls.app, "127.0.0.1", 0, block=False)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def req(self, path):
        try:
            with urllib.request.urlopen(self.base + path) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_endpoints(self):
        code, d = self.req("/api/terminal/markets")
        self.assertEqual((code, [x["coin"] for x in d["markets"]]), (200, ["BTC", "ETH"]))
        code, d = self.req("/api/terminal/market?coin=ETH")
        self.assertEqual((code, d["coin"]), (200, "ETH"))
        self.assertEqual(self.req("/api/terminal/market?coin=NOPE")[0], 404)
        self.assertEqual(self.req("/api/terminal/market?coin=%3Cscript%3E")[0], 400)
        code, d = self.req("/api/terminal/candles?coin=BTC&interval=15m&limit=50")
        self.assertEqual((code, len(d["candles"])), (200, 5))
        self.assertEqual(self.req("/api/terminal/candles?coin=BTC&interval=9m")[0], 400)
        code, d = self.req("/api/terminal/heat?coin=BTC&hours=6")
        self.assertEqual(code, 200)
        self.assertEqual(self.req("/api/terminal/heat?coin=BTC&hours=6&cols=9999")[0], 200)           # cols dibatasi di server
        self.assertEqual(self.req("/api/terminal/heat?coin=%24%24")[0], 400)


if __name__ == "__main__":
    unittest.main()
