import json
import time
import unittest

from sonar import market_alerts, tgbot
from sonar.analysis import confluence, thesis
from sonar.workers.tgpoll import process_update
from tests.helpers import make_app

CHAT = "4242"
NOW = time.time()


def bot_app(lang="en", **extra):
    app, tr = make_app({"telegram": {"bot_token": "T", "chat_id": CHAT, "lang": lang}, "terminal": {"heat_coins": ["BTC"]}, **extra})
    for ago, mark in ((24 * 3600 - 600, 110.0), (3600, 101.0), (60, 100.0)):
        app.db.exec("INSERT OR REPLACE INTO oi_hist VALUES(?,?,?,?,?)", ("BTC", NOW - ago, 1e6, 0.00001, mark))
    return app, tr


def say(app, text, chat=CHAT):
    return process_update(app, {"update_id": 1, "message": {"message_id": 7, "chat": {"id": int(chat)}, "text": text}})


class CommandTests(unittest.TestCase):
    def test_coin_summary_by_shortcut_and_by_coin_command(self):
        app, tr = bot_app()
        self.assertTrue(say(app, "/btc"))
        self.assertTrue(say(app, "/coin btc@MyBot"))
        self.assertEqual(len(tr.telegram_sent), 2)
        txt = tr.telegram_sent[0]["text"]
        self.assertIn("<b>BTC</b> $100.00", txt)
        self.assertIn("Funding", txt)
        self.assertIn("Confluence", txt)
        self.assertIn("NFA&DYOR", txt)
        self.assertEqual(tr.telegram_sent[0]["reply_to_message_id"], 7)

    def test_unknown_coin_and_unknown_command(self):
        app, tr = bot_app()
        say(app, "/doge")
        say(app, "/coin")
        say(app, "/frobnicate")
        t = [m["text"] for m in tr.telegram_sent]
        self.assertTrue(t[0].startswith("Unknown command"))          # /doge tidak terekam -> bukan koin yang dikenal
        self.assertIn("No recent data", t[1])
        self.assertTrue(t[2].startswith("Unknown command"))

    def test_only_the_configured_chat_is_served_and_plain_text_is_ignored(self):
        app, tr = bot_app()
        self.assertFalse(say(app, "/btc", chat="999"))
        self.assertFalse(say(app, "hello there"))
        self.assertEqual(tr.telegram_sent, [])

    def test_help_heat_alerts_brief(self):
        app, tr = bot_app(lang="id")
        for c in ("/help", "/heat", "/alerts", "/brief"):
            say(app, c)
        t = [m["text"] for m in tr.telegram_sent]
        self.assertIn("Perintah Onchain Sonar", t[0])
        self.assertIn("Panas pasar meme", t[1])
        self.assertIn("Alert pasar: aktif", t[2])
        self.assertIn("RINGKASAN HARIAN", t[3])

    def test_token_usage_and_unknown_token(self):
        app, tr = bot_app()
        say(app, "/token")
        say(app, "/token " + "1" * 44)
        t = [m["text"] for m in tr.telegram_sent]
        self.assertIn("Usage: /token", t[0])
        self.assertIn("not known to Sonar", t[1])

    def test_thesis_command_respects_ai_switch(self):
        app, tr = bot_app()
        say(app, "/thesis BTC")
        self.assertIn("AI thesis is off", tr.telegram_sent[-1]["text"])
        say(app, "/thesis")
        self.assertIn("Usage: /thesis", tr.telegram_sent[-1]["text"])
        app2, tr2 = bot_app(ai={"enabled": True, "api_key": "sk-test-1234567890"})
        say(app2, "/thesis BTC")
        out = tr2.telegram_sent[-1]["text"]
        self.assertIn("AI thesis · BTC", out)
        self.assertIn("NFA&DYOR", out)

    def test_failed_reply_does_not_crash_polling(self):
        app, tr = bot_app()
        tr.telegram_fail = True
        self.assertFalse(say(app, "/btc"))


class ThesisHistoryTests(unittest.TestCase):
    def test_context_has_24h_trend_confluence_and_alert_count_without_addresses(self):
        app, _ = bot_app()
        app.db.kv_set(confluence.HIST_KEY, [[int(NOW - 7200), "BTC", -30, 60, 105.0], [int(NOW - 60), "BTC", -45, 70, 100.0]])
        app.db.kv_set(market_alerts.LOG_KEY, {f"px24:BTC:d:1:{time.strftime('%Y%m%d')}": NOW - 600, "fund:ETH:p": NOW - 600})
        c = thesis.context_market(app, "BTC", now=NOW)
        h = c["history_24h"]
        self.assertGreaterEqual(len(h), 2)
        self.assertEqual(h[-1]["price"], 100.0)
        self.assertEqual(set(h[0]), {"hours_ago", "price", "open_interest_usd", "funding_apr_pct"})
        cf = c["sonar_confluence"]
        self.assertEqual([r["bias"] for r in cf["recorded_bias_24h"]], [-30, -45])
        self.assertEqual(cf["alerts_sent_24h"], 1)                                           # hanya milik BTC
        self.assertEqual(cf["track_record_24h"], {"samples": 0})
        self.assertTrue(any("eksperimental" in g for g in c["data_gaps"]))                   # jujur: jejak rekam belum cukup
        self.assertNotIn("0x", json.dumps(c))

    def test_context_without_history_flags_a_gap(self):
        app, _ = make_app({"terminal": {"heat_coins": ["BTC"]}})
        c = thesis.context_market(app, "BTC", now=NOW)
        self.assertIsNone(c["history_24h"])
        self.assertTrue(any("24 jam belum cukup untuk membaca tren" in g for g in c["data_gaps"]))

    def test_prompt_tells_model_to_read_trend_and_treat_confluence_as_heuristic(self):
        msgs = thesis.build_messages({"scope": "perp_market"}, "en")
        self.assertIn("TREND", msgs[0]["content"])
        self.assertIn("experimental heuristic", msgs[0]["content"])


if __name__ == "__main__":
    unittest.main()
