import unittest

from tests.helpers import make_app, load
from sonar.analysis.github_extract import extract_from_files, extract_from_patch, extract_from_title
from sonar.clients.etherscan import EtherscanClient, EtherscanError
from sonar.net import Http
from sonar.workers.github import process_github, process_mm


class ExtractTests(unittest.TestCase):
    def test_commit_patch(self):
        files = load("gh_commit_a1b2c3d.json")["files"]
        found = extract_from_files(files, ["modules/statics/src/"])
        self.assertEqual([f["ticker"] for f in found], ["KCNG", "ZMOON"])
        k, z = found
        self.assertEqual((k["chain"], z["chain"]), (8453, 137))
        self.assertEqual(k["decimals"], 18)
        self.assertEqual(k["name"], "Kucing Radar Token")
        self.assertTrue(k["contract"].startswith("0x") and len(k["contract"]) == 42)

    def test_path_filter_excludes_tests_dir(self):
        files = load("gh_commit_a1b2c3d.json")["files"]
        self.assertEqual(extract_from_files(files, ["modules/other/"]), [])

    def test_removed_lines_and_testnet_ignored(self):
        patch = ("-  erc20('e7a2b6c8-1f4d-4d36-9a3b-1c6f8e2d5a10', 'old', 'Old', 6, '0x" + "a" * 40 + "', X),\n"
                 "+  terc20('e7a2b6c8-1f4d-4d36-9a3b-1c6f8e2d5a11', 'tnew', 'Test New', 6, '0x" + "b" * 40 + "', X),\n")
        self.assertEqual(extract_from_patch(patch), [])

    def test_title_fallback(self):
        self.assertEqual(extract_from_title("feat(statics): add ABC token")["ticker"], "ABC")
        self.assertIsNone(extract_from_title("chore: bump deps"))
        self.assertEqual(extract_from_title("feat: add ABC token")["confidence"], "rendah")


class GithubWorkerTests(unittest.TestCase):
    def setUp(self):
        self.app, self.tr = make_app({"github": {"lookback_days": 36500}})

    def test_signals_emitted_and_deduped(self):
        process_github(self.app)
        sigs = {s["ticker"]: s for s in self.app.db.list_signals()}
        self.assertEqual(set(sigs), {"KCNG", "ZMOON", "NEWT"})
        self.assertEqual(sigs["KCNG"]["source"], "github_commit")
        self.assertEqual(sigs["NEWT"]["source"], "github_pr")
        self.assertEqual(sigs["KCNG"]["confidence"], "tinggi")
        events = self.app.db.recent_events(kind="SIGNAL")
        self.assertEqual(len(events), 3)
        process_github(self.app)  # kedua kali: tidak ada duplikat
        self.assertEqual(len(self.app.db.list_signals()), 3)
        self.assertEqual(len(self.app.db.recent_events(kind="SIGNAL")), 3)

    def test_first_run_ignores_old_items(self):
        self.app.cfg.update({"github": {"lookback_days": 0}}, save=False)
        process_github(self.app)
        self.assertEqual(self.app.db.list_signals(), [])

    def test_etag_conditional_request(self):
        from sonar.clients.github import GitHubClient
        hdrs = []

        def tr(method, url, headers, body, timeout):
            hdrs.append(headers.get("If-None-Match"))
            if headers.get("If-None-Match") == '"abc"':
                return 304, {}, b""
            return 200, {"etag": '"abc"'}, b'[{"sha": "1"}]'
        gh = GitHubClient("", http=Http(transport=tr))
        self.assertEqual(gh.list_commits("o/r"), [{"sha": "1"}])
        self.assertEqual(gh.list_commits("o/r"), [{"sha": "1"}])  # 304 -> pakai cache
        self.assertEqual(hdrs, [None, '"abc"'])


class EtherscanTests(unittest.TestCase):
    def test_no_key(self):
        with self.assertRaises(EtherscanError):
            EtherscanClient("").token_transfers(1, contract="0x" + "1" * 40)

    def test_no_transactions_is_empty(self):
        tr = lambda *a: (200, {}, b'{"status":"0","message":"No transactions found","result":[]}')
        es = EtherscanClient("K", http=Http(transport=tr))
        self.assertEqual(es.token_transfers(1, address="0x" + "1" * 40), [])

    def test_rate_limit_retried_then_ok(self):
        seq = [b'{"status":"0","message":"NOTOK","result":"Max rate limit reached"}', b'{"status":"1","message":"OK","result":"42"}']
        es = EtherscanClient("K", http=Http(transport=lambda *a: (200, {}, seq.pop(0))), sleep=lambda s: None)
        self.assertEqual(es.token_supply(1, "0x" + "1" * 40), 42)

    def test_error_message_surfaces(self):
        tr = lambda *a: (200, {}, b'{"status":"0","message":"NOTOK","result":"Invalid API Key"}')
        with self.assertRaises(EtherscanError) as cm:
            EtherscanClient("K", http=Http(transport=tr)).tx_list(1, "0x" + "1" * 40)
        self.assertIn("Invalid API Key", str(cm.exception))

    def test_request_shape(self):
        seen = []
        tr = lambda m, url, *a: (seen.append(url) or (200, {}, b'{"status":"1","message":"OK","result":[]}'))
        EtherscanClient("K", http=Http(transport=tr)).token_transfers(8453, contract="0xabc", sort="asc", offset=1000)
        u = seen[0]
        for part in ("chainid=8453", "module=account", "action=tokentx", "contractaddress=0xabc", "sort=asc", "apikey=K"):
            self.assertIn(part, u)
        self.assertTrue(u.startswith("https://api.etherscan.io/v2/api?"))


class MMTests(unittest.TestCase):
    def test_baseline_then_new_token_signal(self):
        meta = load("meta.json")
        app, tr = make_app({"mm_wallets": [{"address": meta["MM"], "label": "MM-1"}], "etherscan": {"api_key": "K", "chain_ids": [8453]}})
        tr.mm_full = False
        self.assertEqual(process_mm(app), 0)  # baseline: token lama dicatat, tanpa sinyal
        self.assertEqual(app.db.list_signals(), [])
        tr.mm_full = True
        self.assertEqual(process_mm(app), 1)
        s = app.db.list_signals()[0]
        self.assertEqual((s["source"], s["ticker"], s["chain"]), ("mm_wallet", "NEWT", "8453"))
        self.assertEqual(process_mm(app), 0)  # tidak diulang


if __name__ == "__main__":
    unittest.main()
