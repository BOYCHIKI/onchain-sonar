import json
import unittest

from sonar.analysis import snipers
from sonar.config import Config
from sonar.db import DB
from sonar.workers.solana import refresh_snipers


class App:
    def __init__(self):
        self.db = DB()
        self.cfg = Config()


def bundle(*pcts, kind="sniper"):
    return {"wallets": [{"owner": f"W{i}", "kind": kind, "pct": p} for i, p in enumerate(pcts)] + [{"owner": "H", "kind": "holder", "pct": 5.0}]}


class SniperTests(unittest.TestCase):
    def test_initial_state_ignores_small_or_missing(self):
        self.assertIsNone(snipers.initial_state(None))
        self.assertIsNone(snipers.initial_state(bundle(0.3, 0.2)))
        st = snipers.initial_state(bundle(4.0, 2.0, kind="bundle"))
        self.assertEqual((st["peak"], len(st["wallets"])), (6.0, 2))                       # pemegang biasa tidak ikut

    def test_exit_decision(self):
        st = {"peak": 10.0}
        self.assertEqual(snipers.exit_decision(st, 9.0)[0], False)                         # turun kecil
        self.assertEqual(snipers.exit_decision(st, 5.0)[0], True)
        self.assertEqual(snipers.exit_decision({"peak": 1.5}, 0.9)[0], False)              # turun < 1 poin
        self.assertEqual(snipers.exit_decision({"peak": 0.6}, 0.0)[0], False)              # puncak terlalu kecil

    def test_refresh_baseline_then_alert_once(self):
        a = App()
        supply = 1_000_000.0
        a.db.exec("INSERT INTO sol_tokens(mint,status,added_at,auto,symbol,supply,last_scan,bundle,creator) VALUES('M1','done',1,0,'TK',?,?,?, 'C')",
                  (supply, 10_000, json.dumps(bundle(6.0, 4.0))))
        held = {"W0": 60_000.0, "W1": 40_000.0}
        bal = lambda owner, mint: held[owner]
        self.assertEqual(refresh_snipers(a, now=10_100, balance=bal), 0)                    # baseline
        self.assertEqual(refresh_snipers(a, now=10_300, balance=bal), 0)                    # belum ada penurunan
        held["W0"] = 5_000.0                                                                # jual hampir semua: 10% -> 4.5%
        self.assertEqual(refresh_snipers(a, now=10_500, balance=bal), 1)
        ev = a.db.q("SELECT type, title FROM events WHERE kind='DEV'")
        self.assertEqual(ev[0]["type"], "SNIPER_EXIT")
        self.assertEqual(refresh_snipers(a, now=10_700, balance=bal), 0)                    # kunci dedupe: tidak mengulang

    def test_partial_balance_failure_does_not_conclude(self):
        a = App()
        a.db.exec("INSERT INTO sol_tokens(mint,status,added_at,auto,symbol,supply,last_scan,bundle,creator) VALUES('M2','done',1,0,'TK',1000000,10000,?, 'C')",
                  (json.dumps(bundle(6.0, 4.0)),))
        refresh_snipers(a, now=10_100, balance=lambda o, m: 60_000.0)

        def flaky(owner, mint):
            if owner == "W1":
                raise RuntimeError("429")
            return 0.0
        self.assertEqual(refresh_snipers(a, now=10_400, balance=flaky), 0)
        self.assertEqual(a.db.one("SELECT COUNT(*) AS n FROM events")["n"], 0)


if __name__ == "__main__":
    unittest.main()
