import unittest

from tests.helpers import make_app
from sonar.clients.etherscan import EtherscanClient, EtherscanError
from sonar.clients.solana import RpcPool, SolanaError, SolanaRateLimit
from sonar.config import Config, MASK, mask_item
from sonar.fixtures import SOL_MINT, load
from sonar.net import Http

A, B, C = "https://rpc-a.test/KEYA", "https://rpc-b.test/v2/KEYB", "https://rpc-c.test/?api-key=KEYC"
HOSTS = {"rpc-a.test", "rpc-b.test", "rpc-c.test"}


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def pool(urls=(A, B, C), strategy="failover"):
    app, tr = make_app()
    tr.sol_hosts = set(HOSTS)
    clk = Clock()
    p = RpcPool(list(urls), http=Http(transport=tr, retries=0, sleep=lambda s: None), strategy=strategy, min_interval=0.0,
                sleep=lambda s: None, clock=clk)
    return p, tr, clk


def mint(p):
    return p.call("getAccountInfo", [SOL_MINT, {"encoding": "jsonParsed"}])


class PoolFailoverTests(unittest.TestCase):
    def test_priority_order_and_failover_on_http_429(self):
        p, tr, clk = pool()
        mint(p)
        self.assertEqual(tr.sol_hits, ["rpc-a.test"])                              # sehat: selalu endpoint prioritas pertama
        tr.sol_hits.clear()
        tr.sol_fail["rpc-a.test"] = ("http", 429)
        self.assertIsNotNone(mint(p))
        self.assertEqual(tr.sol_hits, ["rpc-a.test", "rpc-b.test"])                # A kena batas -> langsung pindah ke B pada panggilan yang sama
        st = {s["host"]: s for s in p.status()}
        self.assertFalse(st["rpc-a.test"]["ok"])
        self.assertGreater(st["rpc-a.test"]["cooldown_s"], 0)
        tr.sol_hits.clear()
        mint(p)
        self.assertEqual(tr.sol_hits, ["rpc-b.test"])                              # A sedang cooldown: dilewati tanpa membuang waktu

    def test_cooldown_expires_and_endpoint_recovers(self):
        p, tr, clk = pool()
        tr.sol_fail["rpc-a.test"] = ("http", 429)
        mint(p)
        del tr.sol_fail["rpc-a.test"]
        tr.sol_hits.clear()
        clk.t += 10
        mint(p)
        self.assertEqual(tr.sol_hits, ["rpc-b.test"])                              # belum lewat 30 dtk
        tr.sol_hits.clear()
        clk.t += 40
        mint(p)
        self.assertEqual(tr.sol_hits, ["rpc-a.test"])                              # sudah pulih: kembali ke prioritas utama
        self.assertEqual(p.status()[0]["fails"], 0)

    def test_cooldown_doubles_on_repeated_failure_and_caps(self):
        p, tr, clk = pool([A, B])
        tr.sol_fail["rpc-a.test"] = ("http", 429)
        for _ in range(10):
            clk.t += 1000                                                          # selalu lewat cooldown lalu gagal lagi
            mint(p)
        self.assertLessEqual(p.status()[0]["cooldown_s"], 600)
        self.assertGreaterEqual(p.status()[0]["fails"], 10)

    def test_json_level_rate_codes_and_quicknode_code(self):
        p, tr, clk = pool([A, B])
        tr.sol_fail["rpc-a.test"] = ("json", -32007, "request limit reached")      # kode QuickNode
        mint(p)
        self.assertEqual(tr.sol_hits[-1], "rpc-b.test")
        p2, tr2, _ = pool([A, B])
        tr2.sol_fail["rpc-a.test"] = ("json", 429, "exceeded compute units")      # kode Alchemy/Helius
        mint(p2)
        self.assertEqual(tr2.sol_hits[-1], "rpc-b.test")

    def test_all_rate_limited_raises_rate_limit_and_mixed_raises_generic(self):
        p, tr, _ = pool([A, B])
        tr.sol_fail = {"rpc-a.test": ("http", 429), "rpc-b.test": ("http", 429)}
        with self.assertRaises(SolanaRateLimit):
            mint(p)
        p2, tr2, _ = pool([A, B])
        tr2.sol_fail = {"rpc-a.test": ("http", 429), "rpc-b.test": ("http", 503)}
        with self.assertRaises(SolanaError) as cm:
            mint(p2)
        self.assertNotIsInstance(cm.exception, SolanaRateLimit)

    def test_all_cooling_still_tries_soonest_to_recover(self):
        p, tr, clk = pool([A, B])
        tr.sol_fail = {"rpc-a.test": ("http", 429), "rpc-b.test": ("http", 429)}
        with self.assertRaises(SolanaRateLimit):
            mint(p)
        tr.sol_fail.clear()
        tr.sol_hits.clear()
        self.assertIsNotNone(mint(p))                                              # semua cooldown, tetap dicoba (tidak macet)
        self.assertEqual(len(tr.sol_hits), 1)

    def test_request_errors_do_not_failover_or_penalize(self):
        p, tr, _ = pool([A, B])
        tr.sol_fail["rpc-a.test"] = ("json", -32602, "Invalid param: not a base58 string")
        with self.assertRaises(SolanaError):
            mint(p)
        self.assertEqual(tr.sol_hits, ["rpc-a.test"])                              # salah parameter: bukan salah endpoint
        self.assertTrue(p.status()[0]["ok"])

    def test_method_unavailable_on_plan_tries_next_without_cooldown(self):
        p, tr, _ = pool([A, B])
        tr.sol_fail["rpc-a.test"] = ("json", -32010, "Method not available on your plan, please upgrade")
        mint(p)
        self.assertEqual(tr.sol_hits, ["rpc-a.test", "rpc-b.test"])
        self.assertTrue(p.status()[0]["ok"])                                       # A tetap sehat untuk metode lain

    def test_bad_key_gets_long_cooldown(self):
        p, tr, _ = pool([A, B])
        tr.sol_fail["rpc-a.test"] = ("http", 401)
        mint(p)
        st = p.status()[0]
        self.assertGreaterEqual(st["cooldown_s"], 290)
        self.assertIn("401", st["last_error"])

    def test_garbage_response_fails_over(self):
        p, tr, _ = pool([A, B])
        tr.sol_fail["rpc-a.test"] = ("body", "<html>bad gateway</html>")
        self.assertIsNotNone(mint(p))
        self.assertEqual(tr.sol_hits[-1], "rpc-b.test")

    def test_round_robin_spreads_load(self):
        p, tr, _ = pool(strategy="round_robin")
        for _ in range(6):
            mint(p)
        self.assertEqual({h: tr.sol_hits.count(h) for h in HOSTS}, {"rpc-a.test": 2, "rpc-b.test": 2, "rpc-c.test": 2})

    def test_round_robin_skips_cooling_endpoint(self):
        p, tr, _ = pool(strategy="round_robin")
        tr.sol_fail["rpc-b.test"] = ("http", 429)
        mint(p)
        mint(p)
        tr.sol_hits.clear()
        for _ in range(4):
            mint(p)
        self.assertNotIn("rpc-b.test", tr.sol_hits)

    def test_reconfigure_keeps_health_of_same_url_and_dedupes(self):
        p, tr, clk = pool([A, B])
        tr.sol_fail["rpc-a.test"] = ("http", 429)
        mint(p)
        p.configure([B, A, A, "  ", C])
        self.assertEqual(p.urls, [B, A, C])
        self.assertFalse([s for s in p.status() if s["host"] == "rpc-a.test"][0]["ok"])   # kesehatan A tidak direset
        p.configure([C])
        self.assertEqual([s["host"] for s in p.status()], ["rpc-c.test"])

    def test_status_never_leaks_url_secrets(self):
        p, _, _ = pool()
        text = str(p.status())
        for secret in ("KEYA", "KEYB", "KEYC"):
            self.assertNotIn(secret, text)

    def test_http_error_messages_do_not_leak_url_secrets(self):
        p, tr, _ = pool([A, B])
        tr.sol_fail = {"rpc-a.test": ("http", 503), "rpc-b.test": ("http", 502)}
        with self.assertRaises(SolanaError) as cm:
            mint(p)
        self.assertNotIn("KEYA", str(cm.exception))
        self.assertNotIn("KEYB", str(cm.exception))
        self.assertNotIn("KEYA", str(p.status()))
        self.assertIn("rpc-a.test", str(cm.exception))

    def test_incomplete_provider_urls_get_a_hint(self):
        qn_bad, qn_ok = "https://abc.solana-mainnet.quiknode.pro", "https://abc.solana-mainnet.quiknode.pro/TOKEN123/"
        self.assertIn("token path", RpcPool.hint(qn_bad))
        self.assertIsNone(RpcPool.hint(qn_ok))
        self.assertIn("api-key", RpcPool.hint("https://mainnet.helius-rpc.com/"))
        self.assertIsNone(RpcPool.hint("https://mainnet.helius-rpc.com/?api-key=K"))
        self.assertIn("/v2/", RpcPool.hint("https://solana-mainnet.g.alchemy.com"))
        self.assertIsNone(RpcPool.hint("https://solana-mainnet.g.alchemy.com/v2/KEY"))
        self.assertIsNone(RpcPool.hint("https://api.mainnet-beta.solana.com"))
        p = RpcPool([qn_bad, qn_ok], http=Http(retries=0), min_interval=0.0)
        st = {s["host"] + str(i): s for i, s in enumerate(p.status())}
        self.assertTrue(st["abc.solana-mainnet.quiknode.pro0"]["hint"])
        self.assertIsNone(st["abc.solana-mainnet.quiknode.pro1"]["hint"])

    def test_no_endpoints_is_a_clear_error(self):
        p, _, _ = pool([])
        with self.assertRaises(SolanaError):
            mint(p)


