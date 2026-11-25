import json
import unittest
import urllib.error
import urllib.request

from sonar import labels
from sonar.analysis import intel
from sonar.app import App
from sonar.clients.helius import MAX_ACCOUNTS, HeliusError
from sonar.config import Config
from sonar.db import DB
from sonar.fixtures import FixtureTransport
from sonar.web.server import serve
from tests.helpers import make_app
from tests.test_intel import CREATOR, MINT, NOW, POOL, pool, sol_token

KEY = "helius_test_key_789"
DEC = 6
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def addr(i):
    return "H" + B58[i // 58] + B58[i % 58] + "x" * 41                 # 44 karakter base58 yang valid


def accounts(n, supply=1e9):
    """Akun token buatan: pemilik 0 = pool (45%), lalu sisanya mengecil; pemilik 3 punya DUA akun (harus digabung)."""
    out = [{"address": f"acc-pool", "owner": POOL, "amount": int(supply * 0.45 * 10 ** DEC)}]
    for i in range(1, n):
        amt = int(supply * 0.5 / (i + 20) * 10 ** DEC)
        out.append({"address": f"acc-{i}", "owner": addr(i), "amount": amt})
    if n > 3:
        out.append({"address": "acc-3b", "owner": addr(3), "amount": int(supply * 0.001 * 10 ** DEC)})
    return out


def hm_app(n=250, **cfg):
    app, tr = make_app({"helius": {"api_key": KEY, **cfg}})
    tr.helius_accounts = accounts(n)
    sol_token(app.db)
    app.db.exec("UPDATE sol_tokens SET decimals=? WHERE mint=?", (DEC, MINT))
    pool(app.db, MINT)
    return app, tr


class ClientTests(unittest.TestCase):
    def test_request_shape_aggregation_and_scaling(self):
        app, tr = hm_app(5)
        r = app.helius().holders(MINT, DEC)
        q = tr.helius_requests[0]
        self.assertEqual(q["query"]["api-key"], KEY)
        self.assertEqual((q["body"]["method"], q["body"]["params"]["mint"], q["body"]["params"]["limit"], q["body"]["params"]["page"]), ("getTokenAccounts", MINT, 1000, 1))
        self.assertEqual(r["holder"], 5)                                                        # akun ke-2 pemilik 3 digabung
        self.assertEqual(r["items"][0]["owner"], POOL)
        self.assertAlmostEqual(r["items"][0]["ui_amount"], 4.5e8)                               # satuan mentah dibagi 10^desimal
        self.assertTrue(all(r["items"][i]["ui_amount"] >= r["items"][i + 1]["ui_amount"] for i in range(len(r["items"]) - 1)))   # urut terbesar
        three = next(x for x in r["items"] if x["owner"] == addr(3))
        self.assertAlmostEqual(three["ui_amount"], 1e9 * 0.5 / 23 + 1e9 * 0.001, places=3)

    def test_too_many_accounts_and_error(self):
        app, tr = hm_app(10)
        tr.helius_total = MAX_ACCOUNTS + 1
        self.assertIsNone(app.helius().holders(MINT, DEC))                                      # DAS tidak terurut: jangan ambil sebagian
        self.assertEqual(len(tr.helius_requests), 1)
        tr.helius_total, tr.helius_fail = 0, 1
        with self.assertRaises(HeliusError) as cm:
            app.helius().holders(MINT, DEC)
        self.assertNotIn(KEY, str(cm.exception))


class FullMapTests(unittest.TestCase):
    def test_merges_rpc_graph_with_holder_list_groups_and_labels(self):
        app, tr = hm_app(250)
        labels.set_label(app.db, addr(3), "Binance hot", "cex", "import")
        m = intel.full_map(app, MINT, now=NOW)
        self.assertEqual((m["source"], m["total"], m["cu"]), ("helius", 250, 0))
        self.assertEqual(len(tr.helius_requests), 1)                                            # 251 akun = satu halaman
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

    def test_cache_refresh_and_expiry(self):
        app, tr = hm_app(120)
        intel.full_map(app, MINT, now=NOW)
        again = intel.full_map(app, MINT, now=NOW + 600)
        self.assertEqual((len(tr.helius_requests), again["cached_at"]), (1, NOW))               # dari cache
        intel.full_map(app, MINT, refresh=True, now=NOW + 700)
        self.assertEqual(len(tr.helius_requests), 2)                                           # refresh = ambil ulang
        intel.full_map(app, MINT, now=NOW + 7 * 3600)                                          # cache kedaluwarsa (> 6 jam)
        self.assertEqual(len(tr.helius_requests), 3)

    def test_no_key_failure_and_too_many_fall_back_to_rpc(self):
        app, tr = make_app()
        sol_token(app.db)
        m = intel.full_map(app, MINT, now=NOW)
        self.assertEqual((m["source"], m["ready"], tr.helius_requests), ("rpc", False, []))
        app2, tr2 = hm_app(50)
        tr2.helius_fail = 1
        m2 = intel.full_map(app2, MINT, now=NOW)
        self.assertEqual((m2["source"], m2["cu"]), ("rpc", 0))
        self.assertIn("nope", m2["error"])
        self.assertNotIn(KEY, json.dumps(m2))
        self.assertGreater(len(m2["nodes"]), 5)                                                 # tetap ada peta dari data RPC
        app3, tr3 = hm_app(50)
        tr3.helius_total = MAX_ACCOUNTS + 1
        m3 = intel.full_map(app3, MINT, now=NOW)
        self.assertEqual((m3["source"], m3["too_many"]), ("rpc", True))
        self.assertIsNone(intel.full_map(app, "Z" * 44, now=NOW))                               # token tak dikenal

    def test_pct_uses_holder_sum_when_supply_unknown(self):
        app, tr = hm_app(10)
        app.db.exec("UPDATE sol_tokens SET supply=0 WHERE mint=?", (MINT,))
        m = intel.full_map(app, MINT, now=NOW)
        owners = {a["owner"] for a in accounts(10)}
        total = sum(n["pct"] for n in m["nodes"] if n["id"] in owners)
        self.assertAlmostEqual(total, 100.0, places=3)


class MapApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tr = FixtureTransport()
        cls.tr.helius_accounts = accounts(60)
        cls.app = App(Config(data={"helius": {"api_key": KEY}}), DB(":memory:"), transport=cls.tr)
        sol_token(cls.app.db)
        cls.app.db.exec("UPDATE sol_tokens SET decimals=? WHERE mint=?", (DEC, MINT))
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
        self.assertEqual((code, c["map"]), (200, {"ready": True, "solana": True, "top": 300}))
        code, m = self.req(f"/api/intel/map?contract={MINT}")
        self.assertEqual((code, m["source"], m["total"], m["cu"]), (200, "helius", 60, 0))
        self.assertNotIn(KEY, json.dumps(m))
        self.assertEqual(self.req("/api/intel/map?contract=0xabc")[0], 400)
        self.assertEqual(self.req("/api/intel/map?contract=" + "Z" * 44)[0], 404)


if __name__ == "__main__":
    unittest.main()
