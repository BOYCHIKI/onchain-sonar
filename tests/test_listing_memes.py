import copy
import unittest

from tests.helpers import make_app, load
from sonar import services as svc
from sonar.clients.geckoterminal import GeckoTerminalClient
from sonar.clients.hyperliquid import HyperliquidClient
from sonar.workers.alerts import process_alerts
from sonar.workers.hl_listing import process_hl_listings
from sonar.workers.memes import process_memes, risk_flags

TG = {"telegram": {"lang": "id", "bot_token": "1:X", "chat_id": "1", "min_notional_usd": 1, "max_per_minute": 30}}
DM = load("dev_meta.json")


def sigs(app, source=None):
    return [s for s in app.db.list_signals() if source is None or s["source"] == source]


class ParseTests(unittest.TestCase):
    def test_parse_meta_and_spot_real_shapes(self):
        meta = {"universe": [{"szDecimals": 5, "name": "BTC", "maxLeverage": 40, "marginTableId": 56},
                             {"szDecimals": 0, "name": "MATIC", "maxLeverage": 20, "isDelisted": True},
                             {"szDecimals": 0, "name": "XTEN", "maxLeverage": 3, "onlyIsolated": True}], "marginTables": []}
        got = {u["name"]: u for u in HyperliquidClient.parse_meta(meta)}
        self.assertEqual(got["BTC"]["max_leverage"], 40)
        self.assertTrue(got["MATIC"]["delisted"])
        self.assertTrue(got["XTEN"]["only_isolated"])
        self.assertEqual(HyperliquidClient.parse_meta({"error": 1}), [])
        spot = {"tokens": [{"name": "PURR", "index": 1, "tokenId": "0xc1", "isCanonical": True, "fullName": None,
                            "evmContract": {"address": "0xABC", "evm_extra_wei_decimals": 13}},
                           {"name": "ANTX", "index": 1338, "tokenId": "0x62", "isCanonical": False, "evmContract": None}]}
        t = HyperliquidClient.parse_spot(spot)
        self.assertEqual(t[0]["evm_contract"], "0xabc")
        self.assertIsNone(t[1]["evm_contract"])

    def test_parse_geckoterminal_pools(self):
        pools = GeckoTerminalClient.parse_pools(load("gt_new_pools_bsc.json"), "bsc")
        self.assertEqual(len(pools), 6)
        p = pools[0]
        self.assertEqual((p["symbol"], p["chain_id"], p["quote"]), ("CATZ", 56, "WBNB"))
        self.assertEqual(p["dex"], "Pancakeswap V2 (BSC)")
        self.assertAlmostEqual(p["liquidity"], 60000)
        self.assertEqual((p["buys_h1"], p["sells_h1"]), (80, 55))
        self.assertGreater(p["created_ts"], 1_700_000_000)
        self.assertEqual(GeckoTerminalClient.parse_pools({"data": [{"attributes": {}}]}, "bsc"), [])   # tanpa token -> dilewati
        self.assertEqual(GeckoTerminalClient.parse_pools(None, "bsc"), [])