class AppWiringTests(unittest.TestCase):
    def test_effective_urls_private_first_public_last_deduped(self):
        app, _ = make_app()
        app.cfg.update({"solana": {"rpc_urls": [A, B, A], "rpc_url": "https://api.mainnet-beta.solana.com"}}, save=False)
        self.assertEqual(app.solana_urls(), [A, B, "https://api.mainnet-beta.solana.com"])
        app.cfg.update({"solana": {"rpc_urls": []}}, save=False)
        self.assertEqual(app.solana_urls(), ["https://api.mainnet-beta.solana.com"])

    def test_app_failover_end_to_end_and_status_endpoint_data(self):
        app, tr = make_app()
        tr.sol_hosts = set(HOSTS)
        app.cfg.update({"solana": {"rpc_urls": [A, B], "rpc_url": C}}, save=False)
        tr.sol_fail["rpc-a.test"] = ("http", 429)
        self.assertIsNotNone(app.solana().mint_info(SOL_MINT))
        st = {s["host"]: s for s in app.solana_status()}
        self.assertFalse(st["rpc-a.test"]["ok"])
        self.assertTrue(st["rpc-b.test"]["ok"])
        self.assertEqual(set(st), HOSTS)
        # pool dipakai bersama: panggilan klien baru tidak mengulang endpoint yang sedang cooldown
        tr.sol_hits.clear()
        app.solana().mint_info(SOL_MINT)
        self.assertEqual(tr.sol_hits, ["rpc-b.test"])


