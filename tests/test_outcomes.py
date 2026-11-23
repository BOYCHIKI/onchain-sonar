import json
import unittest

from sonar.analysis import outcomes
from sonar.db import DB


class FakeApp:
    def __init__(self):
        self.db = DB()


def pool(price=1.0, net="solana", token="T1"):
    return {"price": price, "network": net, "token": token, "symbol": "TK"}


class OutcomeTests(unittest.TestCase):
    def test_record_needs_price_and_is_idempotent(self):
        a = FakeApp()
        self.assertFalse(outcomes.record(a.db, 1, pool(price=None), [], "sedang", 1000))
        self.assertTrue(outcomes.record(a.db, 1, pool(1.0), ["fake_liq"], "rendah", 1000))
        outcomes.record(a.db, 1, pool(2.0), [], "sedang", 1000)                      # duplikat diabaikan
        r = a.db.one("SELECT * FROM meme_outcomes WHERE sig_id=1")
        self.assertEqual((r["p0"], r["confidence"], json.loads(r["flags"])), (1.0, "rendah", ["fake_liq"]))

    def test_process_measures_due_horizons_one_at_a_time(self):
        a = FakeApp()
        outcomes.record(a.db, 1, pool(1.0), [], "sedang", 1000)
        self.assertEqual(outcomes.process(a, now=1000 + 1800, fetch=lambda n, t: 2.0), 0)          # belum jatuh tempo
        self.assertEqual(outcomes.process(a, now=1000 + 3700, fetch=lambda n, t: 2.0), 1)
        r = a.db.one("SELECT p1,p6 FROM meme_outcomes WHERE sig_id=1")
        self.assertEqual((r["p1"], r["p6"]), (2.0, None))
        outcomes.process(a, now=1000 + 21700, fetch=lambda n, t: 0.4)
        self.assertEqual(a.db.one("SELECT p6 FROM meme_outcomes WHERE sig_id=1")["p6"], 0.4)

    def test_late_measurement_is_marked_missed_not_faked(self):
        a = FakeApp()
        outcomes.record(a.db, 1, pool(1.0), [], "sedang", 1000)
        outcomes.process(a, now=1000 + 3600 + 5000, fetch=lambda n, t: 9.9)              # terlambat jauh: jangan pakai harga ini
        self.assertEqual(a.db.one("SELECT p1 FROM meme_outcomes WHERE sig_id=1")["p1"], -1)
        s = outcomes.summary(a.db)
        self.assertEqual(s["missed"]["1"], 1)
        self.assertEqual(s["groups"]["all"]["1"]["n"], 0)

    def test_fetch_failure_does_not_stop_others(self):
        a = FakeApp()
        outcomes.record(a.db, 1, pool(1.0, token="A"), [], "sedang", 1000)
        outcomes.record(a.db, 2, pool(1.0, token="B"), [], "sedang", 1000)

        def fetch(n, t):
            if t == "A":
                raise RuntimeError("boom")
            return 1.5
        outcomes.process(a, now=1000 + 3700, fetch=fetch)
        self.assertIsNone(a.db.one("SELECT p1 FROM meme_outcomes WHERE sig_id=1")["p1"])      # dicoba lagi putaran berikut
        self.assertEqual(a.db.one("SELECT p1 FROM meme_outcomes WHERE sig_id=2")["p1"], 1.5)

    def test_summary_groups_and_rug_rate(self):
        a = FakeApp()
        for i, (p1, flags, conf) in enumerate([(2.0, [], "sedang"), (0.9, [], "sedang"), (0.3, ["fake_liq"], "rendah"), (0.4, ["no_sells"], "rendah")], start=1):
            outcomes.record(a.db, i, pool(1.0, token=f"T{i}"), flags, conf, 1000)
            a.db.exec("UPDATE meme_outcomes SET p1=? WHERE sig_id=?", (p1, i))
        s = outcomes.summary(a.db)
        self.assertEqual(s["tracked"], 4)
        self.assertEqual(s["groups"]["clean"]["1"]["up_pct"], 50.0)
        self.assertEqual(s["groups"]["flagged"]["1"]["rug_pct"], 100.0)                           # 0.3 dan 0.4 = turun >= 50%
        self.assertIn("bukan saran finansial", s["note"].lower())


if __name__ == "__main__":
    unittest.main()
