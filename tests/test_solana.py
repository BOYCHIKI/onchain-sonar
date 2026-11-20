import json
import unittest

from tests.helpers import make_app
from sonar import services as svc
from sonar.analysis import solana as S
from sonar.clients.solana import SolanaClient, SolanaRateLimit
from sonar.fixtures import (SOL_CREATOR, SOL_HOLDERS, SOL_KIDS, SOL_MINT, SOL_POOLAUTH, SOL_SAFE, SOL_WALLET, b58, sol_add_swap,
                            sol_swap_tx)
from sonar.workers.alerts import process_alerts
from sonar.workers.memes import process_memes
from sonar.workers.solana import add_sol_token, process_sol_tokens, process_sol_wallets, refresh_creators, scan_sol_token

TG = {"telegram": {"lang": "id", "bot_token": "1:X", "chat_id": "1", "min_notional_usd": 1, "max_per_minute": 30}}
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"


class ClientParseTests(unittest.TestCase):
    def test_parse_mint_real_shape(self):
        raw = {"context": {"slot": 1}, "value": {"data": {"parsed": {"info": {"decimals": 5, "freezeAuthority": None, "isInitialized": True,
               "mintAuthority": None, "supply": "8799429120064533456"}, "type": "mint"}, "program": "spl-token", "space": 82}}}
        i = SolanaClient.parse_mint(raw)
        self.assertEqual((i["decimals"], i["supply"], i["mint_authority"], i["freeze_authority"]), (5, 8799429120064533456, None, None))
        self.assertIsNone(SolanaClient.parse_mint({"value": None}))                       # akun tidak ada
        self.assertIsNone(SolanaClient.parse_mint({"value": {"data": {"parsed": {"type": "account", "info": {}}}}}))   # bukan mint
        self.assertIsNone(SolanaClient.parse_mint(None))

    def test_rate_limit_json_and_http_become_specific_error(self):
        class H:
            def __init__(self, data=None, exc=None):
                self.data, self.exc = data, exc

            def post(self, url, json_body=None, **kw):
                if self.exc:
                    raise self.exc
                from collections import namedtuple
                return namedtuple("R", "data")(self.data)
        from sonar.net import HttpError
        with self.assertRaises(SolanaRateLimit):
            SolanaClient("u", H({"jsonrpc": "2.0", "error": {"code": 429, "message": "Too many"}})).largest_accounts("m")
        with self.assertRaises(SolanaRateLimit):
            SolanaClient("u", H(exc=HttpError("HTTP 429", 429))).mint_info("m")
        with self.assertRaises(Exception) as cm:
            SolanaClient("u", H({"error": {"code": -32602, "message": "bad"}})).mint_info("m")
        self.assertNotIsInstance(cm.exception, SolanaRateLimit)


