import json
import unittest

from tests.helpers import make_app, load
from sonar import services as svc
from sonar.analysis import dev as D
from sonar.workers.alerts import process_alerts
from sonar.workers.dev import process_dev, process_dev_watch, refresh_token_dev
from sonar.workers.tokens import process_tokens

CH = 8453
M = load("dev_meta.json")
TG = {"telegram": {"lang": "id", "bot_token": "1:X", "chat_id": "1", "min_notional_usd": 1, "max_per_minute": 20}}
CFG = {"min_link_pct": 0.05, "max_wallets": 40, "min_exit_pct": 0.5, "max_contract_checks": 30}
Z = "0x" + "0" * 40
SC = 10 ** 18


def tx(i, ts, frm, to, pct, supply=10 ** 9, contract="0x" + "c" * 40, h=None):
    return {"hash": h or f"0xh{i}", "timeStamp": str(ts), "blockNumber": str(i), "transactionIndex": "0", "from": frm, "to": to,
            "contractAddress": contract, "value": str(int(supply * SC * pct / 100)), "tokenDecimal": "18"}


def fresh(deployer="0xd"):
    return D.new_state(deployer, "0x" + "c" * 40, 10 ** 9, 18)


class AnalysisTests(unittest.TestCase):
    def test_split_chain_follows_hops_and_counts_sells(self):
        st, pool = fresh(), "0xpool"
        rows = [tx(1, 10, Z, "0xd", 100), tx(2, 20, "0xd", pool, 30), tx(3, 30, "0xd", "0xa1", 5), tx(4, 31, "0xd", "0xa2", 5),
                tx(5, 40, "0xa1", "0xa1b", 5), tx(6, 50, "0xa2", pool, 5)]
        D.process(st, rows, CFG, lambda a: a == pool)
        self.assertEqual(set(st["wallets"]), {"0xd", "0xa1", "0xa2", "0xa1b"})
        self.assertEqual(st["wallets"]["0xa1b"]["hop"], 2)
        kinds = [e["kind"] for e in st["exits"]]
        self.assertEqual(kinds.count("lp_add"), 1)       # LP awal bukan jual
        self.assertEqual(kinds.count("sell_dex"), 1)
        s = D.summarize(st)
        self.assertAlmostEqual(s["sold_pct"], 5.0)
        self.assertAlmostEqual(s["lp_pct"], 30.0)
        self.assertAlmostEqual(s["held_pct"], 65.0)       # deployer 60 + A1B 5

    def test_hub_heuristic_without_contract_check(self):
        st = fresh()
        rows = [tx(1, 10, Z, "0xd", 100), tx(2, 20, "0xd", "0xpool", 20)]
        rows += [tx(3 + i, 30 + i, f"0xs{i}", "0xpool", 0.1) for i in range(3)]  # pool menerima dari >= 3 pengirim
        D.process(st, rows, CFG, None)
        self.assertIn("0xpool", st["pools"])
        self.assertNotIn("0xpool", st["wallets"])

    def test_small_distribution_not_linked_but_counted_as_moved(self):
        st = fresh()
        rows = [tx(1, 10, Z, "0xd", 100), tx(2, 20, "0xd", "0xdust", 0.01)]
        D.process(st, rows, CFG, lambda a: False)
        self.assertNotIn("0xdust", st["wallets"])
        self.assertEqual(st["exits"][-1]["kind"], "moved_out")

    def test_wallet_cap(self):
        st = fresh()
        rows = [tx(1, 10, Z, "0xd", 100)] + [tx(2 + i, 20 + i, "0xd", f"0xw{i}", 1) for i in range(10)]
        D.process(st, rows, {**CFG, "max_wallets": 4}, lambda a: False)
        self.assertEqual(len(st["wallets"]), 4)
        self.assertEqual(sum(1 for e in st["exits"] if e["kind"] == "moved_out"), 7)  # 3 terlacak, sisanya tak terlacak tetapi tetap dicatat

    def test_mint_to_other_wallet_becomes_root_but_contract_mint_does_not(self):
        st = fresh()
        D.process(st, [tx(1, 10, Z, "0xowner", 50), tx(2, 11, Z, "0xlaunchpad", 50)], CFG, lambda a: a == "0xlaunchpad")
        self.assertEqual(st["wallets"]["0xowner"]["rel"], "mint_recv")
        self.assertNotIn("0xlaunchpad", st["wallets"])

    def test_incremental_is_idempotent_and_dedupes_same_second(self):
        st, pool = fresh(), "0xpool"
        rows = [tx(1, 10, Z, "0xd", 100), tx(2, 20, "0xd", pool, 30), tx(3, 20, "0xd", "0xa1", 5)]
        D.process(st, rows, CFG, lambda a: a == pool)
        snap = json.dumps(st, sort_keys=True)
        self.assertEqual(D.process(st, rows, CFG, lambda a: a == pool), [])   # transfer yang sama tidak dihitung dua kali
        self.assertEqual(json.dumps(st, sort_keys=True), snap)

    def test_pool_in_recorded_when_dev_pulls_from_pool(self):
        st, pool = fresh(), "0xpool"
        D.process(st, [tx(1, 10, Z, "0xd", 100), tx(2, 20, "0xd", pool, 40)], CFG, lambda a: a == pool)
        new = D.process(st, [tx(3, 30, pool, "0xd", 40)], CFG, lambda a: a == pool)
        self.assertEqual([e["kind"] for e in new], ["pool_in"])

    def test_burn_is_not_a_sale(self):
        st = fresh()
        D.process(st, [tx(1, 10, Z, "0xd", 100), tx(2, 20, "0xd", "0x" + "0" * 39 + "1", 0)], CFG, lambda a: False)
        D.process(st, [tx(3, 30, "0xd", "0x000000000000000000000000000000000000dead", 10)], CFG, lambda a: False)
        s = D.summarize(st)
        self.assertEqual(s["sold_pct"], 0)
        self.assertEqual(s["moved_pct"], 0)

    def test_risk_levels_order(self):
        calm = fresh()
        D.process(calm, [tx(1, 10, Z, "0xd", 100), tx(2, 20, "0xd", "0xpool", 98)], CFG, lambda a: a == "0xpool")
        bad = fresh()
        rows = [tx(1, 10, Z, "0xd", 100), tx(2, 20, "0xd", "0xpool", 10)] + [tx(3 + i, 30 + i, "0xd", f"0xw{i}", 8) for i in range(8)]
        rows += [tx(20 + i, 100 + i, f"0xw{i}", "0xpool", 8) for i in range(6)]
        D.process(bad, rows, CFG, lambda a: a == "0xpool")
        self.assertLess(D.summarize(calm)["risk"], D.summarize(bad)["risk"])
        self.assertEqual(D.summarize(bad)["level"], "high")
        self.assertEqual(D.summarize(calm)["level"], "low")


