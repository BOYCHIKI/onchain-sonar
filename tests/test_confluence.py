import json
import unittest

from sonar.analysis import confluence as C
from tests.helpers import make_app
from tests.test_terminal import A1, A2, pos

NOW = 1_760_000_000


def app_with():
    app, _ = make_app({"terminal": {"heat_coins": ["BTC"]}})
    return app


def hist(db, ts, mark, funding=0.0, oi=1e6, coin="BTC"):
    db.exec("INSERT OR REPLACE INTO oi_hist VALUES(?,?,?,?,?)", (coin, ts, oi, funding, mark))


def snap(db, bids_usd, asks_usd, ts=NOW - 30):
    db.exec("INSERT OR REPLACE INTO l2_snaps VALUES(?,?,?,?,?)", ("BTC", ts, 100.0, json.dumps([[99.0, bids_usd / 99.0]]), json.dumps([[101.0, asks_usd / 101.0]])))


def bullish_setup(app):
    hist(app.db, NOW - 24 * 3600, 100.0)
    hist(app.db, NOW - 3600, 104.0, oi=1e6)
    hist(app.db, NOW - 60, 108.0, funding=-0.0001, oi=1.2e6)             # harga +8%, OI +20% (long baru), funding negatif
    for a in (A1, A2):
        app.db.add_manual_wallet(a)
    pos(app.db, A1, "BTC", "LONG", 70.0, 9_000_000.0, mark=108.0)         # paus net long
    pos(app.db, A2, "BTC", "SHORT", 112.0, 1_000_000.0, mark=108.0)       # short likuidasi di atas harga (bahan bakar naik)
    snap(app.db, 8_000_000, 2_000_000)                                     # bid dominan


class ScoreTests(unittest.TestCase):
    def test_no_fresh_data_gives_none(self):
        app = app_with()
        self.assertIsNone(C.score(app, "BTC", NOW))
        hist(app.db, NOW - 7200, 100.0)                                    # terlalu basi
        self.assertIsNone(C.score(app, "BTC", NOW))

    def test_bullish_setup_all_factors_agree(self):
        app = app_with()
        bullish_setup(app)
        s = C.score(app, "BTC", NOW)
        ids = {f["id"]: f for f in s["factors"]}
        self.assertEqual(set(ids), {"momentum", "funding", "oi", "whales", "liq", "book"})
        self.assertTrue(all(f["s"] > 0 for f in s["factors"]))
        self.assertGreater(s["bias"], 50)
        self.assertEqual((s["label"], s["conviction"], s["coverage"]), ("bullish", 100, 100))
        self.assertEqual(ids["whales"]["n"], 2)

    def test_conflicting_factors_lower_conviction_and_missing_data_is_skipped(self):
        app = app_with()
        hist(app.db, NOW - 24 * 3600, 100.0)
        hist(app.db, NOW - 60, 106.0, funding=0.0004)                      # harga naik tapi funding 350% APR (kontrarian = turun)
        s = C.score(app, "BTC", NOW)
        self.assertEqual({f["id"] for f in s["factors"]}, {"momentum", "funding"})      # tanpa paus/OI/likuidasi/book
        self.assertLess(s["coverage"], 50)
        self.assertLess(s["conviction"], 100)
        self.assertEqual(sorted(f["s"] > 0 for f in s["factors"]), [False, True])

    def test_flat_oi_price_gives_neutral_oi_factor(self):
        app = app_with()
        hist(app.db, NOW - 3600, 100.0, oi=1e6)
        hist(app.db, NOW - 60, 100.0, oi=1.3e6)
        oi = next(f for f in C.score(app, "BTC", NOW)["factors"] if f["id"] == "oi")
        self.assertEqual(oi["s"], 0.0)


class TrackRecordTests(unittest.TestCase):
    def test_record_is_hourly_and_evaluate_measures_forward_moves(self):
        app = app_with()
        bullish_setup(app)
        self.assertEqual(C.record(app, NOW), 1)
        self.assertEqual(C.record(app, NOW + 600), 0)                      # jarak minimal ~1 jam
        hist(app.db, NOW + 24 * 3600, 118.8)                               # +10% sesudah 24 jam; searah dengan bias positif
        hist(app.db, NOW + 4 * 3600, 105.0)                                # -2.8% setelah 4 jam; berlawanan
        ev = C.evaluate(app.db, NOW + 30 * 3600)
        self.assertEqual((ev["horizons"]["24"]["n"], ev["horizons"]["24"]["hit_rate"]), (1, 100))
        self.assertEqual((ev["horizons"]["4"]["n"], ev["horizons"]["4"]["hit_rate"]), (1, 0))
        self.assertAlmostEqual(ev["horizons"]["24"]["avg_move_pct"], 10.0, places=1)

    def test_evaluate_ignores_too_recent_and_weak_scores(self):
        app = app_with()
        bullish_setup(app)
        C.record(app, NOW)
        ev = C.evaluate(app.db, NOW + 3600)                                # belum 4 jam
        self.assertEqual(ev["horizons"]["4"]["n"], 0)
        self.assertIsNone(ev["horizons"]["4"]["hit_rate"])


if __name__ == "__main__":
    unittest.main()