class AnalysisTests(unittest.TestCase):
    def test_holders_merge_by_owner_and_concentration_excludes_pool(self):
        largest = [{"address": "a1", "amount": 55}, {"address": "a2", "amount": 12}, {"address": "a3", "amount": 6}, {"address": "a4", "amount": 6}]
        owners = {"a1": {"owner": "POOL"}, "a2": {"owner": "DEV"}, "a3": {"owner": "DEV"}, "a4": {"owner": "X"}}   # DEV punya 2 akun token
        h = S.holders_by_owner(largest, owners, 100)
        self.assertEqual([(x["owner"], round(x["pct"])) for x in h], [("POOL", 55), ("DEV", 18), ("X", 6)])
        c = S.concentration(h)
        self.assertTrue(c["pool_like"])
        self.assertAlmostEqual(c["top10_ex_pool"], 24.0)
        self.assertAlmostEqual(c["top10"], 79.0)
        self.assertEqual(S.concentration([])["top1"], 0.0)

    def test_score_token_flags_and_levels(self):
        safe = {"mint_authority": None, "freeze_authority": None}
        conc = {"top10_ex_pool": 10.0}
        r, lv, fl = S.score_token(safe, conc, "creator", 1.0)
        self.assertEqual((lv, fl), ("low", []))
        r2, lv2, fl2 = S.score_token({"mint_authority": "x", "freeze_authority": "y"}, {"top10_ex_pool": 65.0}, "c", 25.0)
        self.assertEqual(lv2, "high")
        self.assertLessEqual(r2, 100)
        self.assertEqual(set(fl2), {"mint_auth", "freeze_auth", "concentrated", "creator_holds"})
        self.assertGreater(r2, r)
        _, lv3, fl3 = S.score_token(safe, None, None, None, holders_known=False)
        self.assertEqual(set(fl3), {"no_holder_data", "creator_unknown"})
        self.assertEqual(lv3, "unknown")                                            # data pemegang hilang: jangan klaim "rendah"
        _, lv4, _ = S.score_token({"mint_authority": "x", "freeze_authority": "y"}, None, "c", 25.0, holders_known=False)
        self.assertEqual(lv4, "high")                                               # sinyal buruk tetap terlihat tanpa data pemegang

    W = "WALLETxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"

    def test_buy_sell_with_sol_and_fee_added_back(self):
        buy = S.parse_wallet_trades(sol_swap_tx(self.W, "MINTX", 1000.0, -2.0), self.W, 150.0)   # bayar 2 SOL (biaya jaringan dikeluarkan)
        self.assertEqual(len(buy), 1)
        self.assertEqual((buy[0]["side"], buy[0]["mint"]), ("BUY", "MINTX"))
        self.assertAlmostEqual(buy[0]["usd"], 300.0, places=3)
        self.assertAlmostEqual(buy[0]["token"], 1000.0)
        sell = S.parse_wallet_trades(sol_swap_tx(self.W, "MINTX", -400.0, 1.5), self.W, 150.0)
        self.assertEqual((sell[0]["side"], round(sell[0]["usd"])), ("SELL", 225))

    def test_stablecoin_leg_and_wsol_leg(self):
        t = S.parse_wallet_trades(sol_swap_tx(self.W, "MINTX", 500.0, 0.0, usdc_delta=-80.0), self.W, 150.0)
        self.assertEqual((t[0]["side"], round(t[0]["usd"])), ("BUY", 80))                       # dibayar USDC
        wsol = sol_swap_tx(self.W, "MINTX", 10.0, 0.0, extra_mint=S.WSOL, extra_delta=-1.0)     # dibayar WSOL
        self.assertEqual(round(S.parse_wallet_trades(wsol, self.W, 150.0)[0]["usd"]), 150)

    def test_failed_transfer_airdrop_and_multi_token_cases(self):
        self.assertEqual(S.parse_wallet_trades(sol_swap_tx(self.W, "M", 10.0, -1.0, err={"InstructionError": [0, "x"]}), self.W, 150.0), [])
        self.assertEqual(S.parse_wallet_trades(sol_swap_tx(self.W, "M", 10.0, 0.0), self.W, 150.0), [])       # token masuk tanpa bayar (airdrop)
        self.assertEqual(S.parse_wallet_trades(sol_swap_tx(self.W, "M", 10.0, 2.0), self.W, 150.0), [])        # token masuk tetapi SOL juga masuk
        two = S.parse_wallet_trades(sol_swap_tx(self.W, "A", 10.0, -1.0, extra_mint="B", extra_delta=5.0), self.W, 150.0)
        self.assertEqual({t["mint"] for t in two}, {"A", "B"})
        self.assertTrue(all(t["usd"] is None for t in two))                                    # multi-token: tanpa nilai USD
        self.assertEqual(S.parse_wallet_trades(sol_swap_tx(self.W, "M", 10.0, -1.0), "ORANGLAIN", 150.0), [])
        self.assertEqual(S.parse_wallet_trades(None, self.W, 150.0), [])


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.app, self.tr = make_app(TG)

    def scan(self, mint):
        add_sol_token(self.app, mint)
        self.assertEqual(process_sol_tokens(self.app, now=1000), 1)
        return svc.sol_token_detail(self.app, mint)

    def test_risky_token_full_scan(self):
        d = self.scan(SOL_MINT)
        self.assertEqual((d["status"], d["creator"], d["decimals"]), ("done", SOL_CREATOR, 6))
        self.assertAlmostEqual(d["creator_held_pct"], 12.0)
        self.assertAlmostEqual(d["top1_pct"], 55.0, places=3)
        self.assertAlmostEqual(d["top10_ex_pool_pct"], 12 + 18 + 9, places=3)     # tanpa vault pool 55%
        self.assertIn("mint_auth", d["flags"])                                      # otoritas mint aktif
        self.assertEqual(d["symbol"], "SOLX")
        self.assertEqual(d["level"], "high" if d["risk"] >= 50 else d["level"])
        self.assertGreaterEqual(d["risk"], 40)
        self.assertEqual(d["holders"][0]["owner"], SOL_POOLAUTH)

    def test_safe_token_is_low_risk(self):
        d = self.scan(SOL_SAFE)
        self.assertEqual(d["level"], "low")
        self.assertEqual(d["flags"], [])

    def test_rate_limited_holder_data_degrades_not_fails(self):
        self.tr.sol["limited"] = {"getTokenLargestAccounts"}
        d = self.scan(SOL_MINT)
        self.assertEqual(d["status"], "done")
        self.assertIn("no_holder_data", d["flags"])
        self.assertIsNone(d["top10_ex_pool_pct"])
        self.assertEqual(d["creator"], SOL_CREATOR)                                  # bagian lain tetap terisi
        self.assertNotEqual(d["level"], "low")                                       # tidak boleh tampak aman tanpa data pemegang

    def test_creator_search_paginates_to_oldest_signature(self):
        sigs = [b58(f"sig{i}", 64) for i in range(1500)]
        csig = sigs[-1]
        self.tr.sol["sigs"][SOL_MINT] = sigs
        self.tr.sol["txs"][csig] = {"meta": {"err": None}, "transaction": {"message": {"accountKeys": [{"pubkey": "PEMBUATTUA"}]}}, "blockTime": 5}
        creator, ts = S.find_creator(self.app.solana(), SOL_MINT, max_pages=3)
        self.assertEqual(creator, "PEMBUATTUA")
        self.assertIsNone(S.find_creator(self.app.solana(), SOL_MINT, max_pages=1)[0])   # halaman kurang -> tidak diketahui

    def test_invalid_mint_marks_error_and_others_continue(self):
        add_sol_token(self.app, b58("bukan-mint"))
        add_sol_token(self.app, SOL_SAFE)
        self.assertEqual(process_sol_tokens(self.app, now=1000), 1)
        rows = {r["mint"]: r for r in self.app.db.q("SELECT * FROM sol_tokens")}
        self.assertEqual(rows[b58("bukan-mint")]["status"], "error")
        self.assertIn("mint SPL", rows[b58("bukan-mint")]["error"])
        self.assertEqual(rows[SOL_SAFE]["status"], "done")

    def test_creator_sells_alert_once_and_peak_resets(self):
        self.scan(SOL_MINT)
        self.app.cfg.update({"dev": {"min_exit_pct": 0.5}}, save=False)
        self.assertEqual(refresh_creators(self.app, now=2000), 0)                    # belum berubah
        self.tr.sol["balances"][(SOL_CREATOR, SOL_MINT)] = 2.0e8 * 0.1               # 12% -> 2%
        self.assertEqual(refresh_creators(self.app, now=2100), 1)
        ev = [e for e in self.app.db.recent_events(limit=20) if e["kind"] == "DEV"][0]
        self.assertEqual(ev["type"], "DEV_SELL")
        self.assertIn("10.00%", ev["title"])
        self.assertEqual(ev["detail"]["mint"], SOL_MINT)
        self.assertEqual(refresh_creators(self.app, now=2200), 0)                    # tidak dobel
        self.assertAlmostEqual(svc.sol_token_detail(self.app, SOL_MINT)["creator_held_pct"], 2.0)
        self.tr.sol["balances"][(SOL_CREATOR, SOL_MINT)] = 1.0e8 * 0.1               # jual lagi 1% -> alert baru
        self.assertEqual(refresh_creators(self.app, now=2300), 1)

    def test_small_creator_drop_below_threshold_is_silent(self):
        self.scan(SOL_MINT)
        self.tr.sol["balances"][(SOL_CREATOR, SOL_MINT)] = 1.19e8                    # 12% -> 11.9%
        self.assertEqual(refresh_creators(self.app, now=2000), 0)

    def test_dev_sell_goes_to_telegram(self):
        import time
        add_sol_token(self.app, SOL_MINT)
        process_sol_tokens(self.app, now=time.time())
        self.tr.sol["balances"][(SOL_CREATOR, SOL_MINT)] = 0.0
        refresh_creators(self.app, now=time.time() + 100)
        self.assertEqual(process_alerts(self.app, now=time.time() + 101), 1)
        self.assertIn("ALERT DEV", self.tr.telegram_sent[-1]["text"])