class ScenarioTests(unittest.TestCase):
    """Skenario fixture 'RUGX': dev memecah wallet, menjual, memindahkan; pembeli B5 didanai dev."""

    def setUp(self):
        self.app, self.tr = make_app(TG)
        self.app.cfg.update({"etherscan": {"chain_ids": [CH]}}, save=False)
        svc.add_token(self.app, CH, M["TOKEN"])
        process_tokens(self.app)
        self.tok = self.app.db.one("SELECT * FROM tokens WHERE contract=?", (M["TOKEN"],))

    def state(self):
        return self.app.db.kv_get(f"devstate:{self.tok['id']}")

    def test_cluster_built_from_scan(self):
        self.assertEqual(self.tok["status"], "done")
        st = self.state()
        self.assertEqual(st["deployer"], M["DEPLOYER"])
        want = {M["DEPLOYER"], *M["A"], M["A1B"], M["X"], M["BUYERS"][4]}
        self.assertEqual(set(st["wallets"]), want)
        self.assertEqual(st["wallets"][M["A1B"]]["hop"], 2)
        self.assertEqual(st["wallets"][M["BUYERS"][4]]["rel"], "funded")      # pembeli didanai dev = orang dalam
        self.assertEqual(set(st["pools"]), {M["POOL"]})
        s = D.summarize(st)
        self.assertAlmostEqual(s["sold_pct"], 5.0, places=3)
        self.assertAlmostEqual(s["lp_pct"], 30.0, places=3)
        self.assertEqual(s["insiders"], 1)
        self.assertEqual(s["n_linked"], 7)
        self.assertGreater(s["risk"], 25)

    def test_token_detail_exposes_dev_and_flags_buyers(self):
        d = svc.token_detail(self.app, self.tok["id"])
        self.assertEqual(d["dev"]["deployer"], M["DEPLOYER"])
        self.assertTrue(d["dev"]["wallets"])
        rel = {b["wallet"]: b["dev_rel"] for b in d["buyers"]}
        self.assertEqual(rel.get(M["BUYERS"][4]), "funded")
        self.assertTrue(any(v == "token_recv" for v in rel.values()))     # A1..A4 muncul sebagai pembeli awal tetapi terkait dev

    def test_refresh_emits_events_for_new_sell_and_split_and_is_idempotent(self):
        t = M["T0"] + 9000
        self.tr.extra_transfers[M["TOKEN"]] = [
            {**load("es_tokentx_contract_" + M["TOKEN"][2:10] + ".json")["result"][0], "hash": "0xnew1", "timeStamp": str(t),
             "blockNumber": "32000001", "from": M["A"][3], "to": M["POOL"], "value": str(int(10 ** 9 * SC * 10 / 100))},
            {**load("es_tokentx_contract_" + M["TOKEN"][2:10] + ".json")["result"][0], "hash": "0xnew2", "timeStamp": str(t + 5),
             "blockNumber": "32000002", "from": M["A1B"], "to": "0x" + "9" * 40, "value": str(int(10 ** 9 * SC * 3 / 100))}]
        self.assertEqual(refresh_token_dev(self.app, self.tok, now=t + 60), 2)
        evs = [e for e in self.app.db.recent_events(limit=50) if e["kind"] == "DEV"]
        self.assertEqual({e["type"] for e in evs}, {"DEV_SELL", "DEV_SPLIT"})
        self.assertIn("MENJUAL 10.00%", [e for e in evs if e["type"] == "DEV_SELL"][0]["title"])
        self.assertIn("0x" + "9" * 40, self.state()["wallets"])            # klaster tumbuh saat dev memecah lagi
        self.assertEqual(refresh_token_dev(self.app, self.tok, now=t + 120), 0)   # tidak dobel
        self.assertEqual(len([e for e in self.app.db.recent_events(limit=50) if e["kind"] == "DEV"]), 2)

    def test_small_exit_below_threshold_is_silent(self):
        t = M["T0"] + 9000
        self.tr.extra_transfers[M["TOKEN"]] = [
            {**load("es_tokentx_contract_" + M["TOKEN"][2:10] + ".json")["result"][0], "hash": "0xsmall", "timeStamp": str(t),
             "blockNumber": "32000001", "from": M["A"][3], "to": M["POOL"], "value": str(int(10 ** 9 * SC * 0.1 / 100))}]
        self.assertEqual(refresh_token_dev(self.app, self.tok, now=t + 60), 0)
        self.assertAlmostEqual(D.summarize(self.state())["sold_pct"], 5.1, places=3)   # tetap tercatat

    def test_dev_alert_goes_to_telegram_and_can_be_disabled(self):
        t = M["T0"] + 9000
        self.tr.extra_transfers[M["TOKEN"]] = [
            {**load("es_tokentx_contract_" + M["TOKEN"][2:10] + ".json")["result"][0], "hash": "0xnew1", "timeStamp": str(t),
             "blockNumber": "32000001", "from": M["A"][3], "to": M["POOL"], "value": str(int(10 ** 9 * SC * 10 / 100))}]
        refresh_token_dev(self.app, self.tok, now=t + 60)
        self.assertEqual(process_alerts(self.app, now=t + 61), 1)
        self.assertIn("ALERT DEV", self.tr.telegram_sent[-1]["text"])
        self.assertIn("NFA&DYOR", self.tr.telegram_sent[-1]["text"])

    def test_process_dev_isolates_errors_and_skips_without_state(self):
        self.assertEqual(process_dev(self.app, now=self.tok["last_scan"] + 10), (0, 0))
        self.app.cfg.update({"etherscan": {"api_key": ""}}, save=False)   # tanpa key -> klien melempar, tetap tertangkap
        made, errs = process_dev(self.app, now=self.tok["last_scan"] + 10)
        self.assertEqual((made, errs), (0, 1))

    def test_creation_not_found_means_no_dev_but_scan_ok(self):
        app, tr = make_app()
        meta = load("meta.json")
        svc.add_token(app, 8453, meta["KCNG"])
        process_tokens(app)
        self.assertEqual(app.db.one("SELECT status FROM tokens")["status"], "done")
        self.assertIsNone(app.db.one("SELECT * FROM token_dev"))


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.app, self.tr = make_app(TG)
        self.app.cfg.update({"etherscan": {"chain_ids": [CH]}}, save=False)
        self.dev = "0x" + "d" * 40
        self.app.db.exec("INSERT INTO dev_watch(address,label,added_at) VALUES(?,?,?)", (self.dev, "dev bagus", 1))
        self.old = {"hash": "0xold", "timeStamp": "1000", "from": self.dev, "to": "", "contractAddress": "0x" + "1" * 40, "isError": "0", "value": "0"}
        self.tr.extra_txs[self.dev] = [self.old]

    def test_baseline_then_new_deploy_alerts_once_and_autoscans(self):
        self.assertEqual(process_dev_watch(self.app, now=2000), 0)        # riwayat lama = baseline, tanpa alert
        self.assertEqual(self.app.db.list_signals(), [s for s in self.app.db.list_signals() if s["source"] == "dev_deploy_seed"])
        new_c = "0x" + "2" * 40
        self.tr.extra_txs[self.dev].append({**self.old, "hash": "0xnew", "timeStamp": "3000", "contractAddress": new_c})
        self.tr.extra_txs[self.dev].append({"hash": "0xpay", "timeStamp": "3100", "from": self.dev, "to": "0x" + "5" * 40,
                                            "contractAddress": "", "isError": "0", "value": "1"})   # transfer biasa: diabaikan
        self.assertEqual(process_dev_watch(self.app, now=3200), 1)
        tok = self.app.db.one("SELECT * FROM tokens WHERE contract=?", (new_c,))
        self.assertIsNotNone(tok)                                         # otomatis masuk antrean pemindaian
        self.assertEqual(tok["status"], "pending")
        sig = [s for s in self.app.db.list_signals() if s["source"] == "dev_deploy"]
        self.assertEqual(len(sig), 1)
        self.assertIn("dev bagus", sig[0]["title"])
        self.assertEqual(process_dev_watch(self.app, now=3300), 0)        # tidak dobel
        self.assertEqual(process_alerts(self.app, now=3301), 1)           # sinyal ikut ke Telegram

    def test_failed_autotoken_is_retried(self):
        process_dev_watch(self.app, now=2000)
        new_c = "0x" + "2" * 40
        self.tr.extra_txs[self.dev].append({**self.old, "hash": "0xnew", "timeStamp": "3000", "contractAddress": new_c})
        process_dev_watch(self.app, now=3200)
        self.app.db.exec("UPDATE tokens SET status='error', last_scan=?, added_at=? WHERE contract=?", (3200, 3200, new_c))
        process_dev_watch(self.app, now=3250)                             # < 120 dtk: belum diulang
        self.assertEqual(self.app.db.one("SELECT status FROM tokens WHERE contract=?", (new_c,))["status"], "error")
        process_dev_watch(self.app, now=3400)
        self.assertEqual(self.app.db.one("SELECT status FROM tokens WHERE contract=?", (new_c,))["status"], "pending")


if __name__ == "__main__":
    unittest.main()
