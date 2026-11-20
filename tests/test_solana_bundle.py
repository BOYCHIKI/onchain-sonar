import unittest

from tests.helpers import make_app
from sonar import services as svc
from sonar.analysis import solana as S
from sonar.fixtures import SOL_BUNDLE, SOL_CREATOR, SOL_FUNDER, SOL_MINT, SOL_SAFE, SOL_SNIPER, b58
from sonar.workers.solana import add_sol_token, process_sol_tokens, refresh_creators

SUPPLY = 1_000_000_000


class BundleAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.app, self.tr = make_app()
        self.sc = self.app.solana()

    def launch(self):
        return S.launch_info(self.sc, SOL_MINT, max_pages=3, max_txs=25)

    def test_launch_info_finds_creator_slot_and_orders_oldest_first(self):
        li = self.launch()
        self.assertEqual((li["creator"], li["slot0"], li["complete"], li["partial"]), (SOL_CREATOR, 1000, True, False))
        slots = [t["slot"] for t in li["txs"]]
        self.assertEqual(slots, sorted(slots))
        self.assertEqual(len(li["txs"]), 7)

    def test_bundle_snipers_and_organic_split_by_slot(self):
        b = S.analyze_bundle(self.launch(), SOL_MINT, SUPPLY, bundle_window=2, sniper_window=10)
        self.assertEqual((b["n_bundle"], b["same_slot_n"]), (4, 3))                  # B1-B3 di slot peluncuran, B4 satu slot kemudian
        self.assertAlmostEqual(b["bundle_pct"], 12.0)
        self.assertEqual(b["n_snipers"], 1)
        self.assertAlmostEqual(b["sniper_pct"], 2.0)
        self.assertEqual({w["owner"] for w in b["wallets"] if w["kind"] == "bundle"}, set(SOL_BUNDLE))
        self.assertNotIn(b58("sol-organic"), {w["owner"] for w in b["wallets"]})     # pembeli organik jauh setelahnya: bukan bundle
        self.assertEqual(b["wallets"][-1]["owner"], SOL_SNIPER)

    def test_window_parameters_change_classification(self):
        li = self.launch()
        self.assertEqual(S.analyze_bundle(li, SOL_MINT, SUPPLY, bundle_window=0)["n_bundle"], 3)
        wide = S.analyze_bundle(li, SOL_MINT, SUPPLY, bundle_window=2, sniper_window=200)
        self.assertEqual(wide["n_snipers"], 2)                                        # organik ikut sniper bila jendela sangat lebar
        self.assertIsNone(S.analyze_bundle({"txs": [], "slot0": None}, SOL_MINT, SUPPLY))
        self.assertIsNone(S.analyze_bundle(li, SOL_MINT, 0))

    def test_non_signer_receiver_is_not_a_buyer(self):
        li = self.launch()
        for t in li["txs"]:                                                           # pemilik tidak menandatangani: bukan pembeli (mis. pool)
            for k in t["tx"]["transaction"]["message"]["accountKeys"]:
                k["signer"] = False
        b = S.analyze_bundle(li, SOL_MINT, SUPPLY)
        self.assertEqual((b["n_bundle"], b["n_snipers"]), (0, 0))

    def test_creator_buy_is_dev_buy_not_bundle(self):
        li = self.launch()
        li["txs"][1]["tx"]["meta"]["postTokenBalances"][0]["owner"] = SOL_CREATOR     # pembeli pertama ternyata pembuat sendiri
        li["txs"][1]["tx"]["transaction"]["message"]["accountKeys"][0]["pubkey"] = SOL_CREATOR
        b = S.analyze_bundle(li, SOL_MINT, SUPPLY)
        self.assertAlmostEqual(b["dev_buy_pct"], 3.0)
        self.assertEqual(b["n_bundle"], 3)

    def test_funding_source_and_links(self):
        self.assertEqual(S.funding_source(self.sc, SOL_BUNDLE[0]), SOL_FUNDER)
        self.assertIsNone(S.funding_source(self.sc, b58("tak-ada-riwayat")))
        self.tr.sol["sigs"][SOL_BUNDLE[3]] = [b58(f"x{i}", 64) for i in range(1000)]    # wallet lama/aktif: tak bisa dilacak
        self.assertIsNone(S.funding_source(self.sc, SOL_BUNDLE[3]))
        b = S.analyze_bundle(self.launch(), SOL_MINT, SUPPLY)
        links = S.link_funders(self.sc, b, SOL_CREATOR, max_checks=6)
        self.assertEqual(set(links["funders"][SOL_FUNDER]), {SOL_BUNDLE[0], SOL_BUNDLE[1]})   # pendana sama untuk dua wallet
        self.assertEqual(links["funders"][SOL_CREATOR], [SOL_BUNDLE[2]])                      # didanai pembuat
        self.assertTrue(links["linked_to_creator"])
        self.assertEqual(links["linked_groups"], 2)

    def test_cluster_orders_linked_first_and_caps(self):
        b = S.analyze_bundle(self.launch(), SOL_MINT, SUPPLY)
        links = S.link_funders(self.sc, b, SOL_CREATOR)
        cl = S.cluster_wallets(SOL_CREATOR, b, links, max_wallets=6)
        self.assertEqual(cl[0], {"owner": SOL_CREATOR, "role": "creator"})
        self.assertEqual([w["role"] for w in cl[1:]], ["bundle_linked"] * 3 + ["bundle"])
        self.assertEqual(len(S.cluster_wallets(SOL_CREATOR, b, links, max_wallets=3)), 3)
        self.assertEqual(S.cluster_wallets(None, None, None), [])

    def test_score_flags_for_bundle(self):
        safe = {"mint_authority": None, "freeze_authority": None}
        calm, _, f0 = S.score_token(safe, {"top10_ex_pool": 5.0}, "c", 0.0, True, {"n_bundle": 1, "bundle_pct": 1, "sniper_pct": 0}, None)
        r, lv, fl = S.score_token(safe, {"top10_ex_pool": 5.0}, "c", 0.0, True,
                                  {"n_bundle": 5, "bundle_pct": 25.0, "sniper_pct": 12.0, "partial": True},
                                  {"linked_groups": 1, "linked_to_creator": True})
        self.assertEqual(f0, [])
        self.assertEqual(set(fl), {"bundled_launch", "bundle_heavy", "sniper_heavy", "bundle_partial", "bundle_linked"})
        self.assertGreater(r, calm + 30)
        self.assertIn(lv, ("medium", "high"))
        _, _, f2 = S.score_token(safe, {"top10_ex_pool": 5.0}, "c", 0.0, True, {"n_bundle": 2, "bundle_pct": 30.0, "sniper_pct": 0}, None)
        self.assertNotIn("bundled_launch", f2)                                        # < 3 wallet: bukan bundle


