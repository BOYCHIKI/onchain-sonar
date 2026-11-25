import unittest

from sonar.analysis import rank, solpnl
from sonar.db import DB

DAY = 86400
NOW = 10_000_000.0


def trade(ts, side, mint, qty, usd):
    return {"ts": ts, "sig": f"{mint}{ts}{side}", "mint": mint, "side": side, "qty": qty, "usd": usd}


def round_trip(mint, buy_usd, sell_usd, day=3, qty=1000.0):
    return [trade(NOW - day * DAY, "BUY", mint, qty, buy_usd), trade(NOW - day * DAY + 3600, "SELL", mint, qty, sell_usd)]


class MetricTests(unittest.TestCase):
    def test_roi_profit_factor_win_rate_and_luck_share(self):
        t = round_trip("A", 100, 300) + round_trip("B", 100, 150) + round_trip("C", 100, 50)       # +200, +50, -50
        m = solpnl.compute(t, NOW)
        self.assertAlmostEqual(m["pnl_all"], 200.0)
        self.assertAlmostEqual(m["roi"], 200 / 300)                                                 # profit / modal yang terjual
        self.assertAlmostEqual(m["profit_factor"], 250 / 50)
        self.assertAlmostEqual(m["top_win_share"], 200 / 250)
        self.assertAlmostEqual(m["win_rate"], 2 / 3)
        self.assertEqual(m["tokens"], 3)

    def test_entry_market_cap_uses_first_buy_price_and_supply(self):
        t = round_trip("A", 100, 300, qty=1000.0) + round_trip("B", 100, 120, qty=500.0)
        supply = {"A": 1_000_000.0, "B": 10_000_000.0}                                              # harga masuk A=0,1 -> MC 100K; B=0,2 -> MC 2M
        m = solpnl.compute(t, NOW, supply_of=supply.get)
        self.assertEqual(m["early_pct"], 0.5)
        self.assertAlmostEqual(m["median_entry_mc"], 2_000_000.0)                                   # median dari dua nilai = elemen atas
        self.assertIsNone(solpnl.compute(t, NOW)["median_entry_mc"])                                # suplai tak diketahui: tidak menebak

    def test_no_loss_gives_capped_profit_factor_and_none_when_nothing_won(self):
        self.assertEqual(solpnl.compute(round_trip("A", 100, 200), NOW)["profit_factor"], 99.0)
        self.assertIsNone(solpnl.compute(round_trip("A", 100, 100), NOW)["profit_factor"])


class ScoreTests(unittest.TestCase):
    def good(self, n):
        t = []
        for i in range(n):
            t += round_trip(f"M{i}", 100, 220 if i % 4 else 80, day=2 + i % 20)
        return t

    def test_sample_size_matters(self):
        few = solpnl.compute(self.good(3), NOW)
        many = solpnl.compute(self.good(12), NOW)
        self.assertGreater(many["score"], few["score"])                                            # lebih banyak token ditutup = lebih yakin
        self.assertGreater(many["score"], 40)

    def test_luck_penalty_bot_and_losers(self):
        lucky = round_trip("W", 100, 5000, day=3) + round_trip("a", 100, 101, day=4) + round_trip("b", 100, 101, day=5) + round_trip("c", 100, 101, day=6)
        spread = round_trip("W", 100, 400, day=3) + round_trip("a", 100, 401, day=4) + round_trip("b", 100, 402, day=5) + round_trip("c", 100, 403, day=6)
        ls, ss = solpnl.compute(lucky, NOW), solpnl.compute(spread, NOW)
        self.assertGreater(ls["top_win_share"], 0.7)
        self.assertLessEqual(ls["score"], solpnl.quality_score({**ls, "top_win_share": 0.5}) * 0.7 + 0.1)   # penalti 0,7
        self.assertIsNone(solpnl.quality_score({"hft": True, "tokens": 20, "pnl_30d": 1e6}))        # bot tidak diberi skor
        loser = solpnl.compute(round_trip("A", 100, 40) + round_trip("B", 100, 60), NOW)
        self.assertEqual(loser["score"], 0.0)
        self.assertIsNone(solpnl.quality_score({"tokens": 0}))
        self.assertIsNotNone(ss["score"])

    def test_short_burst_of_swaps_is_not_a_bot(self):
        burst = [trade(NOW - i * 60, "BUY" if i % 2 else "SELL", "X", 1, 1) for i in range(20)]       # 20 swap dalam 20 menit
        self.assertFalse(solpnl.compute(burst, NOW)["hft"])
        many = [trade(NOW - i, "BUY" if i % 2 else "SELL", "X", 1, 1) for i in range(100)]
        self.assertTrue(solpnl.compute(many, NOW)["hft"])

    def test_grades(self):
        self.assertEqual([solpnl.grade_of(x) for x in (80, 60, 45, 10, None)], ["A", "B", "C", "D", "?"])


