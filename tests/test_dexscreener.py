import unittest

from sonar.analysis import outcomes
from sonar.clients.dexscreener import DexScreenerClient
from sonar.db import DB


class FakeHttp:
    def __init__(self, pages):
        self.pages, self.urls = pages, []

    def get(self, url, headers=None):
        self.urls.append(url)
        return type("R", (), {"data": self.pages.pop(0)})()


def pr(pool, price):
    return {"pairAddress": pool, "priceUsd": str(price)}


class ClientTests(unittest.TestCase):
    def test_pool_prices_lowercase_keys_and_bad_prices_skipped(self):
        http = FakeHttp([{"pairs": [pr("0xPoolA", 1.5), pr("0xPOOLB", 0), pr("0xpoolc", "abc"), {"priceUsd": "3"}]}])
        c = DexScreenerClient(http)
        r = c.pool_prices("bsc", ["0xPoolA", "0xPOOLB"])
        self.assertEqual(r, {"0xpoola": 1.5})                                                  # harga 0 / bukan angka / tanpa alamat pool dibuang
        self.assertEqual(http.urls[0], "https://api.dexscreener.com/latest/dex/pairs/bsc/0xPoolA,0xPOOLB")
        self.assertEqual(c.pool_prices("bukan-jaringan", ["x"]), {})
        self.assertEqual(c.pool_prices("bsc", []), {})
        self.assertEqual(len(http.urls), 1)                                                    # kasus kosong/tak dikenal tidak memanggil API

    def test_batches_of_30_pools(self):
        pools = [f"P{i:02d}" for i in range(65)]
        http = FakeHttp([{"pairs": [pr("P00", 1)]}, {"pairs": [pr("P40", 4)]}, {"pairs": []}])
        r = DexScreenerClient(http).pool_prices("solana", pools)
        self.assertEqual(len(http.urls), 3)                                                    # 65 pool = 3 panggilan
        self.assertEqual(r, {"p00": 1.0, "p40": 4.0})


class App:
    def __init__(self):
        self.db = DB()
        self.calls = {"gt": []}

    def geckoterminal(self):
        app = self

        class GT:
            def pool_price(self, net, pool):
                app.calls["gt"].append(pool)
                return 7.0 if pool == "PoolF" or pool == "PF" else None
        return GT()


def seed(db, rows, ts=1000):
    for i, (tok, pool) in enumerate(rows, 1):
        db.exec("INSERT INTO meme_outcomes(sig_id,network,token,symbol,confidence,flags,ts,p0,kind,pool) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (i, "solana", tok, "S", "sedang", "[]", ts, 1.0, "new", pool))


class ProcessTests(unittest.TestCase):
    def test_pool_batch_first_then_limited_geckoterminal_fallback(self):
        a = App()
        seed(a.db, [("a", "PoolA"), ("b", "PoolB"), ("fallback", "PoolF"), ("nobody", "PoolN")])
        seen = []

        def batch(net, pools):
            seen.append((net, sorted(pools)))
            return {"poola": 2.0, "poolb": 0.5}
        done = outcomes.process(a, now=1000 + 3700, fetch_batch=batch)
        self.assertEqual(seen, [("solana", ["poola", "poolb", "poolf", "pooln"])])              # satu panggilan massal per jaringan, kunci pool huruf kecil
        self.assertEqual(done, 3)                                                              # a, b dari batch; fallback dari GeckoTerminal
        p1 = {r["token"]: r["p1"] for r in a.db.q("SELECT token,p1 FROM meme_outcomes")}
        self.assertEqual((p1["a"], p1["b"], p1["fallback"], p1["nobody"]), (2.0, 0.5, 7.0, None))     # yang tak ditemukan dicoba lagi putaran berikut
        self.assertEqual(sorted(a.calls["gt"]), ["PoolF", "PoolN"])                                 # cadangan memakai harga POOL, bukan harga token

    def test_price_of_other_pool_is_never_used(self):
        a = App()
        seed(a.db, [("tok", "PoolReal")])
        outcomes.process(a, now=1000 + 3700, fetch_batch=lambda net, pools: {"pooldead": 1e-11})   # pool lain (mis. pair mati) tidak boleh dipakai
        self.assertIsNone(a.db.one("SELECT p1 FROM meme_outcomes WHERE sig_id=1")["p1"])

    def test_old_rows_without_pool_use_the_meme_pool_table(self):
        a = App()
        seed(a.db, [("tok", None)])
        a.db.exec("INSERT INTO meme_pools(chain_id,token,network,pool,first_seen,last_seen) VALUES(101,'tok','solana','PoolOld',1,2)")
        outcomes.process(a, now=1000 + 3700, fetch_batch=lambda net, pools: {"poolold": 3.0})
        self.assertEqual(a.db.one("SELECT p1 FROM meme_outcomes WHERE sig_id=1")["p1"], 3.0)

    def test_batch_failure_falls_back_and_cap_applies(self):
        a = App()
        seed(a.db, [(f"t{i}", f"P{i}") for i in range(10)] + [("fallback", "PF")])

        def boom(net, pools):
            raise RuntimeError("dexscreener down")
        outcomes.process(a, now=1000 + 3700, fetch_batch=boom)
        self.assertEqual(len(a.calls["gt"]), outcomes.MAX_FALLBACK)                            # cadangan dibatasi agar tidak memicu 429

    def test_late_measurements_are_marked_missed_without_calling_apis(self):
        a = App()
        seed(a.db, [("a", "PoolA")])
        called = []
        outcomes.process(a, now=1000 + 3600 + 5000, fetch_batch=lambda n, p: called.append(p) or {"poola": 9.0})
        self.assertEqual(called, [])                                                           # terlalu terlambat: tidak memanggil API
        self.assertEqual(a.db.one("SELECT p1 FROM meme_outcomes WHERE sig_id=1")["p1"], -1)


if __name__ == "__main__":
    unittest.main()