class BundleScanTests(unittest.TestCase):
    def setUp(self):
        self.app, self.tr = make_app()

    def scan(self, mint, now=1000):
        add_sol_token(self.app, mint)
        self.assertEqual(process_sol_tokens(self.app, now=now), 1)
        return svc.sol_token_detail(self.app, mint)

    def test_scan_stores_bundle_links_and_cluster(self):
        d = self.scan(SOL_MINT)
        self.assertTrue({"bundled_launch", "bundle_linked"} <= set(d["flags"]))
        self.assertEqual(d["bundle"]["n_bundle"], 4)
        self.assertEqual(len(d["links"]["funders"]), 2)
        roles = [w["role"] for w in d["cluster"]]
        self.assertEqual(roles, ["creator", "bundle_linked", "bundle_linked", "bundle_linked", "bundle"])
        self.assertAlmostEqual(d["cluster_held_pct"], 12 + 4 * 3)                        # pembuat 12% + empat wallet bundle 3%
        self.assertEqual(d["level"], "high")

    def test_safe_token_has_no_bundle(self):
        d = self.scan(SOL_SAFE)
        self.assertEqual(d["bundle"]["n_bundle"], 0)
        self.assertNotIn("bundled_launch", d["flags"])
        self.assertEqual(d["level"], "low")

    def test_rate_limited_launch_data_degrades(self):
        self.tr.sol["limited"] = {"getTransaction"}
        d = self.scan(SOL_MINT)
        self.assertEqual(d["status"], "done")
        self.assertEqual(d["bundle"], {})
        self.assertIn("creator_unknown", d["flags"])

    def test_cluster_sell_alerts_once_with_all_wallets(self):
        self.scan(SOL_MINT)
        self.app.cfg.update({"dev": {"min_exit_pct": 0.5}}, save=False)
        self.assertEqual(refresh_creators(self.app, now=2000), 0)
        for b in SOL_BUNDLE[:2]:                                                          # dua wallet bundle menjual semuanya (6% total)
            self.tr.sol["balances"][(b, SOL_MINT)] = 0.0
        self.assertEqual(refresh_creators(self.app, now=2100), 1)
        ev = [e for e in self.app.db.recent_events(limit=20) if e["kind"] == "DEV"][0]
        self.assertIn("Klaster dev+bundle", ev["title"])
        self.assertIn("6.00%", ev["title"])
        self.assertEqual(ev["detail"]["wallets"], 5)
        self.assertEqual(refresh_creators(self.app, now=2200), 0)                         # tidak dobel
        d = svc.sol_token_detail(self.app, SOL_MINT)
        self.assertAlmostEqual(d["cluster_held_pct"], 18.0)
        self.assertAlmostEqual(d["creator_held_pct"], 12.0)

    def test_partial_balance_read_does_not_cause_false_alert(self):
        self.scan(SOL_MINT)
        self.tr.sol["limited"] = {"getTokenAccountsByOwner"}                              # semua pembacaan saldo gagal
        for b in SOL_BUNDLE:
            self.tr.sol["balances"][(b, SOL_MINT)] = 0.0
        self.assertEqual(refresh_creators(self.app, now=2000), 0)                         # tidak menyimpulkan "jual" dari data gagal
        self.assertAlmostEqual(svc.sol_token_detail(self.app, SOL_MINT)["cluster_held_pct"], 24.0)

    def test_old_database_gets_new_columns(self):
        import sqlite3
        from sonar.db import DB
        import os
        import tempfile
        path = os.path.join(tempfile.mkdtemp(), "old.db")
        c = sqlite3.connect(path)
        c.execute("CREATE TABLE sol_tokens(mint TEXT PRIMARY KEY, status TEXT DEFAULT 'pending', error TEXT DEFAULT '', symbol TEXT DEFAULT '', "
                  "name TEXT DEFAULT '', decimals INTEGER DEFAULT 0, supply REAL DEFAULT 0, mint_auth TEXT, freeze_auth TEXT, creator TEXT, "
                  "created_ts REAL, creator_held_pct REAL, creator_peak_pct REAL, top1_pct REAL, top5_pct REAL, top10_pct REAL, "
                  "top10_ex_pool_pct REAL, holders TEXT DEFAULT '[]', risk REAL, level TEXT, flags TEXT DEFAULT '[]', auto INTEGER DEFAULT 0, "
                  "added_at REAL, last_scan REAL DEFAULT 0, last_creator_check REAL DEFAULT 0)")
        c.execute("INSERT INTO sol_tokens(mint) VALUES('M1')")
        c.commit()
        c.close()
        db = DB(path)
        row = db.one("SELECT * FROM sol_tokens WHERE mint='M1'")
        self.assertIn("cluster", row)
        self.assertEqual(row["bundle"], "{}")
        db.conn.close()
        DB(path).conn.close()                                                            # membuka lagi tidak error (idempoten)


if __name__ == "__main__":
    unittest.main()
