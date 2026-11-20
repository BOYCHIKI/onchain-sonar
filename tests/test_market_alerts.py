import time
import unittest

from sonar import market_alerts as M
from tests.helpers import make_app
from tests.test_terminal import A1, A2, pos

NOW = 1_760_000_000


def ctx(mark=100.0, prev=100.0, funding=0.0, oi=1000.0):
    return {"BTC": {"mark": mark, "prev": prev, "funding": funding, "oi": oi, "oracle": mark, "vol24": 1e7, "premium": 0.0}}


def tg_app(**m):
    app, tr = make_app({"telegram": {"bot_token": "T", "chat_id": "1", "lang": "en"}, "market_alerts": {"coins": ["BTC"], "digest": False, **m}})
    return app, tr


def run(app, c, now=NOW):
    app.hyperliquid().asset_ctxs = lambda: c
    return M.process(app, now)


class DetectTests(unittest.TestCase):
    def types(self, app, c, now=NOW):
        return sorted(a["type"] for a in M.detect(app, c, now))

    def test_quiet_market_gives_nothing(self):
        app, _ = tg_app()
        self.assertEqual(self.types(app, ctx(100, 101, 0.00001)), [])

    def test_price_24h_and_funding_thresholds(self):
        app, _ = tg_app()
        self.assertEqual(self.types(app, ctx(93, 100)), ["px24"])                             # -7%
        self.assertEqual(self.types(app, ctx(100, 100, 0.0002)), ["fund"])                   # 0.0002*8760*100 = 175% APR
        self.assertEqual(self.types(app, ctx(100, 100, -0.0002)), ["fund"])

    def test_one_hour_move_and_oi_shift_use_recorded_history(self):
        app, _ = tg_app()
        app.db.exec("INSERT INTO oi_hist VALUES(?,?,?,?,?)", ("BTC", NOW - 3300, 100_000.0, 0.0, 100.0))
        self.assertEqual(self.types(app, ctx(104, 104, oi=1000)), ["px1h"])                   # +4% harga; OI 104k vs 100k = +4% (di bawah 8%) -> hanya px1h
        app2, _ = tg_app()
        app2.db.exec("INSERT INTO oi_hist VALUES(?,?,?,?,?)", ("BTC", NOW - 3300, 100_000.0, 0.0, 100.0))
        self.assertEqual(self.types(app2, ctx(100, 100, oi=1200)), ["oi"])                    # OI 120k vs 100k = +20%

    def test_liquidation_cluster_needs_size_and_proximity(self):
        app, _ = tg_app(liq_min_usd=1000)
        for a in (A1, A2):
            app.db.add_manual_wallet(a)
        pos(app.db, A1, "BTC", "SHORT", 103.0, 5000.0)
        pos(app.db, A2, "BTC", "LONG", 60.0, 9000.0)                                         # jauh dari harga -> diabaikan
        found = [a for a in M.detect(app, ctx(), NOW) if a["type"] == "liq"]
        self.assertEqual([(a["side"], a["n"], round(a["usd"])) for a in found], [("short", 1, 5000)])
        self.assertAlmostEqual(found[0]["dist"], 3.0, delta=0.6)


class SendTests(unittest.TestCase):
    def test_sends_once_then_cooldown_and_no_repeat_after_restart_state(self):
        app, tr = tg_app()
        self.assertEqual(run(app, ctx(100, 100, 0.0002)), 1)
        self.assertEqual(run(app, ctx(100, 100, 0.0002), NOW + 600), 0)                      # cooldown 240 menit
        self.assertEqual(run(app, ctx(100, 100, 0.0002), NOW + 5 * 3600), 1)                 # lewat cooldown
        txt = tr.telegram_sent[0]["text"]
        self.assertIn("FUNDING EXTREME", txt)
        self.assertIn("+175% APR", txt)
        self.assertIn("NFA&DYOR", txt)

    def test_price_move_level_alerts_once_per_level_per_day(self):
        app, tr = tg_app()
        self.assertEqual(run(app, ctx(93, 100)), 1)                                          # -7% level 1
        self.assertEqual(run(app, ctx(93.5, 100), NOW + 3600), 0)                            # level sama hari sama
        self.assertEqual(run(app, ctx(88, 100), NOW + 7200), 1)                              # -12% level 2
        self.assertEqual(len(tr.telegram_sent), 2)

    def test_disabled_or_unconfigured_sends_nothing(self):
        app, tr = tg_app(enabled=False)
        self.assertEqual(run(app, ctx(93, 100)), 0)
        app2, tr2 = make_app({"market_alerts": {"coins": ["BTC"]}})                          # tanpa Telegram
        self.assertEqual(run(app2, ctx(93, 100)), 0)
        self.assertEqual((tr.telegram_sent, tr2.telegram_sent), ([], []))

    def test_cap_per_cycle_and_failure_keeps_sent_log(self):
        app, tr = tg_app(max_per_cycle=1)
        self.assertEqual(run(app, ctx(93, 100, 0.0002)), 1)                                  # px24 + fund -> hanya 1 per putaran
        self.assertEqual(run(app, ctx(93, 100, 0.0002), NOW + 60), 1)                        # sisanya menyusul
        app3, tr3 = tg_app()
        tr3.telegram_fail = True
        with self.assertRaises(Exception):
            run(app3, ctx(93, 100))
        tr3.telegram_fail = False
        self.assertEqual(run(app3, ctx(93, 100), NOW + 60), 1)                               # gagal kirim tidak dianggap terkirim

    def test_indonesian_text(self):
        app, tr = make_app({"telegram": {"bot_token": "T", "chat_id": "1", "lang": "id"}, "market_alerts": {"coins": ["BTC"], "digest": False}})
        run(app, ctx(93, 100))
        self.assertIn("PERGERAKAN HARGA", tr.telegram_sent[0]["text"])