class ListingTests(unittest.TestCase):
    def setUp(self):
        self.app, self.tr = make_app(TG)

    def test_baseline_then_new_perp_delist_hip3_and_spot(self):
        self.assertEqual(process_hl_listings(self.app), 0)                      # baseline: tanpa sinyal
        self.assertEqual(process_hl_listings(self.app), 0)
        self.tr.hl_listing_phase = 1
        self.assertEqual(process_hl_listings(self.app), 4)
        got = {(s["source"], s["ticker"]) for s in sigs(self.app)}
        self.assertEqual(got, {("hl_listing", "NEWPERP"), ("hl_listing", "xyz:NVDA"), ("hl_delist", "DELME"), ("hl_spot", "MEMEX")})
        titles = " | ".join(s["title"] for s in sigs(self.app))
        self.assertIn("leverage maks. 12x", titles)
        self.assertIn("dex HIP-3 xyz", titles)
        self.assertEqual(process_hl_listings(self.app), 0)                      # tidak dobel
        self.assertEqual(len(sigs(self.app)), 4)

    def test_signals_reach_telegram(self):
        process_hl_listings(self.app)
        self.tr.hl_listing_phase = 1
        process_hl_listings(self.app)
        self.assertEqual(process_alerts(self.app, now=__import__("time").time()), 4)
        self.assertIn("PERP BARU · NEWPERP", " ".join(m["text"] for m in self.tr.telegram_sent))

    def test_one_dex_failure_does_not_block_others_and_total_failure_raises(self):
        process_hl_listings(self.app)
        self.tr.hl_listing_phase = 1
        self.tr.fail_hl_listing = {"xyz", "spotMeta"}                           # dex HIP-3 dan spot gagal
        self.assertEqual(process_hl_listings(self.app), 2)                      # NEWPERP + DELME tetap terdeteksi
        self.tr.fail_hl_listing = {"meta", "spotMeta", "perpDexs"}
        with self.assertRaises(RuntimeError):
            process_hl_listings(self.app)

    def test_delisted_at_baseline_is_not_announced(self):
        self.tr.hl_listing_phase = 1                                            # DELME sudah delisted saat baseline
        process_hl_listings(self.app)
        self.assertEqual(sigs(self.app), [])
        self.assertEqual(process_hl_listings(self.app), 0)