class SecretListTests(unittest.TestCase):
    def test_mask_item_hides_path_and_query(self):
        self.assertEqual(mask_item("https://mainnet.helius-rpc.com/?api-key=SECRET"), "https://mainnet.helius-rpc.com/" + MASK)
        self.assertEqual(mask_item("https://x.quiknode.pro/TOKEN123/"), "https://x.quiknode.pro/" + MASK)
        self.assertEqual(mask_item("ABCD1234SECRETKEY"), "ABCD" + MASK)
        self.assertNotIn("SECRET", str(mask_item("https://h/?api-key=SECRET")))

    def test_public_masks_and_update_restores_masked_entries(self):
        c = Config(data={"solana": {"rpc_urls": [A, B]}, "etherscan": {"api_keys": ["ABCDKEY1", "WXYZKEY2"]}})
        pub = c.public()
        self.assertEqual(pub["solana"]["rpc_urls"], [mask_item(A), mask_item(B)])
        self.assertNotIn("KEYA", str(pub))
        self.assertNotIn("KEY2", str(pub["etherscan"]))
        # UI mengirim balik daftar: entri bertopeng tetap, entri baru ditambah, entri lama bisa dihapus
        c.update({"solana": {"rpc_urls": [mask_item(B), C, "  "]}, "etherscan": {"api_keys": [mask_item("WXYZKEY2"), "NEWKEY99"]}}, save=False)
        self.assertEqual(c.get("solana.rpc_urls"), [B, C])
        self.assertEqual(c.get("etherscan.api_keys"), ["WXYZKEY2", "NEWKEY99"])
        c.update({"solana": {"rpc_urls": []}}, save=False)
        self.assertEqual(c.get("solana.rpc_urls"), [])


