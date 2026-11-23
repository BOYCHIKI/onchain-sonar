import json
import unittest
import urllib.error
import urllib.request

from sonar import services
from sonar.analysis import intel
from sonar.app import App
from sonar.config import Config
from sonar.db import DB
from sonar.fixtures import FixtureTransport
from sonar.web.server import serve
from tests.helpers import make_app

NOW = 1_760_000_000
MINT = "M" * 44
CREATOR = "C" * 44
POOL = "P" * 44


def pool(db, token, first_seen=NOW - 600, last_seen=NOW - 60, buys=60, sells=40, liq=40_000.0, chain=101):
    db.exec("""INSERT OR REPLACE INTO meme_pools(chain_id, token, network, pool, symbol, name, quote, dex, created_ts, first_seen, last_seen,
               price, fdv, liquidity, vol24, buys_h1, sells_h1, buyers_h1, sellers_h1, chg_h1)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (chain, token, "solana", POOL if token == MINT else token[:20] + "pool", "TST", "Test", "SOL", "dex", first_seen, first_seen, last_seen,
             0.0001, 900_000.0, liq, 50_000.0, buys, sells, 30, 20, 5.0))


def sol_token(db, **kw):
    bundle = {"n_bundle": 5, "bundle_pct": 61.5, "same_slot_n": 4, "n_snipers": 1, "sniper_pct": 0.2, "partial": False,
              "wallets": [{"owner": "B1" + "x" * 42, "pct": 30.0, "slot": 1, "gap": 0, "kind": "bundle", "funder": "F" * 44},
                          {"owner": "B2" + "x" * 42, "pct": 20.0, "slot": 1, "gap": 0, "kind": "bundle", "funder": "F" * 44},
                          {"owner": "B3" + "x" * 42, "pct": 11.5, "slot": 1, "gap": 0, "kind": "bundle", "funder": CREATOR},
                          {"owner": "S1" + "x" * 42, "pct": 0.2, "slot": 3, "gap": 3, "kind": "sniper"}]}
    row = dict(mint=MINT, status="done", symbol="TST", name="Test Coin", decimals=6, supply=1e9, mint_auth=None, freeze_auth="FZ" + "x" * 42,
               creator=CREATOR, created_ts=NOW - 7200, creator_held_pct=0.5, creator_peak_pct=35.0, top1_pct=45.0, top5_pct=90.0, top10_pct=95.0,
               top10_ex_pool_pct=62.0, risk=71.0, level="high", last_scan=NOW - 100, cluster_held_pct=2.0, cluster_peak_pct=60.0,
               holders=json.dumps([{"owner": POOL, "pct": 45.0}, {"owner": "H1" + "x" * 42, "pct": 4.0}]), flags=json.dumps(["bundled_launch"]),
               bundle=json.dumps(bundle), links=json.dumps({"funders": {"F" * 44: ["B1" + "x" * 42, "B2" + "x" * 42]}, "linked_to_creator": True,
                                                            "linked_groups": 1}),
               cluster=json.dumps([{"owner": CREATOR, "role": "creator", "held_pct": 0.5}]))
    row.update(kw)
    cols = ",".join(row)
    db.exec(f"INSERT OR REPLACE INTO sol_tokens({cols}) VALUES({','.join('?' * len(row))})", tuple(row.values()))


class HeatTests(unittest.TestCase):
    def test_cold_when_empty_and_hot_when_busy_and_healthy(self):
        app, _ = make_app()
        h = intel.heat_index(app.db, NOW)
        self.assertEqual((h["label"], h["raw"]["new_1h"]), ("cold", 0))
        for i in range(30):                                                    # banyak pool baru, tekanan beli kuat, likuiditas dalam
            pool(app.db, f"T{i:02d}" + "x" * 40, first_seen=NOW - 300, buys=80, sells=20, liq=60_000.0)
        for i in range(30):                                                    # rata-rata per jam rendah di 24 jam terakhir
            pool(app.db, f"O{i:02d}" + "x" * 40, first_seen=NOW - 50_000, last_seen=NOW - 50_000)
        h = intel.heat_index(app.db, NOW)
        self.assertGreaterEqual(h["score"], 70)
        self.assertEqual(h["label"], "hot")
        self.assertEqual(h["components"]["pressure"], 1.0)

    def test_danger_share_lowers_score(self):
        app, _ = make_app()
        for i in range(10):
            pool(app.db, f"T{i:02d}" + "x" * 40)
        base = intel.heat_index(app.db, NOW)["score"]
        for i in range(4):
            sol_token(app.db, mint=f"R{i}" + "x" * 42, risk=80.0, level="high", last_scan=NOW - 60)
        h = intel.heat_index(app.db, NOW)
        self.assertEqual(h["components"]["danger"], 1.0)
        self.assertLess(h["score"], base)

    def test_history_records_once_per_gap_and_is_capped(self):
        app, _ = make_app()
        self.assertEqual(len(intel.record_heat(app.db, NOW)), 1)
        self.assertEqual(len(intel.record_heat(app.db, NOW + 600)), 1)
        self.assertEqual(len(intel.record_heat(app.db, NOW + 3600)), 2)
        for i in range(200):
            intel.record_heat(app.db, NOW + 10_000 + i * 4000)
        self.assertEqual(len(app.db.kv_get("heat_hist")), 168)


class CaseTests(unittest.TestCase):
    def test_solana_case_has_evidence_graph_and_verdict(self):
        app, _ = make_app()
        sol_token(app.db)
        pool(app.db, MINT)
        app.db.add_event({"kind": "DEV", "type": "DEV_SELL", "address": CREATOR, "coin": "TST", "ts": NOW - 50, "title": "dev sell", "dedupe_key": "x1",
                          "detail": {"mint": MINT, "chain": 101, "pct": 30.0}})
        c = intel.case(app.db, "solana", MINT, NOW)
        self.assertEqual((c["verdict"]["score"], c["verdict"]["level"]), (71.0, "high"))
        ids = {i["id"]: i for i in c["indicators"]}
        self.assertEqual(ids["creator_sold"]["severity"], "crit")
        self.assertIn("34.5", ids["creator_sold"]["detail"])                   # puncak 35.0 -> 0.5
        self.assertEqual(ids["creator_sold"]["p"], [0.5, 35.0, 34.5])          # parameter untuk template klien
        self.assertEqual(ids["bundle"]["p"], [5, 61.5, 0])
        self.assertEqual(ids["bundle"]["severity"], "crit")
        self.assertEqual(ids["linked_creator"]["severity"], "crit")
        self.assertEqual(ids["cluster_sold"]["severity"], "crit")
        self.assertEqual(ids["concentration"]["severity"], "crit")
        self.assertEqual(ids["freeze_auth"]["severity"], "warn")
        self.assertEqual(ids["mint_auth"]["severity"], "ok")
        self.assertEqual(c["indicators"][0]["severity"], "crit")                # urut dari yang paling parah
        self.assertEqual(ids["bundle"]["evidence"][0], "B1" + "x" * 42)         # bukti = wallet terbesar dulu
        nodes = {n["id"]: n for n in c["graph"]["nodes"]}
        self.assertEqual(nodes["token"]["type"], "token")
        self.assertEqual(nodes[CREATOR]["type"], "creator")
        self.assertEqual(nodes[POOL]["type"], "pool")                           # pemegang >= 30% teratas ditandai dugaan pool
        self.assertEqual(nodes["S1" + "x" * 42]["type"], "sniper")
        self.assertEqual(nodes["F" * 44]["type"], "funder")
        kinds = {(e["source"], e["target"], e["kind"]) for e in c["graph"]["edges"]}
        self.assertIn((CREATOR, "token", "created"), kinds)
        self.assertIn(("F" * 44, "B1" + "x" * 42, "funded"), kinds)
        self.assertIn((CREATOR, "B3" + "x" * 42, "funded"), kinds)               # pendana = pembuat tidak membuat simpul ganda
        self.assertEqual(len([n for n in c["graph"]["nodes"] if n["id"] == CREATOR]), 1)
        self.assertEqual(c["timeline"][0]["type"], "DEV_SELL")
        self.assertEqual(c["market"]["pool"], POOL)

    def test_clean_token_is_ok_and_no_sells_flagged(self):
        app, _ = make_app()
        sol_token(app.db, creator_held_pct=3.0, creator_peak_pct=4.0, top10_ex_pool_pct=12.0, risk=8.0, level="low", freeze_auth=None,
                  bundle="{}", links="{}", cluster_held_pct=3.0, cluster_peak_pct=3.0, holders="[]")
        pool(app.db, MINT, buys=45, sells=0, liq=2_000.0)
        c = intel.case(app.db, "101", MINT, NOW)
        ids = {i["id"]: i["severity"] for i in c["indicators"]}
        self.assertEqual(ids["concentration"], "ok")
        self.assertEqual(ids["no_sells"], "crit")
        self.assertEqual(ids["low_liq"], "warn")
        self.assertNotIn("bundle", ids)

    def test_unscanned_and_unknown_tokens(self):
        app, _ = make_app()
        self.assertIsNone(intel.case(app.db, "solana", MINT))
        self.assertIsNone(intel.case(app.db, "8453", "0x" + "1" * 40))
        self.assertIsNone(intel.case(app.db, "nonsense", MINT))
        sol_token(app.db, status="pending", risk=None, level=None)
        c = intel.case(app.db, "solana", MINT)
        self.assertEqual(c["verdict"]["level"], "unknown")
        self.assertIn("scan", [i["id"] for i in c["indicators"]])               # peringatan "belum selesai dipindai" selalu ada

    def test_search_and_default_ranking(self):
        app, _ = make_app()
        sol_token(app.db, risk=71.0)
        sol_token(app.db, mint="L" * 44, symbol="SAFE", name="Safe One", risk=5.0, level="low")
        self.assertEqual([r["symbol"] for r in intel.search(app.db, "")], ["TST", "SAFE"])      # tanpa kata kunci: paling berisiko dulu
        self.assertEqual([r["symbol"] for r in intel.search(app.db, "safe")], ["SAFE"])
        self.assertEqual([r["contract"] for r in intel.search(app.db, MINT[:8].lower())], [MINT])

    def test_evm_case_from_scan_and_dev_state(self):
        app, _ = make_app()
        tok = app.db.add_token(8453, "0x" + "a" * 40)
        app.db.exec("UPDATE tokens SET symbol='EVM', status='done', last_scan=? WHERE id=?", (NOW, tok["id"]))
        summ = {"alloc_pct": 32.0, "n_linked": 4, "sold_pct": 12.0, "moved_pct": 9.0, "pulled_pct": 0, "insiders": 2, "approx": False, "gap": False}
        app.db.exec("INSERT INTO token_dev(token_id, deployer, deploy_tx, summary, risk, level, updated_at) VALUES(?,?,?,?,?,?,?)",
                    (tok["id"], "0x" + "d" * 40, "0xtx", json.dumps(summ), 66.0, "high", NOW))
        app.db.kv_set(f"devstate:{tok['id']}", {"supply": 1000.0, "wallets": {"0x" + "d" * 40: {"held": 0.0, "rel": "deployer", "hop": 0},
                                                                                "0x" + "e" * 40: {"held": 200.0, "rel": "funded", "hop": 1}}})
        app.db.kv_set(f"clusters:{tok['id']}", [{"id": "A", "funder": "0x" + "f" * 40, "wallets": ["0x" + "1" * 40, "0x" + "2" * 40]}])
        c = intel.case(app.db, "8453", "0x" + "A" * 40, NOW)                                    # huruf besar: pencarian tak peka kapital
        self.assertEqual((c["verdict"]["score"], c["verdict"]["level"]), (66.0, "high"))
        ids = {i["id"]: i["severity"] for i in c["indicators"]}
        self.assertEqual(ids["dev_alloc"], "crit")
        self.assertEqual(ids["dev_out"], "crit")
        self.assertEqual(ids["insiders"], "warn")
        self.assertEqual(ids["cluster"], "warn")
        self.assertEqual([i["p"] for i in c["indicators"] if i["id"] == "cluster"][0], ["A", 2])
        n = {x["id"]: x for x in c["graph"]["nodes"]}
        self.assertAlmostEqual(n["0x" + "e" * 40]["pct"], 20.0)


class ChartTests(unittest.TestCase):
    def test_candles_sorted_cached_and_validated(self):
        app, tr = make_app()
        r = services.chart(app, "solana", POOL, "minute", 5, 100, now=NOW)
        self.assertFalse(r["cached"])
        ts = [c["t"] for c in r["candles"]]
        self.assertEqual(ts, sorted(ts))
        self.assertEqual(len(ts), 5)
        self.assertEqual(set(r["candles"][0]), {"t", "o", "h", "l", "c", "v"})
        self.assertTrue(services.chart(app, "solana", POOL, "minute", 5, 100, now=NOW + 30)["cached"])
        self.assertEqual(len(tr.gt_ohlcv_calls), 1)
        self.assertFalse(services.chart(app, "solana", POOL, "minute", 5, 100, now=NOW + 90)["cached"])
        for bad in (("nope", POOL, "minute", 5), ("solana", "../x", "minute", 5), ("solana", POOL, "week", 1), ("solana", POOL, "minute", 7)):
            with self.assertRaises(ValueError):
                services.chart(app, *bad)


class RobustnessTests(unittest.TestCase):
    def test_chart_rate_limit_serves_stale_cache_or_signals_code(self):
        app, tr = make_app()
        with_cache = services.chart(app, "solana", POOL, "minute", 5, 100, now=NOW)
        tr.gt_ohlcv_fail = 429
        stale = services.chart(app, "solana", POOL, "minute", 5, 100, now=NOW + 500)          # cache kedaluwarsa tapi 429: pakai yang lama
        self.assertEqual((stale["stale"], stale["candles"]), (True, with_cache["candles"]))
        with self.assertRaises(RuntimeError) as cm:
            services.chart(app, "solana", POOL, "hour", 1, 100, now=NOW + 500)                # tak ada cache sama sekali
        self.assertEqual(str(cm.exception), "rate_limited")
        tr.gt_ohlcv_fail = 500
        with self.assertRaises(RuntimeError) as cm:
            services.chart(app, "solana", POOL, "day", 1, 100, now=NOW + 500)
        self.assertEqual(str(cm.exception), "chart_http_500")                                  # tanpa membocorkan URL

    def test_entities_decoded_timeline_has_detail_and_provenance_keys(self):
        app, _ = make_app()
        sol_token(app.db, symbol="J&amp;L", name="MACCA &amp; FRIENDS")
        app.db.add_event({"kind": "DEV", "type": "DEV_SELL", "address": CREATOR, "coin": "J&L", "ts": NOW, "title": "judul", "dedupe_key": "r1",
                          "detail": {"mint": MINT, "chain": 101, "pct": 12.0, "left": 3.0}})
        c = intel.case(app.db, "solana", MINT, NOW)
        self.assertEqual((c["symbol"], c["name"]), ("J&L", "MACCA & FRIENDS"))
        self.assertEqual(c["timeline"][0]["detail"]["pct"], 12.0)
        self.assertEqual(c["timeline"][0]["coin"], "J&L")
        self.assertEqual(c["provenance"], ["sol_rpc", "geckoterminal", "events"])


class IntelApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = App(Config(data={}), DB(":memory:"), transport=FixtureTransport())
        sol_token(cls.app.db)
        pool(cls.app.db, MINT, first_seen=__import__("time").time() - 100, last_seen=__import__("time").time())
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
        code, h = self.req("/api/heat")
        self.assertEqual(code, 200)
        self.assertTrue(0 <= h["score"] <= 100 and h["history"])
        code, s = self.req("/api/intel/search?q=tst")
        self.assertEqual([r["contract"] for r in s["results"]], [MINT])
        code, c = self.req(f"/api/intel/case?chain=solana&contract={MINT}")
        self.assertEqual((code, c["verdict"]["level"]), (200, "high"))
        self.assertEqual(self.req("/api/intel/case?chain=solana&contract=" + "Z" * 44)[0], 404)
        self.assertEqual(self.req("/api/intel/case?chain=solana")[0], 400)
        code, ch = self.req(f"/api/chart?network=solana&pool={POOL}&tf=minute&agg=5")
        self.assertEqual((code, len(ch["candles"])), (200, 5))
        self.assertEqual(self.req("/api/chart?network=solana&pool=bad&tf=minute&agg=5")[0], 400)
        self.app.transport.gt_ohlcv_fail = 429
        code, err = self.req(f"/api/chart?network=solana&pool={POOL}&tf=hour&agg=4")
        self.assertEqual((code, err["error"]), (429, "rate_limited"))
        self.app.transport.gt_ohlcv_fail = 0


if __name__ == "__main__":
    unittest.main()


class LegacyEscapeTests(unittest.TestCase):
    def test_html_entities_in_stored_names_are_cleaned_on_open(self):
        import os
        import tempfile

        from sonar.db import DB
        path = os.path.join(tempfile.mkdtemp(), "t.db")
        d = DB(path)
        d.exec("INSERT INTO sol_tokens(mint,status,added_at,auto,symbol,name) VALUES('m1','done',1,0,'M&amp;F','MACCA &amp; FRIENDS')")
        d.add_signal({"source": "t", "ticker": "A&amp;B", "name": "X &amp; Y", "title": "T &amp; U", "dedupe_key": "k1"})
        d.conn.close()
        d2 = DB(path)
        r = d2.one("SELECT symbol,name FROM sol_tokens WHERE mint='m1'")
        self.assertEqual((r["symbol"], r["name"]), ("M&F", "MACCA & FRIENDS"))
        sg = d2.one("SELECT ticker,name,title FROM signals WHERE dedupe_key='k1'")
        self.assertEqual((sg["ticker"], sg["name"], sg["title"]), ("A&B", "X & Y", "T & U"))
        d2.conn.close()
