import json
import unittest
import urllib.error
import urllib.request

from sonar import labels
from sonar.analysis import intel
from sonar.app import App
from sonar.clients.birdeye import BirdeyeError
from sonar.config import Config
from sonar.db import DB
from sonar.fixtures import FixtureTransport
from sonar.web.server import serve
from sonar.workers.birdeye import usage
from tests.helpers import make_app
from tests.test_intel import CREATOR, MINT, NOW, POOL, pool, sol_token

KEY = "bd_test_key_789"


B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def addr(i):
    return "H" + B58[i // 58] + B58[i % 58] + "x" * 41                 # 44 karakter base58 yang valid


def holders(n, supply=1e9):
    """Pemegang buatan: peringkat 1 = pool (45%), lalu sisanya mengecil."""
    out = [{"owner": POOL, "ui_amount": supply * 0.45, "amountUsd": 4000.0}]
    for i in range(1, n):
        out.append({"owner": addr(i), "ui_amount": supply * 0.5 / (i + 20), "amountUsd": 10.0})
    return out


def hm_app(n=250, **cfg):
    app, tr = make_app({"birdeye": {"enabled": True, "api_key": KEY, "monthly_cu_budget": 25000, **cfg}})
    tr.birdeye_holders = holders(n)
    sol_token(app.db)
    pool(app.db, MINT)
    return app, tr


class ClientTests(unittest.TestCase):
    def test_holders_request_shape_and_parsing(self):
        app, tr = hm_app(5)
        app.birdeye().holders(MINT, limit=500, offset=100)
        r = app.birdeye().holders(MINT, limit=100, offset=0)
        q = tr.birdeye_requests[0]
        self.assertEqual(q["path"], "/defi/v3/token/holder")
        self.assertEqual((q["query"]["address"], q["query"]["mode"], q["query"]["limit"], q["query"]["offset"]), (MINT, "wallet", "100", "100"))
        self.assertEqual((q["headers"]["X-API-KEY"], q["headers"]["x-chain"]), (KEY, "solana"))
        self.assertEqual(r["holder"], 5)
        self.assertEqual(r["items"][0], {"owner": POOL, "ui_amount": 4.5e8, "usd": 4000.0})
        with self.assertRaises(ValueError):
            app.birdeye().holders("bukan-mint")
        tr.birdeye_fail = 429
        with self.assertRaises(BirdeyeError) as cm:
            app.birdeye().holders(MINT)
        self.assertNotIn(KEY, str(cm.exception))


class FullMapTests(unittest.TestCase):
    def test_merges_rpc_graph_with_holder_list_groups_and_labels(self):
        app, tr = hm_app(250)
        labels.set_label(app.db, addr(3), "Binance hot", "cex", "import")
        m = intel.full_map(app, MINT, now=NOW)
        self.assertEqual((m["source"], m["total"], m["cu"]), ("birdeye", 250, 90))              # 3 halaman x 30 CU; 250 pemegang -> 3 halaman
        self.assertEqual(len(tr.birdeye_requests), 3)
        self.assertEqual(usage(app.db, NOW), 90)
        by = {n["id"]: n for n in m["nodes"]}
        self.assertGreaterEqual(len(by), 250)
        self.assertNotIn("token", by)                                                          # peta tanpa simpul token pusat
        self.assertEqual(by[POOL]["type"], "pool")
        self.assertEqual(by[POOL]["group"], "pool")
        self.assertAlmostEqual(by[POOL]["pct"], 45.0)                                          # dihitung terhadap suplai token
        self.assertEqual(by[CREATOR]["group"], "creator")
        self.assertEqual(by["B1" + "x" * 42]["group"], "f:" + "F" * 44)                        # dua wallet satu pendana = satu klaster
        self.assertEqual(by["B2" + "x" * 42]["group"], "f:" + "F" * 44)
        self.assertEqual(by["F" * 44]["group"], "f:" + "F" * 44)
        self.assertEqual(by["S1" + "x" * 42]["group"], "sniper")
        self.assertEqual((by[addr(3)]["label_name"], by[addr(3)]["label_kind"]), ("Binance hot", "cex"))
        self.assertTrue(all(e["kind"] != "holds" and e["target"] != "token" for e in m["edges"]))
        ids = set(by)
        self.assertTrue(all(e["source"] in ids and e["target"] in ids for e in m["edges"]))

    def test_cache_refresh_and_budget(self):
        app, tr = hm_app(120)
        intel.full_map(app, MINT, now=NOW)
        n = len(tr.birdeye_requests)
        again = intel.full_map(app, MINT, now=NOW + 600)
        self.assertEqual((len(tr.birdeye_requests), again["cu"], again["cached_at"]), (n, 0, NOW))     # dari cache, tanpa CU
        intel.full_map(app, MINT, refresh=True, now=NOW + 700)
        self.assertEqual(len(tr.birdeye_requests), 2 * n)                                              # refresh = ambil ulang
        intel.full_map(app, MINT, now=NOW + 7 * 3600)                                                  # cache kedaluwarsa (> 6 jam)
        self.assertEqual(len(tr.birdeye_requests), 3 * n)

    def test_budget_exhausted_falls_back_to_rpc_graph(self):
        app, tr = hm_app(250, monthly_cu_budget=40)
        m = intel.full_map(app, MINT, now=NOW)                                                          # hanya cukup 1 halaman (30 CU)
        self.assertEqual((m["cu"], m["budget_hit"], len(tr.birdeye_requests)), (30, True, 1))
        self.assertEqual(m["source"], "birdeye")
        app2, tr2 = hm_app(250, monthly_cu_budget=10)
        m2 = intel.full_map(app2, MINT, now=NOW)
        self.assertEqual((m2["source"], m2["budget_hit"], m2["cu"], tr2.birdeye_requests), ("rpc", True, 0, []))
        self.assertGreater(len(m2["nodes"]), 5)                                                         # tetap ada peta dari data RPC

    def test_no_key_or_failure_falls_back_to_rpc(self):
        app, tr = make_app()
        sol_token(app.db)
        m = intel.full_map(app, MINT, now=NOW)
        self.assertEqual((m["source"], m["ready"], tr.birdeye_requests), ("rpc", False, []))
        app2, tr2 = hm_app(50)
        tr2.birdeye_fail = 401
        m2 = intel.full_map(app2, MINT, now=NOW)
        self.assertEqual((m2["source"], m2["cu"]), ("rpc", 0))
        self.assertIn("ditolak", m2["error"])
        self.assertNotIn(KEY, json.dumps(m2))
        self.assertIsNone(intel.full_map(app, "Z" * 44, now=NOW))                                       # token tak dikenal

    def test_pct_uses_holder_sum_when_supply_unknown(self):
        app, tr = hm_app(10)
        app.db.exec("UPDATE sol_tokens SET supply=0 WHERE mint=?", (MINT,))
        m = intel.full_map(app, MINT, now=NOW)
        total = sum(n["pct"] for n in m["nodes"] if n["id"] in {h["owner"] for h in holders(10)})
        self.assertAlmostEqual(total, 100.0, places=3)


class MapApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tr = FixtureTransport()
        cls.tr.birdeye_holders = holders(60)
        cls.app = App(Config(data={"birdeye": {"enabled": True, "api_key": KEY}}), DB(":memory:"), transport=cls.tr)
        sol_token(cls.app.db)
        pool(cls.app.db, MINT)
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
        code, c = self.req(f"/api/intel/case?chain=solana&contract={MINT}")
        self.assertEqual((code, c["map"]), (200, {"ready": True, "solana": True, "pages": 3}))
        code, m = self.req(f"/api/intel/map?contract={MINT}")
        self.assertEqual((code, m["source"], m["total"], m["cu"]), (200, "birdeye", 60, 30))
        self.assertNotIn(KEY, json.dumps(m))
        self.assertEqual(self.req("/api/intel/map?contract=0xabc")[0], 400)
        self.assertEqual(self.req("/api/intel/map?contract=" + "Z" * 44)[0], 404)


if __name__ == "__main__":
    unittest.main()
