import unittest

from tests.helpers import make_app
from sonar.analysis.backtest import process_outcomes, summarize
from sonar.analysis.quality import QV, grade_of, refresh_quality, score_fills
from sonar.clients.hyperliquid import HyperliquidClient
from sonar.analysis.quality import curve_stats
from sonar.fixtures import synth_fills
from sonar.workers.alerts import process_alerts
from sonar.workers.hl import apply_leaderboard, poll_wallets

DAY = 86400


def fill(i, pnl, day=0, coin="BTC", fee=0.0):
    """Satu trade (fill penutup) dengan hasil `pnl`; waktu di hari ke-`day`."""
    return {"coin": coin, "px": 1.0, "sz": 1.0, "side": "A", "ts": 1_700_000_000 + day * DAY + i, "dir": "Close Long",
            "closed_pnl": pnl, "fee": fee, "oid": i}


class QualityTests(unittest.TestCase):
    def test_too_few_trades_gives_no_score(self):
        q = score_fills([fill(i, 100) for i in range(4)])
        self.assertIsNone(q["score"])
        self.assertEqual(q["grade"], "?")
        self.assertEqual(q["n_trades"], 4)

    def test_consistent_beats_lucky_one_shot(self):
        steady = [fill(i, 100 if i % 4 else -60, day=i % 20) for i in range(60)]   # ~75% menang, kecil-kecil
        lucky = [fill(i, -10, day=i % 20) for i in range(59)] + [fill(99, 5000, day=3)]  # satu menang besar
        a, b = score_fills(steady, 1e6), score_fills(lucky, 1e6)
        self.assertGreater(a["score"], 70)
        self.assertLess(b["score"], 40)
        self.assertGreater(b["top_win_share"], 0.99)       # semua untung dari satu trade
        self.assertLess(b["detail"]["pf_robust"], 0.1)    # tanpa satu trade beruntung, hampir tak ada untung

    def test_fills_of_same_order_form_one_trade_and_fees_count(self):
        fs = [dict(fill(1, 50, fee=2.0)), dict(fill(1, 50, fee=2.0))] + [fill(i, 10) for i in range(2, 8)]
        q = score_fills(fs)
        self.assertEqual(q["n_trades"], 7)                  # dua fill beroid sama = 1 trade
        self.assertAlmostEqual(q["total_pnl"], 96 + 60)     # 100 - 4 biaya, + 6 trade x 10

    def test_open_fills_ignored(self):
        fs = [{"coin": "BTC", "px": 1, "sz": 1, "side": "B", "ts": 1, "dir": "Open Long", "closed_pnl": 0.0, "fee": 1.0, "oid": 1}]
        self.assertEqual(score_fills(fs)["n_trades"], 0)

    def test_drawdown_lowers_score(self):
        mk = lambda i: fill(i, 50 if i % 5 else -20, day=i % 20)
        smooth = [mk(i) for i in range(40)]
        crash = [mk(i) for i in range(20)] + [fill(100, -900, day=5)] + [mk(i + 200) for i in range(19)]
        a, b = score_fills(crash, 2000), score_fills(smooth, 2000)
        self.assertLess(a["score"], b["score"])
        self.assertGreater(a["max_dd_pct"], 0.3)

    def test_grades(self):
        self.assertEqual([grade_of(x) for x in (None, 80, 60, 45, 10)], ["?", "A", "B", "C", "D"])

    def test_parse_fills_and_synth_roundtrip(self):
        fills = HyperliquidClient.parse_fills(synth_fills("0x" + "7" * 40))
        self.assertTrue(all(isinstance(f["closed_pnl"], float) for f in fills))
        q = score_fills(fills, 1e6)
        self.assertEqual(q["n_trades"], 90)
        self.assertIsNotNone(q["score"])
        self.assertEqual(HyperliquidClient.parse_fills({"error": "x"}), [])  # respons aneh tidak membuat crash


def curve(vals, start=1_700_000_000, step=43200):
    return [(start + i * step, v) for i, v in enumerate(vals)]


