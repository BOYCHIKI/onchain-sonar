import json
import unittest

from sonar.analysis import command
from tests.helpers import make_app
from tests.test_terminal import A1, pos

NOW = 1_760_000_000


def hist(db, coin, ts, mark, funding=0.0, oi=1e6):
    db.exec("INSERT OR REPLACE INTO oi_hist VALUES(?,?,?,?,?)", (coin, ts, oi, funding, mark))


def app_with(**cfg):
    app, _ = make_app({"terminal": {"heat_coins": ["BTC"]}, **cfg})
    return app


def types(app):
    return [c["t"] for c in command.build(app, NOW)["cards"]]


class CommandTests(unittest.TestCase):
    def test_quiet_market_has_no_market_cards(self):
        app = app_with()
        hist(app.db, "BTC", NOW - 24 * 3600, 100.0)
        hist(app.db, "BTC", NOW - 60, 101.0, 0.00001)
        self.assertEqual([t for t in types(app) if t in ("move", "funding", "liq")], [])

    def test_move_funding_and_liq_cards(self):
        app = app_with()
        hist(app.db, "BTC", NOW - 24 * 3600, 100.0)
        hist(app.db, "BTC", NOW - 60, 88.0, 0.0003)                       # -12% (>= 2x ambang = high), funding 262% APR
        app.db.add_manual_wallet(A1)
        pos(app.db, A1, "BTC", "SHORT", 91.0, 30_000_000.0, mark=88.0)
        cards = command.build(app, NOW)["cards"]
        by = {c["t"]: c for c in cards}
        self.assertEqual(set(by), {"move", "funding", "liq", "conf"})                  # konfluensi kuat ikut muncul
        self.assertEqual((by["move"]["sev"], by["move"]["chg"]), ("high", -12.0))
        self.assertEqual(by["funding"]["apr"], 263)
        self.assertEqual((by["liq"]["side"], by["liq"]["sev"]), ("short", "high"))
        self.assertEqual(by["move"]["href"], "#/terminal/BTC")

    def test_stale_data_is_ignored(self):
        app = app_with()
        hist(app.db, "BTC", NOW - 24 * 3600, 100.0)
        hist(app.db, "BTC", NOW - 3 * 3600, 80.0, 0.0005)                 # sampel terakhir 3 jam lalu -> basi
        self.assertEqual(types(app), [])

    def test_risky_dev_and_whale_cards_sorted_by_severity(self):
        app = app_with()
        app.db.exec("INSERT INTO sol_tokens(mint,status,symbol,risk,level,last_scan) VALUES(?,?,?,?,?,?)", ("M" * 40, "done", "RUG", 91, "high", NOW - 100))
        app.db.exec("INSERT INTO events(ts,kind,type,title,detail,dedupe_key) VALUES(?,?,?,?,?,?)", (NOW - 60, "DEV", "DEV_SELL", "Dev sold 50%", json.dumps({"mint": "M" * 40}), "d1"))
        app.db.exec("INSERT INTO events(ts,kind,type,coin,side,notional,title,detail,dedupe_key) VALUES(?,?,?,?,?,?,?,?,?)", (NOW - 120, "HL", "OPEN", "ZEC", "SHORT", 2_000_000, "x", "{}", "h1"))
        out = command.build(app, NOW)
        self.assertEqual([c["t"] for c in out["cards"]], ["dev", "risky", "whale"])             # high, med, info
        self.assertEqual((out["cards"][0]["href"], out["cards"][0]["symbol"]), ("#/solana/" + "M" * 40, "RUG"))
        self.assertEqual((out["cards"][1]["n"], out["cards"][1]["symbol"]), (1, "RUG"))

    def test_limit_keeps_most_severe_and_reports_total(self):
        app = app_with()
        hist(app.db, "BTC", NOW - 24 * 3600, 100.0)
        hist(app.db, "BTC", NOW - 60, 88.0, 0.0003)                       # move (high) + funding (high)
        app.db.exec("INSERT INTO sol_tokens(mint,status,symbol,risk,level,last_scan) VALUES(?,?,?,?,?,?)", ("M" * 40, "done", "RUG", 91, "high", NOW - 100))
        app.db.exec("INSERT INTO events(ts,kind,type,title,detail,dedupe_key) VALUES(?,?,?,?,?,?)", (NOW - 60, "DEV", "DEV_SELL", "Dev sold", "{}", "d1"))
        out = command.build(app, NOW, limit=2)
        self.assertEqual((len(out["cards"]), out["total"]), (2, 5))
        self.assertTrue(all(c["sev"] == "high" for c in out["cards"]))

if __name__ == "__main__":
    unittest.main()