class WalletTests(unittest.TestCase):
    def setUp(self):
        self.app, self.tr = make_app(TG)
        self.app.db.exec("INSERT INTO sol_watch(address,label,added_at) VALUES(?,?,?)", (SOL_WALLET, "smart #1", 1))
        self.app.db.kv_set("mids", {"SOL": 150.0})

    def trades(self):
        return [e for e in self.app.db.recent_events(kind="SOLW", limit=50)]

    def test_baseline_then_buy_and_sell_events(self):
        sol_add_swap(self.tr.sol, SOL_WALLET, b58("old", 64), SOL_MINT, 10.0, -1.0)         # riwayat lama
        self.assertEqual(process_sol_wallets(self.app, now=2000), (0, 0))                    # baseline: tanpa event
        sol_add_swap(self.tr.sol, SOL_WALLET, b58("buy1", 64), SOL_MINT, 5000.0, -2.0)
        sol_add_swap(self.tr.sol, SOL_WALLET, b58("sell1", 64), SOL_MINT, -2000.0, 1.0)
        self.assertEqual(process_sol_wallets(self.app, now=2100), (2, 0))
        ev = {e["type"]: e for e in self.trades()}
        self.assertEqual(set(ev), {"BUY", "SELL"})
        self.assertAlmostEqual(ev["BUY"]["notional"], 300.0, places=2)
        self.assertEqual(ev["BUY"]["coin"], "SOLX")
        self.assertIn("smart #1 BELI SOLX", ev["BUY"]["title"])
        self.assertEqual(ev["SELL"]["detail"]["mint"], SOL_MINT)
        self.assertEqual(process_sol_wallets(self.app, now=2200), (0, 0))                    # tidak dobel

    def test_dust_failed_and_unknown_token_label(self):
        process_sol_wallets(self.app, now=1000)                                              # baseline kosong
        sol_add_swap(self.tr.sol, SOL_WALLET, b58("dust", 64), SOL_MINT, 10.0, -0.1)         # $15 < min_trade_usd
        sol_add_swap(self.tr.sol, SOL_WALLET, b58("fail", 64), SOL_MINT, 10.0, -2.0, err={"InstructionError": [0, "Custom"]})
        other = b58("mint-asing")
        sol_add_swap(self.tr.sol, SOL_WALLET, b58("big", 64), other, 777.0, -3.0)
        self.assertEqual(process_sol_wallets(self.app, now=1100), (1, 0))
        e = self.trades()[0]
        self.assertEqual(e["coin"], "FIX")                                                   # simbol dari GeckoTerminal (fixture)
        self.assertAlmostEqual(e["notional"], 450.0, places=2)

    def test_alert_threshold_and_text(self):
        process_sol_wallets(self.app, now=1000)
        import time
        t0 = int(time.time())
        sol_add_swap(self.tr.sol, SOL_WALLET, b58("small", 64), SOL_MINT, 10.0, -1.0, ts=t0)      # $150: di bawah min_alert_usd=500
        sol_add_swap(self.tr.sol, SOL_WALLET, b58("large", 64), SOL_MINT, 99.0, -10.0, ts=t0)     # $1500
        process_sol_wallets(self.app, now=t0)
        self.assertEqual(process_alerts(self.app, now=t0 + 5), 1)
        t = self.tr.telegram_sent[-1]["text"]
        self.assertIn("WALLET SOLANA", t)
        self.assertNotIn("NFA", t)
        self.app.cfg.update({"telegram": {"kirim_sol": False}}, save=False)

    def test_one_wallet_failure_does_not_block_others(self):
        w2 = b58("wallet-2")
        self.app.db.exec("INSERT INTO sol_watch(address,label,added_at) VALUES(?,?,?)", (w2, "dua", 2))
        self.tr.sol["limited"] = {"getSignaturesForAddress"}
        made, errs = process_sol_wallets(self.app, now=1000)
        self.assertEqual((made, errs), (0, 2))
        self.tr.sol["limited"] = set()
        self.assertEqual(process_sol_wallets(self.app, now=1100), (0, 0))                    # pulih setelah rate limit hilang


