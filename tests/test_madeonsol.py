import unittest

from sonar.analysis import rank
from sonar.clients.madeonsol import MadeOnSolClient, MadeOnSolError, normalize, rows_of
from sonar.config import Config
from sonar.db import DB
from sonar.workers.madeonsol import process_madeonsol

A1 = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"
A2 = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"


class App:
    def __init__(self):
        self.db = DB()
        self.cfg = Config()
        self.cfg.data["madeonsol"].update(enabled=True, api_key="msk_test")
        self._mos_http = None

    def native_price(self, chain):
        return 100.0, 0


class MadeOnSolTests(unittest.TestCase):
    def test_normalize_tolerates_shapes_and_units(self):
        usd = {"leaderboard": [{"wallet": A1, "name": "Alice", "pnl_usd": 1234.5, "volume_usd": 9999, "winrate": 61}]}
        sol = {"data": {"kols": [{"address": A2, "twitter": "bob", "pnl_sol": 10.0}]}}
        self.assertEqual(normalize(usd)[0]["pnl_usd"], 1234.5)
        r = normalize(sol, sol_usd=150.0)[0]
        self.assertEqual((r["name"], r["pnl_usd"]), ("bob", 1500.0))                              # SOL dikonversi dengan harga SOL
        self.assertEqual(normalize(sol), [])                                                      # SOL tanpa harga: tidak menebak
        self.assertEqual(normalize([{"wallet": "short", "pnl_usd": 1}]), [])                      # alamat tidak valid dibuang
        self.assertEqual(rows_of({"unknown": 1}), [])

    def test_worker_saves_rank_labels_and_status(self):
        a = App()
        data = {"7d": {"kols": [{"wallet": A1, "name": "Alice", "pnl_usd": 100.0}]},
                "30d": {"kols": [{"wallet": A1, "name": "Alice", "pnl_usd": 900.0}, {"wallet": A2, "name": "Bob", "pnl_usd": 2000.0}]},
                "180d": {"kols": [{"wallet": A2, "name": "Bob", "pnl_usd": 50000.0}]}}
        out = process_madeonsol(a, now=10_000_000.0, fetch=lambda period, limit: data[period])
        self.assertEqual(out["rows"], 2)
        r30 = rank.leaderboard(a.db, platform="solana_kol", window="30d")["rows"]
        self.assertEqual([x["address"] for x in r30], [A2, A1])
        self.assertEqual(r30[0]["platform_name"], "Solana KOL")
        self.assertEqual(rank.leaderboard(a.db, platform="solana_kol", window="all")["rows"][0]["address"], A2)
        self.assertEqual(a.db.one("SELECT name FROM labels WHERE address=?", (A1,))["name"], "KOL Alice")
        st = a.db.kv_get("mos_status")
        self.assertEqual(st["counts"], {"pnl_7d": 1, "pnl_30d": 2, "pnl_all": 1})
        self.assertIsNone(process_madeonsol(a, now=10_000_100.0, fetch=lambda p, l: data[p]).get("rows"))     # belum waktunya: tidak memanggil lagi

    def test_unrecognised_shape_is_reported_not_silent(self):
        a = App()
        process_madeonsol(a, now=10_000_000.0, fetch=lambda p, l: {"items": [{"foo": 1, "bar": 2}]})
        st = a.db.kv_get("mos_status")
        self.assertEqual(st["sample_keys"], ["bar", "foo"])                                       # bantu mendiagnosis nama kolom
        self.assertEqual(st["counts"], {"pnl_7d": 0, "pnl_30d": 0, "pnl_all": 0})

    def test_failure_of_one_period_keeps_others_and_requires_key(self):
        a = App()

        def fetch(period, limit):
            if period == "30d":
                raise RuntimeError("429")
            return {"kols": [{"wallet": A1, "name": "A", "pnl_usd": 5.0}]}
        process_madeonsol(a, now=10_000_000.0, fetch=fetch)
        st = a.db.kv_get("mos_status")
        self.assertIn("429", st["error"])
        self.assertEqual(st["counts"]["pnl_7d"], 1)
        with self.assertRaises(MadeOnSolError):
            MadeOnSolClient("", None).leaderboard_raw()
        b = App()
        b.cfg.data["madeonsol"]["api_key"] = ""
        self.assertEqual(process_madeonsol(b)["skipped"], "disabled")


if __name__ == "__main__":
    unittest.main()
