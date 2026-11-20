import json
import unittest
import urllib.error
import urllib.request

from sonar import logos
from sonar.app import App
from sonar.clients.geckoterminal import GeckoTerminalClient
from sonar.config import Config
from sonar.db import DB
from sonar.fixtures import FixtureTransport
from sonar.web.server import serve
from sonar.workers.memes import process_memes
from tests.helpers import make_app

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle cx="5" cy="5" r="4"/></svg>'
MINT_A = "A" * 44
MINT_B = "B" * 44                                         # token tiruan dengan simbol yang sama
GT = "https://assets.geckoterminal.com/"


def pool(db, token, image, chain=101, symbol="BTC"):
    db.exec("""INSERT OR REPLACE INTO meme_pools(chain_id, token, network, pool, symbol, name, quote, dex, created_ts, first_seen, last_seen,
               price, fdv, liquidity, vol24, buys_h1, sells_h1, buyers_h1, sellers_h1, chg_h1, image)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (chain, token, "solana", "pool" + token[:5], symbol, symbol, "SOL", "dex", 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, image))


class SniffTests(unittest.TestCase):
    def test_accepts_real_images_and_rejects_everything_else(self):
        self.assertEqual(logos.sniff(PNG), "image/png")
        self.assertEqual(logos.sniff(b"\xff\xd8\xff\xe0" + b"0" * 20), "image/jpeg")
        self.assertEqual(logos.sniff(b"GIF89a" + b"0" * 20), "image/gif")
        self.assertEqual(logos.sniff(b"RIFF\x00\x00\x00\x00WEBPVP8 "), "image/webp")
        self.assertEqual(logos.sniff(SVG), "image/svg+xml")
        self.assertEqual(logos.sniff(b'<?xml version="1.0"?>' + SVG), "image/svg+xml")
        for bad in (b"<html>spa fallback</html>", b"", b"random bytes here", b"<svg><script>alert(1)</script></svg>",
                    b'<svg onload="x()"></svg>', b'<svg><a href="javascript:x()"/></svg>', b"<svg><foreignObject/></svg>"):
            self.assertIsNone(logos.sniff(bad), bad)

    def test_only_two_https_hosts_without_tricks(self):
        self.assertTrue(logos.host_ok(GT + "abc"))
        self.assertTrue(logos.host_ok("https://app.hyperliquid.xyz/coins/BTC.svg"))
        for bad in ("http://assets.geckoterminal.com/a", "https://evil.example/a.png", "https://assets.geckoterminal.com.evil.example/a",
                    "https://user@assets.geckoterminal.com/a", "https://assets.geckoterminal.com:8443/a", "https://127.0.0.1/a", "", None):
            self.assertFalse(logos.host_ok(bad), bad)

    def test_keys_are_by_contract_not_symbol_and_validated(self):
        self.assertEqual(logos.key_for("hl", coin="BTC")[0], "hl:BTC")
        for bad in ("xyz:AAPL", "../x", "", "A" * 40):
            self.assertIsNone(logos.key_for("hl", coin=bad)[0])
        self.assertEqual(logos.key_for("tok", chain="solana", contract=MINT_A), (f"tok:solana:{MINT_A}", 101))
        self.assertEqual(logos.key_for("tok", chain="8453", contract="0x" + "AB" * 20), ("tok:8453:0x" + "ab" * 20, 8453))
        for args in (("tok", "", "solana", "0xabc"), ("tok", "", "solana", "short"), ("tok", "", "abc", "0x" + "a" * 40), ("nope", "BTC", "", "")):
            self.assertIsNone(logos.key_for(args[0], args[1], args[2], args[3])[0])


class FetchTests(unittest.TestCase):
    def test_hyperliquid_icon_cached_and_html_fallback_is_negative_cached(self):
        app, tr = make_app()
        tr.logo_files["https://app.hyperliquid.xyz/coins/BTC.svg"] = (SVG, "image/svg+xml")
        self.assertEqual(logos.get_logo(app, "hl", coin="BTC", now=1000), ("image/svg+xml", SVG))
        n = len(tr.logo_calls)
        self.assertEqual(logos.get_logo(app, "hl", coin="BTC", now=2000)[0], "image/svg+xml")
        self.assertEqual(len(tr.logo_calls), n)                                    # dari cache
        self.assertIsNone(logos.get_logo(app, "hl", coin="kPEPE", now=1000))       # HL mengembalikan HTML -> bukan gambar
        n = len(tr.logo_calls)
        self.assertIsNone(logos.get_logo(app, "hl", coin="kPEPE", now=1000 + 3600))
        self.assertEqual(len(tr.logo_calls), n)                                    # cache negatif 1 hari
        logos.get_logo(app, "hl", coin="kPEPE", now=1000 + 2 * 86400)
        self.assertEqual(len(tr.logo_calls), n + 1)                                # kedaluwarsa -> coba lagi

    def test_token_logo_per_contract_impostor_gets_none_or_its_own(self):
        app, tr = make_app()
        pool(app.db, MINT_A, GT + "real")
        pool(app.db, MINT_B, None)                                                 # tiruan: simbol sama, tanpa gambar di sumber
        tr.logo_files[GT + "real"] = (PNG, "image/png")
        self.assertEqual(logos.get_logo(app, "tok", chain="solana", contract=MINT_A)[0], "image/png")
        self.assertIsNone(logos.get_logo(app, "tok", chain="solana", contract=MINT_B))      # TIDAK meminjam logo token asli berdasarkan simbol
        self.assertEqual(tr.logo_calls, [GT + "real"])

    def test_untrusted_hosts_oversize_and_non_images_are_refused(self):
        app, tr = make_app()
        pool(app.db, MINT_A, "https://evil.example/pixel.png")
        self.assertIsNone(logos.get_logo(app, "tok", chain="solana", contract=MINT_A))
        self.assertEqual(tr.logo_calls, [])                                        # host tidak diizinkan: tidak pernah dihubungi
        pool(app.db, MINT_B, GT + "big")
        tr.logo_files[GT + "big"] = (PNG + b"0" * 400_000, "image/png")
        self.assertIsNone(logos.get_logo(app, "tok", chain="solana", contract=MINT_B))
        pool(app.db, "C" * 44, GT + "fake")
        tr.logo_files[GT + "fake"] = (b"<html>not an image</html>", "image/png")  # header berbohong
        self.assertIsNone(logos.get_logo(app, "tok", chain="solana", contract="C" * 44))

    def test_lazy_lookup_is_rate_limited(self):
        app, tr = make_app()
        calls = []
        app.geckoterminal = lambda: type("G", (), {"token_info": staticmethod(lambda n, a: calls.append(a) or {"image": None})})()
        for i in range(12):
            logos.get_logo(app, "tok", chain="solana", contract=chr(ord("D") + i % 20) * 43 + str(i % 9 + 1), now=500)
        self.assertEqual(len(calls), logos.LAZY_PER_MIN)


class IngestTests(unittest.TestCase):
    def test_parse_pools_and_worker_keep_the_image_url(self):
        data = {"data": [{"id": "solana_P", "attributes": {"address": "P" * 44, "name": "DEBT / SOL", "pool_created_at": "2026-01-01T00:00:00Z", "reserve_in_usd": "5000"},
                          "relationships": {"base_token": {"data": {"id": "solana_" + MINT_A}}, "dex": {"data": {"id": "d"}}}}],
                "included": [{"id": "solana_" + MINT_A, "type": "token", "attributes": {"address": MINT_A, "symbol": "DEBT", "name": "Debtcoin", "image_url": GT + "real"}}]}
        self.assertEqual(GeckoTerminalClient.parse_pools(data, "solana")[0]["image"], GT + "real")
        data["included"][0]["attributes"]["image_url"] = None
        self.assertIsNone(GeckoTerminalClient.parse_pools(data, "solana")[0]["image"])
        app, tr = make_app({"memes": {"networks": ["solana"], "min_liquidity_usd": 1}})
        data["included"][0]["attributes"]["image_url"] = GT + "real"
        tr.gt_override["solana"] = data
        process_memes(app, now=1000)
        self.assertEqual(app.db.one("SELECT image FROM meme_pools WHERE token=?", (MINT_A,))["image"], GT + "real")
        data["included"][0]["attributes"]["image_url"] = None                      # putaran berikut tanpa gambar: gambar lama dipertahankan
        process_memes(app, now=1100)
        self.assertEqual(app.db.one("SELECT image FROM meme_pools WHERE token=?", (MINT_A,))["image"], GT + "real")


class LogoApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tr = FixtureTransport()
        cls.tr.logo_files["https://app.hyperliquid.xyz/coins/ETH.svg"] = (SVG, "image/svg+xml")
        cls.app = App(Config(data={}), DB(":memory:"), transport=cls.tr)
        cls.httpd = serve(cls.app, "127.0.0.1", 0, block=False)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def get(self, path):
        try:
            with urllib.request.urlopen(self.base + path) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def test_serves_image_with_safe_headers_and_404_otherwise(self):
        code, h, body = self.get("/api/logo?kind=hl&coin=ETH")
        self.assertEqual((code, h["Content-Type"], body), (200, "image/svg+xml", SVG))
        self.assertIn("max-age", h["Cache-Control"])
        self.assertIn("sandbox", h["Content-Security-Policy"])
        self.assertEqual(h["X-Content-Type-Options"], "nosniff")
        self.assertEqual(self.get("/api/logo?kind=hl&coin=kPEPE")[0], 404)
        self.assertEqual(self.get("/api/logo?kind=hl&coin=..%2Fetc")[0], 404)
        self.assertEqual(self.get("/api/logo?kind=tok&chain=solana&contract=short")[0], 404)
        self.assertEqual(self.get("/api/logo")[0], 404)


if __name__ == "__main__":
    unittest.main()
