import unittest

from sonar.analysis import profile
from sonar.clients.hyperliquid import HyperliquidClient


RAW = {"marginSummary": {"accountValue": "1000000", "totalNtlPos": "5000000", "totalMarginUsed": "250000"}, "withdrawable": "10",
       "assetPositions": [
           {"position": {"coin": "BTC", "szi": "-50", "entryPx": "60000", "positionValue": "3000000", "unrealizedPnl": "12000", "returnOnEquity": "0.05",
                         "liquidationPx": "70000", "leverage": {"type": "cross", "value": 20}, "marginUsed": "150000", "cumFunding": {"sinceOpen": "-120.5"}}},
           {"position": {"coin": "ETH", "szi": "400", "entryPx": "1700", "positionValue": "2000000", "unrealizedPnl": "-2000", "returnOnEquity": "-0.01",
                         "liquidationPx": None, "leverage": {"type": "cross", "value": 20}, "marginUsed": "100000", "cumFunding": {"sinceOpen": "30"}}}]}


class FakeHL:
    def __init__(self, fail=()):
        self.fail = set(fail)

    parse_state = staticmethod(HyperliquidClient.parse_state)

    def clearinghouse_state_raw(self, a):
        if "state" in self.fail:
            raise RuntimeError("down")
        return RAW

    def portfolio(self, a):
        if "portfolio" in self.fail:
            raise RuntimeError("down")
        return {"perpWeek": {"av": [], "pnl": [(1000.0 + i, float(i)) for i in range(300)], "vlm": 0}, "day": {"av": [], "pnl": [(1.0, 5.0)], "vlm": 0}}

    def user_fills(self, a):
        return [{"coin": "BTC", "px": 1.0}] * 60

    def user_funding(self, a, start):
        if "funding" in self.fail:
            raise RuntimeError("429")
        return [{"ts": 1.0, "coin": "BTC", "usdc": -3.0, "szi": -1, "rate": 0.0}, {"ts": 2.0, "coin": "ETH", "usdc": 1.0, "szi": 1, "rate": 0.0}]

    def open_orders(self, a):
        return []

    def ledger_updates(self, a, start):
        return [{"ts": 5.0, "type": "deposit", "usdc": 100.0}]


class ProfileTests(unittest.TestCase):
    def test_metrics_and_bias(self):
        d = profile.build(FakeHL(), "0xabc", now=2000.0)
        m = d["metrics"]
        self.assertEqual((m["equity"], m["leverage"], m["margin_ratio"]), (1_000_000.0, 5.0, 25.0))
        self.assertEqual((m["long_pct"], m["short_pct"], m["bias"]), (40.0, 60.0, "neutral"))              # 60% short belum >= 65%
        self.assertEqual(m["upnl"], 10000.0)
        self.assertEqual(m["roe"], 1.0)
        self.assertEqual([p["coin"] for p in d["positions"]], ["BTC", "ETH"])                              # terurut nilai posisi
        self.assertEqual(d["positions"][0]["cum_funding"], -120.5)
        self.assertIsNone(d["positions"][1]["liq_px"])

    def test_bias_labels(self):
        self.assertEqual(profile.bias(0, 0)[0], "flat")
        self.assertEqual(profile.bias(90, 10)[0], "long")
        self.assertEqual(profile.bias(10, 90)[0], "short")

    def test_series_downsampled_and_periods(self):
        d = profile.build(FakeHL(), "0xabc", now=2000.0)
        self.assertEqual(len(d["pnl"]["1w"]["pnl"]), 120)
        self.assertEqual(d["pnl"]["1w"]["last"], 299.0)
        self.assertEqual(d["pnl"]["1d"]["last"], 5.0)                                                       # fallback ke nama "day"
        self.assertEqual(d["pnl"]["1m"]["pnl"], [])

    def test_partial_failure_keeps_other_sections(self):
        d = profile.build(FakeHL(fail=("funding", "portfolio")), "0xabc", now=2000.0)
        self.assertEqual(set(d["errors"]), {"funding", "portfolio"})
        self.assertEqual(d["funding"], [])
        self.assertEqual(d["metrics"]["equity"], 1_000_000.0)
        self.assertEqual(len(d["fills"]), 40)                                                               # dibatasi
        self.assertEqual(d["ledger"][0]["type"], "deposit")

    def test_cache(self):
        profile._cache.clear()
        calls = []

        class Counting(FakeHL):
            def clearinghouse_state_raw(self, a):
                calls.append(1)
                return RAW
        hl = Counting()
        profile.get(hl, "0xcache", now=100.0)
        profile.get(hl, "0xcache", now=130.0)
        self.assertEqual(len(calls), 1)
        profile.get(hl, "0xcache", now=200.0)
        self.assertEqual(len(calls), 2)

    def test_client_parsers(self):
        c = HyperliquidClient.__new__(HyperliquidClient)
        c.http = type("H", (), {"post": lambda self, url, json_body=None: type("R", (), {"data": [
            {"time": 2000, "delta": {"type": "withdraw", "usdc": "50"}}, {"time": 1000, "delta": {"type": "deposit", "usdc": "70"}}]})()})()
        rows = c.ledger_updates("0x1", 0)
        self.assertEqual([(r["type"], r["usdc"]) for r in rows], [("withdraw", -50.0), ("deposit", 70.0)])   # penarikan bernilai negatif


if __name__ == "__main__":
    unittest.main()
