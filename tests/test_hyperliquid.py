import unittest

from tests.helpers import make_app, load
from sonar.analysis.positions import diff_positions, looks_like_mm
from sonar.clients.hyperliquid import HyperliquidClient
from sonar.workers.hl import HLPollWorker, apply_leaderboard, poll_wallets, process_state


def pos(szi, entry=100.0, mark=100.0, lev=5):
    return {"szi": szi, "side": "LONG" if szi > 0 else "SHORT", "entry_px": entry, "position_value": abs(szi) * mark,
            "leverage": lev, "liq_px": 50.0, "upnl": 1.0}


class ParseTests(unittest.TestCase):
    def test_leaderboard_shape(self):
        rows = HyperliquidClient.parse_leaderboard(load("hl_leaderboard.json"))
        self.assertEqual(len(rows), 14)
        r = rows[0]
        self.assertEqual(r["display_name"], "Si Paus BTC")
        self.assertAlmostEqual(r["week_pnl"], 4.2e6)
        self.assertAlmostEqual(r["account_value"], 18.4e6)

    def test_state_shape(self):
        st = HyperliquidClient.parse_state(load("hl_states_t0.json")[load("hl_addresses.json")["btc-whale"]])
        self.assertEqual({p["coin"] for p in st["positions"]}, {"BTC", "ETH"})
        btc = [p for p in st["positions"] if p["coin"] == "BTC"][0]
        self.assertEqual(btc["side"], "LONG")
        self.assertIsNone(btc["liq_px"])  # liquidationPx null di API nyata
        self.assertGreater(st["account_value"], 1e6)

    def test_real_doc_example(self):  # contoh respons dari dokumentasi (chainstack)
        raw = {"assetPositions": [{"position": {"coin": "ETH", "cumFunding": {"allTime": "514.085417", "sinceChange": "0.0", "sinceOpen": "0.0"},
               "entryPx": "2986.3", "leverage": {"rawUsd": "-95.059824", "type": "isolated", "value": 20}, "liquidationPx": "2866.26936529",
               "marginUsed": "4.967826", "maxLeverage": 50, "positionValue": "100.02765", "returnOnEquity": "-0.0026789", "szi": "0.0335",
               "unrealizedPnl": "-0.0134"}, "type": "oneWay"}], "marginSummary": {"accountValue": "13109.482328", "totalMarginUsed": "4.967826",
               "totalNtlPos": "100.02765", "totalRawUsd": "13009.454678"}, "withdrawable": "13104.514502", "time": 1708622398623}
        st = HyperliquidClient.parse_state(raw)
        self.assertEqual(st["positions"][0]["leverage"], 20)
        self.assertEqual(st["positions"][0]["lev_type"], "isolated")


