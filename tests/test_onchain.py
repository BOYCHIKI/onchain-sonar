import json
import unittest

from tests.helpers import make_app, load
from sonar import services as svc
from sonar.analysis.early_buyers import analyze_transfers, cluster_by_funder, trace_funding
from sonar.analysis.wallet_story import build_story
from sonar.workers.tokens import process_tokens

META = load("meta.json")
CH = 8453


def contract_rows():
    return load(f"es_tokentx_contract_{META['KCNG'][2:10]}.json")["result"]


class EarlyBuyerTests(unittest.TestCase):
    def test_ranking_and_exclusions(self):
        res = analyze_transfers(contract_rows(), 18, 10 ** 27, top_n=20, min_pct=0.01, contract=META["KCNG"])
        wallets = [c["wallet"] for c in res["candidates"]]
        self.assertEqual(wallets[0], META["BUY"][0])  # terbesar & paling awal
        self.assertNotIn(META["POOL"], wallets)       # pool dikecualikan (hub)
        self.assertIn(META["POOL"], res["excluded"])
        self.assertEqual(res["launch_ts"], META["L0"])
        top = res["candidates"][0]
        self.assertAlmostEqual(top["pct_supply"], 2.10, places=2)
        self.assertEqual(top["secs_after_launch"], 4)
        scores = [c["score"] for c in res["candidates"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        # debu (<0.01% suplai) tersaring
        self.assertTrue(all(c["pct_supply"] >= 0.01 for c in res["candidates"]))

    def test_min_pct_and_topn(self):
        res = analyze_transfers(contract_rows(), 18, 10 ** 27, top_n=3, min_pct=0.5, contract=META["KCNG"])
        self.assertEqual(len(res["candidates"]), 3)
        res = analyze_transfers(contract_rows(), 18, 10 ** 27, top_n=50, min_pct=0.5, contract=META["KCNG"])
        self.assertTrue(all(c["pct_supply"] >= 0.5 for c in res["candidates"]))

    def test_empty(self):
        self.assertEqual(analyze_transfers([], 18)["candidates"], [])

    def test_funding_trace_35s(self):
        b = META["BUY"][0]
        native = load(f"es_txlist_{b[2:10]}.json")["result"]
        res = analyze_transfers(contract_rows(), 18, 10 ** 27, contract=META["KCNG"])
        top = res["candidates"][0]
        f = trace_funding(b, top["first_buy_ts"], native, [])
        self.assertEqual(f["delta_secs"], 35)
        self.assertEqual(f["kind"], "native")
        self.assertAlmostEqual(f["amount"], 2.57, places=2)

    def test_funding_stablecoin_and_window(self):
        b = META["BUY"][3]
        toks = load(f"es_tokentx_addr_{b[2:10]}.json")["result"]
        buy_ts = META["L0"] + 31
        f = trace_funding(b, buy_ts, [], toks)
        self.assertEqual((f["kind"], f["symbol"], f["delta_secs"]), ("stable", "USDC", 120))
        self.assertIsNone(trace_funding(b, buy_ts, [], toks, window=60))  # di luar jendela
        self.assertIsNone(trace_funding(b, buy_ts, [], []))

    def test_cluster(self):
        c = [{"wallet": "a", "pct_supply": 1, "funding": {"source": "F"}}, {"wallet": "b", "pct_supply": 2, "funding": {"source": "F"}},
             {"wallet": "c", "pct_supply": 3, "funding": {"source": "G"}}, {"wallet": "d", "pct_supply": 1, "funding": None}]
        cl = cluster_by_funder(c)
        self.assertEqual(len(cl), 1)
        self.assertEqual(cl[0]["wallets"], ["a", "b"])
        self.assertAlmostEqual(cl[0]["total_pct"], 3)
        self.assertEqual(c[0]["cluster"], "A")
        self.assertNotIn("cluster", c[2])


class TokenScanTests(unittest.TestCase):
    def test_scan_end_to_end(self):
        app, tr = make_app({"etherscan": {"api_key": "K", "chain_ids": [CH]}})
        t = svc.add_token(app, CH, META["KCNG"])
        process_tokens(app)
        d = svc.token_detail(app, t["id"])
        self.assertEqual(d["token"]["status"], "done")
        self.assertEqual(d["token"]["symbol"], "KCNG")
        self.assertEqual(d["buyers"][0]["wallet"], META["BUY"][0])
        self.assertEqual(d["buyers"][0]["funding"]["delta_secs"], 35)
        self.assertEqual(len(d["clusters"]), 2)
        self.assertEqual(d["clusters"][0]["funder"], META["F1"])
        self.assertEqual(len(d["clusters"][0]["wallets"]), 3)
        self.assertTrue(any("tokentx" in u and "contractaddress" in u for _, u in tr.calls))

    def test_scan_without_key_reports_error_not_crash(self):
        app, _ = make_app({"etherscan": {"api_key": ""}})
        t = svc.add_token(app, CH, META["KCNG"])
        process_tokens(app)
        row = app.db.one("SELECT * FROM tokens WHERE id=?", (t["id"],))
        self.assertEqual(row["status"], "error")
        self.assertIn("API key", row["error"])

    def test_add_token_validation(self):
        app, _ = make_app()
        with self.assertRaises(ValueError):
            svc.add_token(app, 1, "0x123")
        a = svc.add_token(app, 1, META["KCNG"])
        b = svc.add_token(app, 1, META["KCNG"].upper().replace("0X", "0x"))
        self.assertEqual(a["id"], b["id"])  # idempoten


class StoryTests(unittest.TestCase):
    def story(self, addr=None):
        b = addr or META["BUY"][0]
        return build_story(b, CH, load(f"es_txlist_{b[2:10]}.json")["result"],
                           load(f"es_tokentx_addr_{b[2:10]}.json")["result"], "ETH", 3250.0, total_supply=1e9)

    def test_full_story(self):
        s = self.story()
        self.assertFalse(s["empty"])
        self.assertEqual([x["kind"] for x in s["steps"]], ["funding", "buy", "sell", "sell", "hold"])
        self.assertEqual(s["token"]["symbol"], "KCNG")
        self.assertAlmostEqual(s["token"]["bought"], 21e6, delta=1)
        self.assertAlmostEqual(s["token"]["sold"], 21e6 * 0.6, delta=1)
        self.assertAlmostEqual(s["token"]["held"], 21e6 * 0.4, delta=1)
        self.assertAlmostEqual(s["token"]["pct_supply"], 2.1, places=2)
        buy = s["steps"][1]
        self.assertEqual(buy["delta_secs"], 35)
        self.assertIn("35 dtk setelah dana masuk", buy["text"])
        self.assertAlmostEqual(s["token"]["cost_usd"], 2.1 * 1.2 * 3250, places=0)
        self.assertGreater(s["pnl"]["realized_usd"], 0)
        self.assertIn("35 dtk", s["headline"])

    def test_stablecoin_buyer(self):
        s = self.story(META["BUY"][3])
        buy = [x for x in s["steps"] if x["kind"] == "buy"][0]
        self.assertAlmostEqual(buy["usd"], 0.9 * 1.2 * 3250, places=0)  # biaya dari kaki USDC pada hash sama
        self.assertEqual(s["funding"]["symbol"], "USDC")

    def test_wallet_without_buys(self):
        s = build_story("0x" + "9" * 40, CH, [], [], "ETH", 3000)
        self.assertTrue(s["empty"])

    def test_bedah_service_uses_cache(self):
        app, tr = make_app({"etherscan": {"api_key": "K", "chain_ids": [CH]}})
        s1 = svc.bedah(app, META["BUY"][0], CH)
        n = len(tr.calls)
        s2 = svc.bedah(app, META["BUY"][0], CH)
        self.assertEqual(len(tr.calls), n)  # cache SQLite dipakai
        self.assertEqual(s1["headline"], s2["headline"])
        with self.assertRaises(ValueError):
            svc.bedah(app, "bukan-alamat", CH)


if __name__ == "__main__":
    unittest.main()