class SmartTests(unittest.TestCase):
    def test_simultaneous_alerts_are_grouped_into_one_message(self):
        app, tr = tg_app()
        self.assertEqual(run(app, ctx(93, 100, 0.0002)), 2)                                 # px24 + funding
        self.assertEqual(len(tr.telegram_sent), 1)
        txt = tr.telegram_sent[0]["text"]
        self.assertIn("MARKET ALERTS · 2", txt)
        self.assertIn("-7".replace("-", "−") + ".00% in 24h", txt)
        self.assertIn("funding +175% APR", txt)
        self.assertEqual(txt.count("<b>BTC</b>"), 1)                                         # satu header koin
        self.assertEqual(run(app, ctx(93, 100, 0.0002), NOW + 60), 0)                        # keduanya tercatat

    def test_group_can_be_turned_off(self):
        app, tr = tg_app(group=False)
        run(app, ctx(93, 100, 0.0002))
        self.assertEqual(len(tr.telegram_sent), 2)

    def test_busy_market_stretches_cooldown(self):
        app, tr = tg_app(busy_n=2, busy_cooldown_x=3, cooldown_min=60)
        self.assertEqual(run(app, ctx(100, 100, 0.0002), NOW), 1)
        t2 = NOW + 2 * 3600
        log = app.db.kv_get(M.LOG_KEY, {})
        log.update({"a": t2 - 100, "b": t2 - 200})                                           # 2 alert dalam 1 jam terakhir = ramai
        app.db.kv_set(M.LOG_KEY, log)
        self.assertEqual(run(app, ctx(100, 100, 0.0002), t2), 0)                             # 2 jam > 60 menit, tetapi < 60 menit x 3
        self.assertEqual(run(app, ctx(100, 100, 0.0002), NOW + 4 * 3600), 1)                 # tidak ramai lagi: cooldown normal berlaku

    def test_daily_brief_once_per_day_after_the_hour_and_silent(self):
        hour = time.localtime(NOW).tm_hour
        app, tr = tg_app(digest=True, digest_hour=hour)
        app.db.exec("INSERT INTO oi_hist VALUES(?,?,?,?,?)", ("BTC", NOW - 60, 1e6, 0.0, 100.0))
        self.assertEqual(M.send_digest(app, NOW), 1)
        self.assertEqual(M.send_digest(app, NOW + 600), 0)                                   # sekali sehari
        self.assertEqual(M.send_digest(app, NOW + 86400), 1)                                 # hari berikutnya
        body = tr.telegram_sent[0]
        self.assertIn("DAILY BRIEF", body["text"])
        self.assertIn("Alerts in the last 24h: 0", body["text"])
        self.assertIn("NFA&DYOR", body["text"])
        self.assertTrue(body.get("disable_notification"))

    def test_daily_brief_waits_until_the_configured_hour(self):
        hour = time.localtime(NOW).tm_hour
        if hour >= 23:
            self.skipTest("jam lokal terlalu dekat tengah malam untuk skenario ini")
        app, tr = tg_app(digest=True, digest_hour=hour + 1)
        self.assertEqual(M.send_digest(app, NOW), 0)
        self.assertEqual(tr.telegram_sent, [])

    def test_brief_is_sent_from_process_and_failure_does_not_break_alerts(self):
        hour = time.localtime(NOW).tm_hour
        app, tr = tg_app(digest=True, digest_hour=hour)
        self.assertEqual(run(app, ctx(100, 100, 0.0002)), 1)
        self.assertEqual(len(tr.telegram_sent), 2)                                           # 1 alert + ringkasan


if __name__ == "__main__":
    unittest.main()