def portfolio(pnl_month, pnl_all=None, av=5e6, hist_start_days=60, step=43200):
    flat = lambda c: [(t, av) for t, _ in c]
    m = curve(pnl_month, step=step)
    a = curve(pnl_all or pnl_month, start=1_700_000_000 - hist_start_days * DAY + (0 if pnl_all else hist_start_days * DAY), step=step)
    return {"month": {"av": flat(m), "pnl": m}, "allTime": {"av": flat(a), "pnl": a}}


GOOD = [fill(i, 100 if i % 5 else -40, day=i % 25) for i in range(60)]


class PortfolioScoreTests(unittest.TestCase):
    def test_curve_stats_drawdown_and_consistency(self):
        st = curve_stats(curve([5e6] * 6), curve([0, 100, 200, 120, 220, 300]))
        self.assertAlmostEqual(st["dd_usd"], 80.0)
        self.assertAlmostEqual(st["dd_vs_gain"], 80 / 300)
        self.assertAlmostEqual(st["pos_share"], 4 / 5)
        self.assertIsNone(curve_stats(curve([1, 1]), curve([0, 1])))             # terlalu sedikit titik
        loss = curve_stats(curve([1e6] * 4), curve([0, -50, -80, -60]))
        self.assertEqual(loss["dd_vs_gain"], 1.0)                                  # tanpa laba tapi ada drawdown

    def test_drawdown_comes_from_portfolio_and_hits_score(self):
        smooth = portfolio([i * 1000.0 for i in range(40)])
        crash = portfolio([i * 1000.0 for i in range(20)] + [20000 - 15000] + [5000 + i * 1000.0 for i in range(19)])
        a, b = score_fills(GOOD, 5e6, smooth), score_fills(GOOD, 5e6, crash)
        self.assertEqual(a["detail"]["dd_source"], "portfolio")
        self.assertEqual(a["max_dd_pct"], 0.0)
        self.assertGreater(b["detail"]["dd_vs_gain"], 0.4)
        self.assertGreater(b["max_dd_pct"], a["max_dd_pct"])
        self.assertGreater(a["score"], b["score"])

    def test_large_account_small_dd_pct_still_penalised_vs_gain(self):
        # akun $100M: drawdown $1M hanya 1% akun, tetapi menghapus seluruh laba -> tetap dinilai buruk
        pf = portfolio([0, 500_000, 1_000_000, 0, 200_000, 400_000], av=1e8)
        r = score_fills(GOOD, 1e8, pf)
        self.assertLess(r["max_dd_pct"], 0.02)
        self.assertGreater(r["detail"]["dd_vs_gain"], 2.0)
        self.assertLess(r["detail"]["parts"]["drawdown"], 0.55)

    def test_growing_account_does_not_inflate_drawdown_pct(self):
        # sepanjang waktu: akun kecil ($2K) dulu rugi $1K lalu tumbuh jadi $50M; bulan ini mulus
        n = 40
        all_pnl = [0, 500, -500] + [i * 10_000.0 for i in range(1, n - 2)]
        all_av = [2000.0, 2500.0, 1000.0] + [5e7] * (n - 3)
        a = curve(all_pnl, start=1_700_000_000 - 90 * DAY, step=86400)
        m = curve([i * 1000.0 for i in range(40)])
        pf = {"month": {"av": [(t, 5e7) for t, _ in m], "pnl": m}, "allTime": {"av": list(zip([t for t, _ in a], all_av)), "pnl": a}}
        r = score_fills(GOOD, 5e7, pf)
        self.assertLess(r["max_dd_pct"], 0.001)                       # pakai bulan terakhir, bukan masa akun kecil
        st = curve_stats(list(zip([t for t, _ in a], all_av)), a)
        self.assertGreater(st["dd_pct"], 0.4)                          # per-titik: rugi $1K dari akun $2.5K memang besar saat itu

    def test_short_fill_span_is_ok_when_account_history_is_long(self):
        burst = [fill(i, 100 if i % 4 else -50, day=0) for i in range(60)]         # semua fill dalam hitungan detik
        pf = portfolio([i * 500.0 for i in range(40)])
        r = score_fills(burst, 5e6, pf)
        self.assertLess(r["span_days"], 0.01)
        self.assertGreaterEqual(r["detail"]["horizon_days"], 19.0)                  # horizon dari riwayat akun, bukan dari fill
        self.assertGreater(r["detail"]["confidence"], 0.9)

    def test_young_account_is_shrunk_toward_neutral(self):
        burst = [fill(i, 100 if i % 5 else -40, day=0) for i in range(60)]
        young = portfolio([i * 500.0 for i in range(6)], pnl_all=[i * 500.0 for i in range(6)], step=3600)   # riwayat ~5 jam
        old = portfolio([i * 500.0 for i in range(40)])
        self.assertLess(score_fills(burst, 5e6, young)["score"], score_fills(burst, 5e6, old)["score"])
        self.assertLess(score_fills(burst, 5e6, young)["detail"]["confidence"], 0.2)

    def test_hft_and_arb_caps(self):
        hft = [fill(i, 100 if i % 4 else -50, day=0) for i in range(400)]          # 400 trade dalam <1 menit
        pf = portfolio([i * 1000.0 for i in range(40)])
        r = score_fills(hft, 5e6, pf)
        self.assertTrue(r["detail"]["hft"])
        self.assertLessEqual(r["score"], 40.0)
        arb = [fill(i, 10, day=i % 25) for i in range(60)]                          # 100% menang, laju wajar
        r2 = score_fills(arb, 5e6, pf)
        self.assertTrue(r2["detail"]["arb_like"])
        self.assertFalse(r2["detail"]["hft"])
        self.assertLessEqual(r2["score"], 70.0)

    def test_falls_back_to_fills_without_portfolio(self):
        r = score_fills(GOOD, 5e6, None)
        self.assertEqual(r["detail"]["dd_source"], "fills")
        self.assertIsNotNone(r["score"])

    def test_parse_portfolio_real_shape(self):
        raw = [["day", {"accountValueHistory": [[1795045673182, "88452374.37"], [1795134838554, "91368971.85"]],
                        "pnlHistory": [[1795045673182, "0.0"], [1795134838554, "831040.62"]], "vlm": "536989979.55"}],
               ["month", {"accountValueHistory": [], "pnlHistory": [], "vlm": "1.0"}], ["rusak", "x"]]
        pf = HyperliquidClient.parse_portfolio(raw)
        self.assertEqual(set(pf), {"day", "month"})
        self.assertAlmostEqual(pf["day"]["pnl"][-1][1], 831040.62)
        self.assertAlmostEqual(pf["day"]["av"][0][0], 1795045673.182)
        self.assertEqual(HyperliquidClient.parse_portfolio({"error": 1}), {})