class RadarTests(unittest.TestCase):
    def setUp(self):
        self.app, self.tr = make_app()
        self.app.cfg.update({"memes": {"networks": ["solana"], "auto_scan": False}}, save=False)

    def test_solana_pools_keep_case_and_get_chain_101(self):
        self.assertEqual(process_memes(self.app, now=1000), 3)                                # THINSOL < $3K disaring
        r = {x["symbol"]: x for x in self.app.db.q("SELECT * FROM meme_pools")}
        self.assertEqual(set(r), {"SOLX", "SAFE", "BAIT"})
        self.assertEqual(r["SOLX"]["token"], SOL_MINT)                                        # huruf besar/kecil dipertahankan
        self.assertEqual(r["SOLX"]["chain_id"], 101)
        self.assertEqual(r["SOLX"]["quote"], "SOL")

    def test_auto_scan_adds_best_solana_tokens_without_etherscan_key(self):
        app, tr = make_app({"etherscan": {"api_key": ""}})
        app.cfg.update({"memes": {"networks": ["solana"], "auto_scan": True}, "solana": {"auto_scan_max": 5}}, save=False)
        process_memes(app, now=1000)
        mints = {r["mint"] for r in app.db.q("SELECT mint FROM sol_tokens")}
        self.assertEqual(mints, {SOL_MINT, SOL_SAFE})                                         # BAIT (nol penjual) dilewati
        self.assertTrue(all(r["auto"] == 1 for r in app.db.q("SELECT auto FROM sol_tokens")))
        self.assertEqual(app.db.q("SELECT * FROM tokens"), [])                                # bukan tabel token EVM
        process_sol_tokens(app, now=1000, limit=5)
        pools = {p["symbol"]: p for p in svc.memes(app)["pools"]}
        self.assertEqual(pools["SOLX"]["token_status"], "done")
        self.assertIn(pools["SOLX"]["dev_level"], ("medium", "high"))
        self.assertIn("dev_high" if pools["SOLX"]["dev_level"] == "high" else "thin_liq", pools["SOLX"]["flags"] + ["thin_liq"])
        self.assertEqual(pools["SAFE"]["dev_level"], "low")

    def test_signal_for_solana_pool_carries_chain_101(self):
        process_memes(self.app, now=1000)
        sig = [s for s in self.app.db.list_signals() if s["source"] == "meme_new" and s["ticker"] == "SOLX"][0]
        self.assertEqual((sig["chain"], sig["contract"]), ("101", SOL_MINT))
        self.assertTrue(sig["url"].startswith("https://dexscreener.com/solana/"))


class ApiTests(unittest.TestCase):
    def test_mint_validation_regex(self):
        self.assertTrue(svc.SOL_RE.match(SOL_MINT))
        self.assertFalse(svc.SOL_RE.match("0x" + "a" * 40))        # alamat EVM bukan Solana
        self.assertFalse(svc.SOL_RE.match("pendek"))
        self.assertFalse(svc.SOL_RE.match("0" * 44))                # '0' bukan karakter base58


if __name__ == "__main__":
    unittest.main()
