import unittest

from sonar.analysis import rank
from sonar.db import DB


def row(addr, week, month, alltime, equity=2_000_000.0, name="", vlm=1_000_000.0):
    return {"address": addr, "display_name": name, "week_pnl": week, "month_pnl": month, "alltime_pnl": alltime, "account_value": equity, "month_vlm": vlm}


def no_mm(r):
    return (r["address"] == "0xmm", "market maker")


class RankTests(unittest.TestCase):
    def seed(self):
        db = DB()
        rank.save_hl(db, [row("0xa", 1, 5, 100.0), row("0xb", 9, 3, 500.0, name="Bee"), row("0xmm", 99, 99, 9999.0), row("0xc", 2, 8, 300.0)], no_mm)
        db.exec("INSERT INTO wallets(address,watched) VALUES('0xb',1)")
        db.exec("INSERT INTO positions(address,coin,szi,side,entry_px,position_value,leverage,lev_type,liq_px,upnl,margin_used,roe,ts) VALUES('0xb','BTC',1,'LONG',1,1000,1,'c',0,0,0,0,0)")
        return db

    def test_sorted_by_window_and_market_makers_hidden(self):
        db = self.seed()
        r = rank.leaderboard(db, window="all")
        self.assertEqual([x["address"] for x in r["rows"]], ["0xb", "0xc", "0xa"])                 # market maker tidak ikut
        self.assertEqual([x["rank"] for x in r["rows"]], [1, 2, 3])
        self.assertEqual([x["address"] for x in rank.leaderboard(db, window="7d")["rows"]], ["0xb", "0xc", "0xa"])
        self.assertEqual(rank.leaderboard(db, window="30d")["rows"][0]["address"], "0xc")
        self.assertEqual(rank.leaderboard(db, window="all", include_bots=True)["rows"][0]["address"], "0xmm")

    def test_where_tracked_and_name(self):
        r = rank.leaderboard(self.seed(), window="all")["rows"]
        top = r[0]
        self.assertEqual((top["name"], top["platform_name"], top["tracked"], top["coins"]), ("Bee", "Hyperliquid", True, ["BTC"]))
        self.assertEqual(top["href"], "#/paus/0xb")
        self.assertFalse(r[1]["tracked"])
        self.assertEqual(r[1]["href"], "")                                                          # belum dipantau: tanpa tautan profil

    def test_save_hl_replaces_old_rows_and_caps(self):
        db = DB()
        rank.save_hl(db, [row(f"0x{i}", 0, 0, float(i)) for i in range(300)], lambda r: (False, ""))
        self.assertEqual(db.one("SELECT COUNT(*) AS n FROM trader_rank")["n"], rank.KEEP_HL)
        rank.save_hl(db, [row("0xonly", 0, 0, 1.0)], lambda r: (False, ""))
        self.assertEqual(db.one("SELECT COUNT(*) AS n FROM trader_rank")["n"], 1)

    def test_birdeye_goes_to_solana_and_filters(self):
        db = self.seed()
        rank.save_birdeye(db, [{"owner": "SoLWhale", "realized_pnl": 7_000_000.0, "total_value": 900_000.0, "volume_usd": 5e6, "trade_count": 40}], "7d")
        sol = rank.leaderboard(db, platform="solana", window="7d")
        self.assertEqual([x["address"] for x in sol["rows"]], ["SoLWhale"])
        self.assertEqual(sol["rows"][0]["platform_name"], "Solana DEX")
        self.assertEqual(rank.leaderboard(db, platform="solana", window="all")["rows"], [])          # Birdeye tidak punya PnL sepanjang waktu
        allp = rank.leaderboard(db, platform="all", window="7d")["rows"]
        self.assertEqual(allp[0]["address"], "SoLWhale")                                              # lintas platform terurut satu daftar
        self.assertEqual(sol["counts"], {"hyperliquid": 4, "solana": 1, "solana_kol": 0})
        self.assertIn("bukan saran finansial", sol["note"].lower())


if __name__ == "__main__":
    unittest.main()
