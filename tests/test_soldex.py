import json
import unittest

from sonar.analysis import rank, solpnl
from sonar.config import Config
from sonar.db import DB
from sonar.workers.soldex import candidates, process_soldex

W = "WaLLet1111111111111111111111111111111111111"
MINT = "MintAAAA1111111111111111111111111111111111"
MINT2 = "MintBBBB1111111111111111111111111111111111"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
DAY = 86400


def tx(ts, sol=0.0, token=None, qty=0.0, wallet=W, fee_payer=True, extra_tokens=None, sig=None, kind="SWAP"):
    """Transaksi Helius sederhana: perubahan SOL dan satu token milik dompet."""
    changes = []
    if token:
        changes.append({"userAccount": wallet, "mint": token, "rawTokenAmount": {"tokenAmount": str(int(qty * 1e6)), "decimals": 6}})
    for m, q in (extra_tokens or {}).items():
        changes.append({"userAccount": wallet, "mint": m, "rawTokenAmount": {"tokenAmount": str(int(q * 1e6)), "decimals": 6}})
    return {"type": kind, "timestamp": ts, "signature": sig or f"s{ts}", "feePayer": wallet if fee_payer else "other", "fee": 5000,
            "accountData": [{"account": wallet, "nativeBalanceChange": int(sol * 1e9) - (5000 if fee_payer else 0), "tokenBalanceChanges": changes}]}


class ParseTests(unittest.TestCase):
    def test_buy_sell_and_fee_added_back(self):
        b = solpnl.parse_swap(tx(1000, sol=-1.0, token=MINT, qty=500.0), W, 100.0)
        self.assertEqual((b["side"], b["qty"], round(b["usd"], 2)), ("BUY", 500.0, 100.0))               # biaya jaringan tidak ikut dihitung
        s = solpnl.parse_swap(tx(2000, sol=2.0, token=MINT, qty=-500.0), W, 100.0)
        self.assertEqual((s["side"], round(s["usd"], 2)), ("SELL", 200.0))

    def test_stablecoin_quote_and_skips(self):
        t = tx(1000, token=MINT, qty=10.0, extra_tokens={USDC: -50.0})
        self.assertEqual(round(solpnl.parse_swap(t, W, 100.0)["usd"], 2), 50.0)                          # USDC sebagai quote
        self.assertIsNone(solpnl.parse_swap(tx(1000, sol=-1.0, token=MINT, qty=5.0, extra_tokens={MINT2: 3.0}), W, 100.0))   # dua token: dilewati
        self.assertIsNone(solpnl.parse_swap(tx(1000, sol=1.0, token=MINT, qty=5.0), W, 100.0))            # arah tidak berlawanan
        self.assertIsNone(solpnl.parse_swap(tx(1000, sol=-1.0, token=MINT, qty=5.0, kind="TRANSFER"), W, 100.0))
        self.assertIsNone(solpnl.parse_swap(tx(1000, sol=-1.0, token=MINT, qty=5.0), W, None))            # tanpa harga SOL: tidak menebak


class ComputeTests(unittest.TestCase):
    def trades(self, now):
        mk = lambda ts, side, qty, usd, mint=MINT: {"ts": ts, "sig": str(ts), "mint": mint, "side": side, "qty": qty, "usd": usd}
        return [mk(now - 20 * DAY, "BUY", 1000, 100), mk(now - 2 * DAY, "SELL", 500, 300),          # 300 - 50*... lihat tes
                mk(now - 1 * DAY, "BUY", 100, 40, MINT2), mk(now - 1 * DAY + 60, "SELL", 100, 10, MINT2)]

    def test_average_cost_realized_and_windows(self):
        now = 10 * DAY * 100
        r = solpnl.compute(self.trades(now), now)
        self.assertAlmostEqual(r["pnl_all"], (300 - 50.0) + (10 - 40.0))                             # jual 500 dari 1000 (biaya 100): biaya 50
        self.assertAlmostEqual(r["pnl_7d"], r["pnl_all"])                                            # semua penjualan dalam 7 hari terakhir
        self.assertEqual((r["tokens"], r["swaps"]), (2, 4))
        self.assertEqual(r["win_rate"], 0.5)                                                         # satu token untung, satu rugi
        self.assertFalse(r["hft"])
        self.assertIsNone(solpnl.compute([], now))

    def test_old_sale_excluded_from_7d_and_hft_flag(self):
        now = 10 * DAY * 100
        t = [{"ts": now - 20 * DAY, "sig": "a", "mint": MINT, "side": "BUY", "qty": 10, "usd": 10},
             {"ts": now - 19 * DAY, "sig": "b", "mint": MINT, "side": "SELL", "qty": 10, "usd": 50}]
        r = solpnl.compute(t, now)
        self.assertEqual((r["pnl_7d"], r["pnl_30d"], r["pnl_all"]), (0, 40.0, 40.0))
        many = [{"ts": now - i, "sig": str(i), "mint": MINT, "side": "BUY" if i % 2 else "SELL", "qty": 1, "usd": 1} for i in range(400)]
        self.assertTrue(solpnl.compute(many, now)["hft"])                                            # 400 swap dalam ~7 menit = bot


class App:
    def __init__(self):
        self.db = DB()
        self.cfg = Config()
        self._helius_http = None

    def native_price(self, chain):
        return 100.0, 0


