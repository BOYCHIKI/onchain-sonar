import json
import unittest

from tests.helpers import make_app
from sonar import fmt
from sonar.config import Config, MASK
from sonar.net import Http, HttpError


class ConfigTests(unittest.TestCase):
    def test_defaults_and_merge(self):
        c = Config(data={"hyperliquid": {"week_pnl_min": 5}})
        self.assertEqual(c.get("hyperliquid.week_pnl_min"), 5)
        self.assertEqual(c.get("hyperliquid.poll_seconds"), 60)
        self.assertEqual(c.get("idr_rate"), 18254)

    def test_update_coerces_and_ignores_unknown(self):
        c = Config(data={})
        c.update({"idr_rate": "16000", "bogus": 1, "telegram": {"kirim_sinyal": "false", "max_per_minute": "5"}}, save=False)
        self.assertEqual(c.get("idr_rate"), 16000)
        self.assertIs(c.get("telegram.kirim_sinyal"), False)
        self.assertEqual(c.get("telegram.max_per_minute"), 5)
        self.assertIsNone(c.get("bogus"))

    def test_secrets_masked_and_preserved(self):
        c = Config(data={"telegram": {"bot_token": "123:ABC"}})
        pub = c.public()
        self.assertEqual(pub["telegram"]["bot_token"], MASK)
        self.assertTrue(pub["telegram"]["configured"])
        c.update(pub, save=False)  # kirim balik nilai bertopeng -> tidak menimpa
        self.assertEqual(c.get("telegram.bot_token"), "123:ABC")


class NetTests(unittest.TestCase):
    def test_retry_then_success(self):
        seq = [(500, {}, b"x"), (429, {"retry-after": "2"}, b"x"), (200, {}, b'{"a":1}')]
        sleeps = []
        h = Http(transport=lambda *a: seq.pop(0), sleep=sleeps.append, backoff=1)
        self.assertEqual(h.get("http://x/y").data, {"a": 1})
        self.assertEqual(len(sleeps), 2)
        self.assertIn(2, sleeps)

    def test_non_retryable_raises(self):
        h = Http(transport=lambda *a: (404, {}, b"no"), sleep=lambda s: None)
        with self.assertRaises(HttpError) as cm:
            h.get("http://x/y?apikey=SECRET")
        self.assertNotIn("SECRET", str(cm.exception))

    def test_gives_up_after_retries(self):
        n = []
        h = Http(transport=lambda *a: (n.append(1) or (503, {}, b"")), sleep=lambda s: None, retries=2)
        with self.assertRaises(HttpError):
            h.get("http://x")
        self.assertEqual(len(n), 3)

    def test_304_passthrough(self):
        h = Http(transport=lambda *a: (304, {}, b""), sleep=lambda s: None)
        self.assertEqual(h.get("http://x").status, 304)


class FmtTests(unittest.TestCase):
    def test_usd_idr(self):
        self.assertEqual(fmt.usd(1_234_567), "$1.23M")
        self.assertEqual(fmt.usd(-50_000), "-$50.00K")
        self.assertEqual(fmt.idr(1_000_000, 18254), "Rp 18,3 M")
        self.assertEqual(fmt.idr(1, 18254), "Rp 18,3 rb")
        self.assertEqual(fmt.idr(0.01, 18254), "Rp 183")

    def test_duration(self):
        self.assertEqual(fmt.duration_id(35), "35 dtk")
        self.assertEqual(fmt.duration_id(125), "2 mnt 5 dtk")
        self.assertEqual(fmt.duration_id(7200), "2 jam")
        self.assertEqual(fmt.duration_id(90000), "1 hari 1 jam")


class DbTests(unittest.TestCase):
    def test_event_dedupe(self):
        app, _ = make_app()
        ev = {"type": "OPEN", "address": "0x1", "dedupe_key": "k1", "ts": 1}
        self.assertIsNotNone(app.db.add_event(ev))
        self.assertIsNone(app.db.add_event(ev))
        self.assertEqual(len(app.db.recent_events()), 1)


if __name__ == "__main__":
    unittest.main()