class EtherscanRotationTests(unittest.TestCase):
    def setUp(self):
        self.app, self.tr = make_app({"etherscan": {"api_key": "KEY1", "api_keys": ["KEY2", "KEY3", "KEY1"]}})
        self.meta = load("meta.json")

    def supply(self):
        return self.app.etherscan().token_supply(8453, self.meta["KCNG"])

    def test_keys_deduped_and_load_spread_round_robin(self):
        self.assertEqual(self.app.etherscan_keys(), ["KEY1", "KEY2", "KEY3"])
        for _ in range(6):
            self.supply()
        self.assertEqual({k: self.tr.es_keys_seen.count(k) for k in ("KEY1", "KEY2", "KEY3")}, {"KEY1": 2, "KEY2": 2, "KEY3": 2})

    def test_rate_limited_key_is_skipped_within_same_call(self):
        self.tr.es_limited = {"KEY1", "KEY2"}
        for _ in range(3):                                                         # tiap key yang terbatasi ditemukan sekali, pemanggil tak pernah melihat kegagalan
            self.assertGreater(self.supply(), 0)
        self.tr.es_keys_seen.clear()
        for _ in range(4):
            self.supply()
        self.assertEqual(set(self.tr.es_keys_seen), {"KEY3"})                      # KEY1/KEY2 sedang cooldown: tidak dipakai lagi
        st = {s["key"]: s for s in self.app.etherscan_status()}
        self.assertFalse(st["…KEY1"]["ok"])
        self.assertTrue(st["…KEY3"]["ok"])

    def test_all_keys_limited_gives_clear_error_not_hang(self):
        self.tr.es_limited = {"KEY1", "KEY2", "KEY3"}
        with self.assertRaises(EtherscanError) as cm:
            self.supply()
        self.assertIn("rate limit", str(cm.exception).lower())

    def test_invalid_key_is_skipped_and_all_invalid_raises(self):
        self.tr.es_invalid = {"KEY1"}
        self.assertGreater(self.supply(), 0)
        self.tr.es_invalid = {"KEY1", "KEY2", "KEY3"}
        app2, tr2 = make_app({"etherscan": {"api_key": "KEY1", "api_keys": ["KEY2"]}})
        tr2.es_invalid = {"KEY1", "KEY2"}
        with self.assertRaises(EtherscanError) as cm:
            app2.etherscan().token_supply(8453, self.meta["KCNG"])
        self.assertIn("Invalid API Key", str(cm.exception))

    def test_single_key_behaves_as_before_and_missing_key_errors(self):
        app, tr = make_app({"etherscan": {"api_key": "ONLY"}})
        self.assertGreater(app.etherscan().token_supply(8453, self.meta["KCNG"]), 0)
        app2, _ = make_app({"etherscan": {"api_key": ""}})
        with self.assertRaises(EtherscanError):
            app2.etherscan().token_supply(8453, self.meta["KCNG"])
        self.assertTrue(isinstance(EtherscanClient("k").keys, list))

    def test_throttle_scales_with_number_of_keys(self):
        app = make_app({"etherscan": {"api_key": "K1", "api_keys": ["K2", "K3", "K4", "K5"], "min_interval": 0.5}})[0]
        app.transport = None                                                       # tampilkan perilaku produksi (jeda tidak nol)
        app.etherscan()
        self.assertAlmostEqual(app._es_http.min_interval, 0.1)                     # 0.5 dtk / 5 key

    def test_is_contract_also_rotates(self):
        self.tr.es_limited = {"KEY1"}
        self.assertFalse(self.app.etherscan().is_contract(8453, "0x" + "1" * 40))
        self.assertNotEqual(self.tr.es_keys_seen[-1], "KEY1")                      # permintaan akhirnya dilayani key lain
        self.assertFalse([x for x in self.app.etherscan_status() if x["key"] == "…KEY1"][0]["ok"])


if __name__ == "__main__":
    unittest.main()