class DiffTests(unittest.TestCase):
    def kinds(self, prev, new, **kw):
        return {e["coin"]: e for e in diff_positions(prev, new, min_notional=100, **kw)}

    def test_all_event_types(self):
        prev = {"A": pos(10), "B": pos(10), "C": pos(10), "D": pos(10)}
        new = {"A": pos(20), "B": pos(5), "C": pos(-4), "E": pos(7)}
        ev = self.kinds(prev, new)
        self.assertEqual(ev["A"]["type"], "INCREASE")
        self.assertEqual(ev["B"]["type"], "REDUCE")
        self.assertEqual(ev["C"]["type"], "FLIP")
        self.assertEqual(ev["D"]["type"], "CLOSE")
        self.assertEqual(ev["E"]["type"], "OPEN")
        self.assertAlmostEqual(ev["A"]["notional"], 10 * 100)
        self.assertAlmostEqual(ev["C"]["notional"], 14 * 100)  # 10 ditutup + 4 dibuka
        self.assertEqual(ev["C"]["side"], "SHORT")
        self.assertEqual(ev["D"]["side"], "LONG")

    def test_noise_filtered(self):
        self.assertEqual(diff_positions({"A": pos(1000)}, {"A": pos(1002)}, 1000, 1.0), [])  # 0.2% < 1%
        self.assertEqual(diff_positions({"A": pos(1)}, {"A": pos(3)}, 100000, 1.0), [])  # di bawah notional minimum

    def test_mm_heuristic(self):
        thr = {"mm_turnover_ratio": 300, "mm_min_positions": 12}
        self.assertTrue(looks_like_mm({"account_value": 1e6, "month_vlm": 5e9}, thr)[0])
        self.assertFalse(looks_like_mm({"account_value": 1e7, "month_vlm": 1e8}, thr)[0])
        self.assertTrue(looks_like_mm({"account_value": 1e7, "month_vlm": 1e8}, thr, 13)[0])


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.app, self.tr = make_app()
        self.n = apply_leaderboard(self.app, self.app.hyperliquid().leaderboard())

    def test_leaderboard_filter_and_bot_flag(self):
        self.assertEqual(self.n, 8)  # 6 baris sengaja tidak lolos
        ws = self.app.db.watched_wallets()
        self.assertEqual(len(ws), 8)
        bots = [w for w in ws if w["is_bot"]]
        self.assertEqual(len(bots), 1)  # market-maker ditandai, TIDAK dibuang
        self.assertIn("perputaran", bots[0]["bot_reason"])

    def test_threshold_change_and_manual_wallet_survive(self):
        self.app.db.add_manual_wallet("0x" + "1" * 40, "teman")
        self.app.cfg.update({"hyperliquid": {"week_pnl_min": 3_000_000}}, save=False)
        apply_leaderboard(self.app, self.app.hyperliquid().leaderboard())
        addrs = {w["address"] for w in self.app.db.watched_wallets()}
        self.assertEqual(len(addrs), 2 + 1)  # 2 lolos (week>=3M: 4.2M, 3.3M) + 1 manual
        self.assertIn("0x" + "1" * 40, addrs)
        self.app.db.remove_wallet("0x" + "1" * 40)
        self.assertNotIn("0x" + "1" * 40, {w["address"] for w in self.app.db.watched_wallets()})

    def test_first_snapshot_no_events_then_diff(self):
        self.tr.phase = 0
        poll_wallets(self.app, now=1000)
        self.assertEqual(self.app.db.recent_events(), [])
        self.tr.phase = 1
        poll_wallets(self.app, now=2000)
        evs = self.app.db.recent_events(limit=100)
        self.assertEqual({e["type"] for e in evs}, {"INCREASE", "CLOSE", "REDUCE"})
        e = [e for e in evs if e["coin"] == "BTC"][0]
        self.assertEqual((e["type"], e["side"]), ("INCREASE", "LONG"))
        self.assertAlmostEqual(e["notional"], 60 * 94500 * 1.006, delta=1000)
        self.assertTrue(e["title"].startswith("TAMBAH LONG BTC"))

    def test_consensus(self):
        poll_wallets(self.app, now=1000)
        rows = {r["coin"]: r for r in self.app.db.consensus(include_bots=False)}
        eth = rows["ETH"]
        self.assertEqual((eth["n_long"], eth["n_short"]), (2, 1))
        self.assertAlmostEqual(eth["net_usd"], eth["long_usd"] - eth["short_usd"])
        self.assertGreater(self.app.db.consensus(True)[0]["gross_usd"], 0)

    def test_one_wallet_error_does_not_stop_others(self):
        bad = self.app.db.watched_wallets()[0]["address"]
        self.tr.fail_hl_for.add(bad)
        n, errs = poll_wallets(self.app, now=1000)
        self.assertEqual((n, errs), (7, 1))

    def test_worker_never_raises(self):
        w = HLPollWorker(self.app)
        w.tick = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
        w.run_once()
        w.run_once()
        self.assertEqual(w.status["fails"], 2)
        self.assertIn("boom", w.status["last_error"])


if __name__ == "__main__":
    unittest.main()