class FakeHttp:
    def __init__(self, pages):
        self.pages, self.calls = list(pages), []

    def post(self, url, json_body=None, **kw):
        from collections import namedtuple
        self.calls.append(json_body)
        return namedtuple("R", "data")(self.pages.pop(0) if self.pages else [])


def raw_fill(t, tid):
    return {"coin": "BTC", "px": "1", "sz": "1", "side": "A", "time": t, "dir": "Close Long", "closedPnl": "1", "fee": "0", "oid": tid, "tid": tid}


class FillsHistoryTests(unittest.TestCase):
    def test_pagination_dedupes_boundary_and_stops(self):
        p1 = [raw_fill(1_000_000 + i, i) for i in range(2000)]
        p2 = [p1[-1]] + [raw_fill(1_002_000 + i, 5000 + i) for i in range(5)]       # halaman 2 mengulang baris batas
        http = FakeHttp([p1, p2])
        got = HyperliquidClient(http).fills_history("0xabc", days=30, now=2_000_000)
        self.assertEqual(len(got), 2005)
        self.assertEqual(len(http.calls), 2)
        self.assertEqual(http.calls[0]["startTime"], int((2_000_000 - 30 * 86400) * 1000))
        self.assertEqual(http.calls[1]["startTime"], 1_000_000 + 1999)

    def test_max_pages_respected(self):
        pages = [[raw_fill(i * 10_000 + j, i * 10_000 + j) for j in range(2000)] for i in range(10)]
        http = FakeHttp(pages)
        got = HyperliquidClient(http).fills_history("0xabc", max_pages=3, now=10_000_000)
        self.assertEqual(len(http.calls), 3)
        self.assertEqual(len(got), 6000)


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.app, self.tr = make_app()
        apply_leaderboard(self.app, self.app.hyperliquid().leaderboard())

    def test_batch_limit_then_rest_and_not_stale(self):
        self.app.cfg.update({"hyperliquid": {"quality_batch": 5}}, save=False)
        self.assertEqual(refresh_quality(self.app, now=1000), (5, 0))
        self.assertEqual(refresh_quality(self.app, now=1001), (3, 0))
        self.assertEqual(refresh_quality(self.app, now=1002), (0, 0))               # semua masih segar
        self.assertEqual(refresh_quality(self.app, now=1002 + 22000)[0], 5)         # basi -> dihitung ulang
        self.assertEqual(len(self.app.db.quality_map()), 8)

    def test_uses_portfolio_and_falls_back_when_endpoints_fail(self):
        self.app.cfg.update({"hyperliquid": {"quality_batch": 100}}, save=False)
        refresh_quality(self.app, now=1000)
        srcs = {q["detail"]["dd_source"] for q in self.app.db.quality_map().values() if q["score"] is not None}
        self.assertEqual(srcs, {"portfolio"})
        self.assertTrue(all(q["detail"]["v"] == QV for q in self.app.db.quality_map().values()))
        self.tr.no_by_time = self.tr.no_portfolio = True                            # kedua endpoint baru gagal
        self.app.db.exec("UPDATE wallet_quality SET updated_at=0")
        self.assertEqual(refresh_quality(self.app, now=1000 + 30 * 86400)[1], 0)    # tetap berhasil lewat userFills + kurva fill
        srcs = {q["detail"]["dd_source"] for q in self.app.db.quality_map().values() if q["score"] is not None}
        self.assertEqual(srcs, {"fills"})

    def test_old_formula_version_is_recomputed_even_if_fresh(self):
        self.app.cfg.update({"hyperliquid": {"quality_batch": 100}}, save=False)
        refresh_quality(self.app, now=1000)
        self.app.db.exec("UPDATE wallet_quality SET detail='{}'")                   # meniru skor lama tanpa versi
        self.assertEqual(refresh_quality(self.app, now=1001)[0], 8)
        self.assertEqual(refresh_quality(self.app, now=1002)[0], 0)

    def test_one_failure_isolated(self):
        bad = self.app.db.watched_wallets()[0]["address"]
        self.tr.fail_hl_for.add(bad)
        self.app.cfg.update({"hyperliquid": {"quality_batch": 100}}, save=False)
        self.assertEqual(refresh_quality(self.app, now=1000), (7, 1))
        self.assertNotIn(bad, self.app.db.quality_map())

    def test_consensus_weighted_by_score(self):
        poll_wallets(self.app, now=1000)
        refresh_quality(self.app, now=1000)
        rows = {r["coin"]: r for r in self.app.db.consensus(include_bots=False)}
        eth = rows["ETH"]
        self.assertGreater(eth["w_long_usd"], 0)
        self.assertLess(eth["w_long_usd"], eth["long_usd"])        # bobot <= 1
        self.assertTrue(0 <= eth["w_long_pct"] <= 100)

    def test_alert_quality_filter(self):
        tg = {"telegram": {"lang": "id", "bot_token": "1:X", "chat_id": "1", "min_notional_usd": 1, "min_quality": 60, "max_per_minute": 10}}
        app, tr = make_app(tg)
        a_hi, a_lo, a_none = "0x" + "a" * 40, "0x" + "b" * 40, "0x" + "c" * 40
        for a, s in ((a_hi, 80.0), (a_lo, 30.0)):
            app.db.save_quality(a, {"score": s, "grade": "A", "n_trades": 40, "win_rate": .6, "profit_factor": 2, "pos_day_share": .6,
                                    "top_win_share": .2, "max_dd_pct": .1, "total_pnl": 1, "avg_win": 1, "avg_loss": 1, "span_days": 5}, 1)
        for i, a in enumerate((a_hi, a_lo, a_none)):
            app.db.add_event({"kind": "HL", "type": "OPEN", "address": a, "coin": "BTC", "side": "LONG", "size": 1, "notional": 1e6,
                              "entry_px": 1, "leverage": 5, "liq_px": None, "upnl": 0, "title": "BUKA LONG BTC", "ts": 1000, "dedupe_key": f"q{i}"})
        self.assertEqual(process_alerts(app, now=1010), 1)          # hanya paus berskor >= 60
        self.assertIn("Skor <b>80/100", tr.telegram_sent[0]["text"])