class RankSortTests(unittest.TestCase):
    def test_sort_by_score_and_hyperliquid_quality(self):
        db = DB()
        m = solpnl.compute(round_trip("A", 100, 300), NOW)
        rank.save_dex(db, "SolHighPnl", {**m, "pnl_30d": 9_000_000.0, "score": 20.0}, False, 0, NOW)
        rank.save_dex(db, "SolHighScore", {**m, "pnl_30d": 1_000.0, "score": 80.0}, False, 0, NOW)
        rank.save_hl(db, [{"address": "0xhl", "display_name": "", "week_pnl": 1, "month_pnl": 5_000_000.0, "alltime_pnl": 9e6, "account_value": 1e6, "month_vlm": 1e6}], lambda r: (False, ""))
        db.exec("INSERT INTO wallet_quality(address,score,grade,n_trades,total_pnl,detail) VALUES('0xhl',65,'B',50,1,'{}')")
        by_pnl = rank.leaderboard(db, window="30d")["rows"]
        self.assertEqual(by_pnl[0]["address"], "SolHighPnl")
        by_score = rank.leaderboard(db, window="30d", sort="score")["rows"]
        self.assertEqual([r["address"] for r in by_score], ["SolHighScore", "0xhl", "SolHighPnl"])   # HL memakai skor kualitas dompet
        self.assertEqual((by_score[0]["grade"], by_score[1]["grade"]), ("A", "B"))
        self.assertAlmostEqual(by_score[0]["detail"]["roi"], m["roi"])
        self.assertEqual(rank.leaderboard(db, platform="hyperliquid", sort="score")["rows"][0]["address"], "0xhl")


if __name__ == "__main__":
    unittest.main()


class CoverageTests(unittest.TestCase):
    def test_partial_history_is_not_ranked_on_longer_windows(self):
        db = DB()
        m = solpnl.compute(round_trip("A", 100, 300), NOW)
        rank.save_dex(db, "ShortSpan", {**m, "span_days": 2.0, "pnl_30d": 9_000_000.0, "pnl_7d": 9_000_000.0}, True, 0, NOW)        # hanya 2 hari tercakup
        rank.save_dex(db, "FullSpan", {**m, "span_days": 40.0, "pnl_30d": 500.0, "pnl_7d": 100.0}, True, 0, NOW)
        rank.save_dex(db, "Complete", {**m, "span_days": 1.0, "pnl_30d": 200.0, "pnl_7d": 50.0}, False, 0, NOW)                     # riwayat habis = lengkap
        r30 = [x["address"] for x in rank.leaderboard(db, platform="solana_dex", window="30d")["rows"]]
        self.assertEqual(r30, ["FullSpan", "Complete"])                                           # ShortSpan (parsial < 30 hari) tidak ikut
        r7 = [x["address"] for x in rank.leaderboard(db, platform="solana_dex", window="7d")["rows"]]
        self.assertEqual(r7, ["FullSpan", "Complete"])
        rall = [x["address"] for x in rank.leaderboard(db, platform="solana_dex", window="all")["rows"]]
        self.assertIn("ShortSpan", rall)                                                          # jendela "semua" = apa yang tercakup, ditandai parsial
