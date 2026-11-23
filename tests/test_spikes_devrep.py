import unittest

from sonar.analysis import devrep, spikes
from sonar.db import DB


def pool(buys, sells, liq=50000.0):
    return {"chain_id": 101, "token": "T", "buys_h1": buys, "sells_h1": sells, "liquidity": liq, "price": 1.0}


class SpikeTests(unittest.TestCase):
    def test_detects_surge_vs_snapshot_minutes_ago(self):
        db = DB()
        spikes.snapshot(db, pool(20, 10), 1000)
        now = 1000 + 900
        s = spikes.detect(db, pool(90, 20), {}, now)
        self.assertEqual((s["before"], s["after"], s["minutes"]), (30, 110, 15))
        self.assertGreaterEqual(s["ratio"], 3.6)

    def test_ignores_weak_or_risky_or_missing_history(self):
        db = DB()
        self.assertIsNone(spikes.detect(db, pool(90, 20), {}, 5000))                          # belum ada snapshot
        spikes.snapshot(db, pool(20, 10), 1000)
        self.assertIsNone(spikes.detect(db, pool(30, 15), {}, 1900))                          # kenaikan kecil
        self.assertIsNone(spikes.detect(db, pool(40, 100), {}, 1900))                         # penjual lebih banyak
        self.assertIsNone(spikes.detect(db, pool(90, 20, liq=5000), {}, 1900))                # likuiditas tipis
        self.assertIsNone(spikes.detect(db, pool(90, 20), {}, 1900, flags=("no_sells",)))     # honeypot
        self.assertIsNone(spikes.detect(db, pool(90, 20), {}, 1100))                          # snapshot terlalu baru (< 7 menit)

    def test_prune_removes_old_snapshots(self):
        db = DB()
        spikes.snapshot(db, pool(1, 1), 100)
        spikes.prune(db, 100 + spikes.KEEP + 1)
        self.assertEqual(db.one("SELECT COUNT(*) AS n FROM meme_snap")["n"], 0)


class DevRepTests(unittest.TestCase):
    def add(self, db, mint, level="low", ch=None, pk=None):
        db.exec("INSERT INTO sol_tokens(mint,status,added_at,auto,creator,level,cluster_held_pct,cluster_peak_pct) VALUES(?,'done',1,0,'C1',?,?,?)", (mint, level, ch, pk))

    def test_no_history_returns_none(self):
        db = DB()
        self.add(db, "m0")
        self.assertIsNone(devrep.reputation(db, "C1", "m0"))
        self.assertIsNone(devrep.reputation(db, None))

    def test_verdicts(self):
        db = DB()
        for m in ("a", "b", "c"):
            self.add(db, m, "low")
        self.assertEqual(devrep.reputation(db, "C1", "a")["verdict"], "ok")
        self.add(db, "d", "high")
        self.assertEqual(devrep.reputation(db, "C1", "a")["verdict"], "warn")             # 1 dari 3 bermasalah
        self.add(db, "e", "low", ch=5.0, pk=60.0)                                          # klaster menjual banyak
        self.add(db, "f", "high")
        r = devrep.reputation(db, "C1", "a")
        self.assertEqual((r["n"], r["bad"], r["verdict"]), (5, 3, "serial"))


if __name__ == "__main__":
    unittest.main()