class WorkerTests(unittest.TestCase):
    def seed(self, db, now):
        holders = [{"owner": "PoolPool1111111111111111111111111111111111", "pct": 60.0}, {"owner": W, "pct": 2.0}, {"owner": "Dev11111111111111111111111111111111111111", "pct": 1.0},
                   {"owner": "Snipe111111111111111111111111111111111111", "pct": 1.0}, {"owner": "Tiny1111111111111111111111111111111111111", "pct": 0.1}]
        bundle = {"wallets": [{"owner": "Snipe111111111111111111111111111111111111", "kind": "sniper", "pct": 1.0}]}
        db.exec("INSERT INTO sol_tokens(mint,status,added_at,auto,creator,last_scan,holders,bundle) VALUES('m1','done',1,0,'Dev11111111111111111111111111111111111111',?,?,?)",
                (now - 100, json.dumps(holders), json.dumps(bundle)))

    def test_candidates_exclude_pool_creator_snipers_and_tiny(self):
        db, now = DB(), 10_000_000.0
        self.seed(db, now)
        self.assertEqual(candidates(db, now), [W])

    def test_process_ranks_wallet_respects_cap_and_recheck(self):
        a, now = App(), 10_000_000.0
        self.seed(a.db, now)
        pages = {W: [tx(now - 3 * DAY, sol=-1.0, token=MINT, qty=100.0), tx(now - 1 * DAY, sol=3.0, token=MINT, qty=-100.0)][::-1]}   # terbaru dulu
        fetch = lambda addr, before: [] if before else pages[addr]              # halaman kedua kosong = riwayat habis
        out = process_soldex(a, now=now, fetch_page=fetch)
        self.assertEqual((out["address"], out["ranked"], out["partial"]), (W, True, False))
        row = rank.leaderboard(a.db, platform="solana_dex", window="7d")["rows"][0]
        self.assertAlmostEqual(row["pnl"], 200.0)                                                    # 3 SOL x 100 - 1 SOL x 100
        self.assertEqual(row["platform_name"], "Solana DEX")
        self.assertEqual(process_soldex(a, now=now + 10, fetch_page=fetch)["skipped"], "no_candidates")   # sudah diperiksa < 3 hari
        a.cfg.data["helius"]["max_wallets_per_day"] = 1
        self.assertEqual(process_soldex(a, now=now + 20, fetch_page=fetch)["skipped"], "daily_cap")

    def test_hft_wallet_is_hidden_and_paging_marks_partial(self):
        a, now = App(), 10_000_000.0
        self.seed(a.db, now)
        page = [tx(now - i, sol=-0.01 if i % 2 else 0.011, token=MINT, qty=1.0 if i % 2 else -1.0, sig=f"x{i}") for i in range(100)]
        calls = []

        def fetch(addr, before):
            calls.append(before)
            return page
        out = process_soldex(a, now=now, fetch_page=fetch)
        self.assertTrue(out["partial"])
        self.assertEqual(len(calls), 3)                                                              # batas halaman per dompet
        self.assertEqual(rank.leaderboard(a.db, platform="solana_dex", window="all")["rows"], [])    # bot disembunyikan bawaan
        self.assertEqual(len(rank.leaderboard(a.db, platform="solana_dex", window="all", include_bots=True)["rows"]), 1)

    def test_no_key_and_errors_are_reported(self):
        a, now = App(), 10_000_000.0
        self.seed(a.db, now)
        self.assertEqual(process_soldex(a, now=now)["skipped"], "nokey")

        def boom(addr, before):
            raise RuntimeError("429")
        out = process_soldex(a, now=now, fetch_page=boom)
        self.assertIn("429", out["error"])
        self.assertIn("429", a.db.kv_get("sdx_status")["error"])
        self.assertEqual(a.db.kv_get("sdx_day:" + __import__("time").strftime("%Y%m%d", __import__("time").gmtime(now)), 0), 0)   # gagal tidak memakai jatah harian


if __name__ == "__main__":
    unittest.main()


class KolCandidateTests(unittest.TestCase):
    def test_madeonsol_kols_come_first(self):
        db, now = DB(), 10_000_000.0
        kol = "KoL" + "1" * 41
        db.exec("INSERT INTO trader_rank(platform,address,name,pnl_30d,pnl_7d,pnl_all,is_bot) VALUES('solana_kol',?,'Kolly',1000,10,5000,0)", (kol,))
        WorkerTests().seed(db, now)
        self.assertEqual(candidates(db, now), [kol, W])                                              # KOL dulu, lalu pemegang token


class FailingWalletTests(unittest.TestCase):
    def test_bad_wallet_does_not_block_the_queue(self):
        a, now = App(), 10_000_000.0
        WorkerTests().seed(a.db, now)

        def boom(addr, before):
            raise RuntimeError("HTTP 404")
        self.assertIn("404", process_soldex(a, now=now, fetch_page=boom)["error"])
        self.assertEqual(process_soldex(a, now=now + 90, fetch_page=boom)["skipped"], "no_candidates")     # tidak dicoba terus-menerus
        self.assertEqual(candidates(a.db, now + 7 * 3600), [W])                                            # dicoba lagi sekitar 6 jam kemudian