class OutcomeTests(unittest.TestCase):
    def setUp(self):
        self.app, self.tr = make_app()
        apply_leaderboard(self.app, self.app.hyperliquid().leaderboard())
        self.addr = self.app.db.watched_wallets()[0]["address"]

    def add(self, i, side, ts=1000.0, base=100.0, typ="OPEN", coin="BTC"):
        self.app.db.add_outcome(i, self.addr, coin, side, typ, ts, base)

    def row(self, i):
        return self.app.db.one("SELECT * FROM event_outcomes WHERE event_id=?", (i,))

    def test_entries_recorded_from_diff_but_not_exits(self):
        self.app.mids = {"BTC": 94000.0, "ETH": 3200.0}
        self.tr.phase = 0
        poll_wallets(self.app, now=1000)
        self.tr.phase = 1
        poll_wallets(self.app, now=2000)
        rows = self.app.db.q("SELECT * FROM event_outcomes")
        self.assertTrue(rows)
        self.assertTrue(all(r["type"] in ("OPEN", "INCREASE", "FLIP") for r in rows))
        btc = [r for r in rows if r["coin"] == "BTC"][0]
        self.assertEqual(btc["base_px"], 94000.0)          # harga tengah, bukan entry paus

    def test_returns_signed_by_side_and_horizons(self):
        self.add(1, "LONG")
        self.add(2, "SHORT")
        self.app.mids = {"BTC": 110.0}
        self.assertEqual(process_outcomes(self.app, now=1000 + 3600 + 60), 2)
        self.assertAlmostEqual(self.row(1)["r_1h"], 10.0)
        self.assertAlmostEqual(self.row(2)["r_1h"], -10.0)    # short rugi saat harga naik
        self.assertIsNone(self.row(1)["r_24h"])               # belum jatuh tempo
        self.assertEqual(self.row(1)["done"], 1)
        self.app.mids = {"BTC": 90.0}
        process_outcomes(self.app, now=1000 + DAY + 60)
        self.assertAlmostEqual(self.row(1)["r_24h"], -10.0)
        self.assertAlmostEqual(self.row(2)["r_24h"], 10.0)

    def test_late_horizon_is_skipped_not_misattributed(self):
        self.add(1, "LONG")
        self.app.mids = {"BTC": 200.0}
        process_outcomes(self.app, now=1000 + 3 * DAY)        # server mati lama
        r = self.row(1)
        self.assertIsNone(r["r_1h"])
        self.assertIsNone(r["r_24h"])
        self.assertEqual(r["done"], 3)                        # 1h & 24h ditutup tanpa hasil
        process_outcomes(self.app, now=1000 + 7 * DAY + 100)
        self.assertAlmostEqual(self.row(1)["r_7d"], 100.0)
        self.assertEqual(self.row(1)["done"], 7)

    def test_missing_price_retries_within_tolerance(self):
        self.add(1, "LONG")
        self.app.mids = {}
        self.assertEqual(process_outcomes(self.app, now=1000 + 3700), 0)
        self.app.mids = {"BTC": 101.0}
        self.assertEqual(process_outcomes(self.app, now=1000 + 3800), 1)
        self.assertAlmostEqual(self.row(1)["r_1h"], 1.0)

    def test_summary_groups_and_excludes_bots(self):
        self.add(1, "LONG")
        self.add(2, "LONG", typ="INCREASE")
        self.app.mids = {"BTC": 110.0}
        process_outcomes(self.app, now=1000 + 3700)
        s = summarize(self.app)
        self.assertEqual(s["n_events"], 2)
        self.assertEqual(s["overall"]["1h"]["n"], 2)
        self.assertEqual(s["overall"]["1h"]["hit_rate"], 1.0)
        self.assertEqual(s["overall"]["24h"]["n"], 0)
        self.assertEqual(s["pending"]["24h"], 2)
        self.assertEqual(set(s["by_type"]), {"OPEN", "INCREASE"})
        self.app.db.exec("UPDATE wallets SET is_bot=1 WHERE address=?", (self.addr,))
        self.assertEqual(summarize(self.app)["n_events"], 0)
        self.assertEqual(summarize(self.app, include_bots=True)["n_events"], 2)


if __name__ == "__main__":
    unittest.main()