class MemeTests(unittest.TestCase):
    def setUp(self):
        self.app, self.tr = make_app(TG)
        self.app.cfg.update({"memes": {"auto_scan": False, "networks": ["bsc", "base"]}}, save=False)

    def rows(self):
        return {(r["chain_id"], r["symbol"]): r for r in self.app.db.q("SELECT * FROM meme_pools")}

    def test_filters_dedupes_best_pool_and_stores_metrics(self):
        self.assertEqual(process_memes(self.app, now=1000), 4 + 2)                # bsc: CATZ,HONEY,THIN,FDVH; base: RUGX,BMEME
        r = self.rows()
        self.assertNotIn((56, "TINY"), r)                                         # likuiditas < min_liquidity_usd
        self.assertAlmostEqual(r[(56, "CATZ")]["liquidity"], 60000)               # pool terbesar menang atas duplikat
        self.assertEqual(r[(8453, "RUGX")]["token"], DM["TOKEN"])
        self.assertEqual(process_memes(self.app, now=1100), 0)                    # putaran kedua: tidak ada token baru
        self.assertEqual(self.app.db.one("SELECT last_seen FROM meme_pools WHERE symbol='CATZ'")["last_seen"], 1100)

    def test_signal_thresholds_once_and_flags_in_title(self):
        process_memes(self.app, now=1000)
        s = {x["ticker"]: x for x in sigs(self.app, "meme_new")}
        self.assertEqual(set(s), {"CATZ", "HONEY", "FDVH", "RUGX"})               # THIN/BMEME: likuiditas < 25K
        self.assertEqual(s["CATZ"]["confidence"], "sedang")
        self.assertEqual(s["HONEY"]["confidence"], "rendah")                      # nol penjual
        self.assertIn("no_sells", s["HONEY"]["title"])
        self.assertEqual(s["CATZ"]["chain"], "56")
        self.assertTrue(s["CATZ"]["url"].startswith("https://dexscreener.com/bsc/"))
        process_memes(self.app, now=1200)
        self.assertEqual(len(sigs(self.app, "meme_new")), 4)                      # tidak dobel

    def test_signal_fires_later_when_pool_crosses_threshold(self):
        process_memes(self.app, now=1000)
        self.assertNotIn("THIN", {x["ticker"] for x in sigs(self.app, "meme_new")})
        data = copy.deepcopy(load("gt_new_pools_bsc.json"))
        for p in data["data"]:
            if "THIN" in p["attributes"]["name"]:
                p["attributes"]["reserve_in_usd"] = "40000"
                p["attributes"]["transactions"]["h1"] = {"buys": 40, "sells": 30, "buyers": 30, "sellers": 20}
        self.tr.gt_override["bsc"] = data
        process_memes(self.app, now=1300)
        self.assertIn("THIN", {x["ticker"] for x in sigs(self.app, "meme_new")})

    def test_one_network_failure_isolated_and_all_failed_raises(self):
        self.app.cfg.update({"memes": {"networks": ["bsc", "base"]}}, save=False)
        self.tr.gt_override["bsc"] = "rusak"                                      # bentuk aneh -> daftar kosong, bukan crash
        self.assertEqual(process_memes(self.app, now=1000), 2)                    # base tetap diproses
        app2, tr2 = make_app()
        app2.cfg.update({"memes": {"networks": ["tidak-ada"]}}, save=False)
        self.assertEqual(process_memes(app2, now=1), 0)                           # jaringan tak dikenal diabaikan

    def test_auto_scan_adds_best_tokens_up_to_limit_and_needs_key(self):
        self.app.cfg.update({"memes": {"auto_scan": True, "auto_scan_max": 2}}, save=False)
        process_memes(self.app, now=1000)
        toks = self.app.db.q("SELECT contract FROM tokens")
        self.assertEqual(len(toks), 2)                                            # dibatasi auto_scan_max
        syms = {self.app.db.one("SELECT symbol FROM meme_pools WHERE token=?", (t["contract"],))["symbol"] for t in toks}
        self.assertEqual(syms, {"CATZ", "RUGX"})                                  # likuiditas terbesar dulu; HONEY (nol penjual) dilewati
        self.assertTrue(self.app.db.kv_get(f"autotoken:{self.app.db.one('SELECT id FROM tokens')['id']}"))
        app2, _ = make_app({"etherscan": {"api_key": ""}})
        app2.cfg.update({"memes": {"auto_scan": True}}, save=False)
        process_memes(app2, now=1000)
        self.assertEqual(app2.db.q("SELECT * FROM tokens"), [])                   # tanpa API key: tidak memindai

    def test_unsupported_chain_on_free_plan_stops_scanning_and_retrying(self):
        from sonar.clients.etherscan import EtherscanError
        from sonar.workers.dev import retry_autotokens
        from sonar.workers.tokens import process_tokens
        self.app.cfg.update({"memes": {"auto_scan": True, "auto_scan_max": 1}}, save=False)
        orig = self.app.etherscan

        def fake():
            es = orig()

            def boom(*a, **k):
                raise EtherscanError("NOTOK: Free API access is not supported for this chain. Please upgrade your api plan")
            es.all_token_transfers = boom
            return es
        self.app.etherscan = fake
        process_memes(self.app, now=1000)                                                  # token terbaik: CATZ di BNB (chain 56)
        process_tokens(self.app)
        self.assertTrue(self.app.db.kv_get("esunsup:56"))                                  # chain ditandai tidak didukung
        self.app.db.exec("UPDATE tokens SET last_scan=0")
        retry_autotokens(self.app, now=2000)
        self.assertEqual(self.app.db.q("SELECT * FROM tokens WHERE status='pending'"), [])  # tidak dicoba ulang
        process_memes(self.app, now=1100)                                                  # putaran berikut melewati BNB, ambil token terbaik chain lain
        by_chain = {r["chain_id"]: r["n"] for r in self.app.db.q("SELECT chain_id, COUNT(*) AS n FROM tokens GROUP BY chain_id")}
        self.assertEqual(by_chain, {56: 1, 8453: 1})

    def test_below_auto_scan_liquidity_is_not_scanned(self):
        self.app.cfg.update({"memes": {"auto_scan": True, "auto_scan_max": 20}}, save=False)
        process_memes(self.app, now=1000)
        syms = {self.app.db.one("SELECT symbol FROM meme_pools WHERE token=?", (t["contract"],))["symbol"]
                for t in self.app.db.q("SELECT contract FROM tokens")}
        self.assertNotIn("THIN", syms)                                            # likuiditas $5K < $10K

    def test_fake_liquidity_is_flagged_and_never_auto_scanned(self):
        data = copy.deepcopy(load("gt_new_pools_bsc.json"))
        for p in data["data"]:
            if p["attributes"]["name"].startswith("CATZ") and p["attributes"]["reserve_in_usd"] == "60000":
                p["attributes"]["reserve_in_usd"] = "72000000"                          # likuiditas jutaan dolar ...
                p["attributes"]["transactions"]["h1"] = {"buys": 8, "sells": 3, "buyers": 6, "sellers": 2}   # ... nyaris tanpa transaksi
                p["attributes"]["volume_usd"]["h24"] = "900"
        self.tr.gt_override["bsc"] = data
        self.app.cfg.update({"memes": {"auto_scan": True, "auto_scan_max": 20, "networks": ["bsc"]}}, save=False)
        process_memes(self.app, now=1000)
        self.assertIn("fake_liq", svc.memes(self.app)["pools"][[p["symbol"] for p in svc.memes(self.app)["pools"]].index("CATZ")]["flags"])
        scanned = {self.app.db.one("SELECT symbol FROM meme_pools WHERE token=?", (t["contract"],))["symbol"] for t in self.app.db.q("SELECT contract FROM tokens")}
        self.assertNotIn("CATZ", scanned)                                               # likuiditas palsu: tidak dipindai
        self.assertNotIn("HONEY", scanned)                                              # nol penjual: tidak dipindai
        self.assertIn("FDVH", scanned)
        self.assertNotIn("CATZ", {x["ticker"] for x in sigs(self.app, "meme_new")})     # dan tak jadi sinyal (transaksi < 30)

    def test_risk_flags(self):
        base = {"liquidity": 50000, "fdv": 100000, "buys_h1": 30, "sells_h1": 20, "created_ts": 0, "vol24": 40000}
        self.assertEqual(risk_flags(base, now=1000), [])
        self.assertIn("thin_liq", risk_flags({**base, "liquidity": 4000}, now=1000))
        self.assertIn("fdv_high", risk_flags({**base, "fdv": 50_000_000}, now=1000))
        self.assertIn("no_sells", risk_flags({**base, "sells_h1": 0}, now=1000))
        self.assertIn("fake_liq", risk_flags({**base, "liquidity": 9_000_000, "buys_h1": 5, "sells_h1": 2, "vol24": 100}, now=1000))
        self.assertNotIn("fake_liq", risk_flags({**base, "liquidity": 9_000_000, "vol24": 5_000_000}, now=1000))   # likuid DAN aktif: wajar
        self.assertNotIn("no_sells", risk_flags({**base, "sells_h1": 0, "buys_h1": 3}, now=1000))   # sampel terlalu kecil
        self.assertIn("very_new", risk_flags({**base, "created_ts": 900}, now=1000))
        self.assertIn("dev_high", risk_flags(base, now=1000, dev_level="high"))

    def test_service_joins_scan_status_and_dev_risk(self):
        from sonar.workers.tokens import process_tokens
        self.app.cfg.update({"etherscan": {"chain_ids": [8453]}}, save=False)
        process_memes(self.app, now=1000)
        svc.add_token(self.app, 8453, DM["TOKEN"])
        process_tokens(self.app)
        d = svc.memes(self.app)
        rugx = [p for p in d["pools"] if p["symbol"] == "RUGX"][0]
        self.assertEqual(rugx["token_status"], "done")
        self.assertEqual(rugx["dev_level"], "high")
        self.assertIn("dev_high", rugx["flags"])
        self.assertTrue(rugx["dex_url"].startswith("https://dexscreener.com/base/"))
        only_bsc = svc.memes(self.app, 56)["pools"]
        self.assertTrue(only_bsc and all(p["chain_id"] == 56 for p in only_bsc))

    def test_old_pools_are_pruned(self):
        process_memes(self.app, now=1000)
        process_memes(self.app, now=1000 + 8 * 86400)
        self.assertTrue(all(r["first_seen"] >= 1000 + 8 * 86400 for r in self.app.db.q("SELECT * FROM meme_pools")))


if __name__ == "__main__":
    unittest.main()
