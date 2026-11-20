import json
import unittest

from sonar.analysis import thesis
from sonar.clients.anthropic import AnthropicClient, AnthropicError
from sonar.clients.openai import OpenAIError
from sonar.fixtures import FixtureTransport
from tests.helpers import make_app
from tests.test_terminal import A1, pos

CKEY = "sk-ant-api03-TESTKEYTESTKEY"
OKEY = "sk-test-1234567890"


def app_with(**ai):
    app, tr = make_app({"ai": {"enabled": True, "provider": "anthropic", "claude_key": CKEY, "api_key": OKEY, **ai}, "terminal": {"heat_coins": ["BTC"]}})
    app.db.add_manual_wallet(A1)
    pos(app.db, A1, "BTC", "LONG", 90.0, 5000.0)
    return app, tr


def calls(tr, host):
    return tr.anthropic_requests if host == "a" else [r for r in tr.openai_requests if "chat" in r["path"]]


class ClientTests(unittest.TestCase):
    def test_request_shape_headers_and_usage_mapping(self):
        app, tr = app_with()
        r = app.anthropic().chat("claude-fable-5-2", [{"role": "system", "content": "SYS"}, {"role": "user", "content": "USR"}], 450)
        req = tr.anthropic_requests[0]
        self.assertEqual(req["path"], "/v1/messages")
        self.assertEqual((req["headers"]["x-api-key"], req["headers"]["anthropic-version"]), (CKEY, "2023-06-01"))
        self.assertEqual((req["body"]["model"], req["body"]["system"], req["body"]["messages"]), ("claude-fable-5-2", "SYS", [{"role": "user", "content": "USR"}]))
        self.assertGreaterEqual(req["body"]["max_tokens"], 600)                                  # ruang cukup agar JSON tidak terpotong
        self.assertEqual((r["model"], r["usage"]), ("claude-fable-5-2", {"prompt_tokens": 130, "completion_tokens": 90}))

    def test_models_listing_and_missing_key(self):
        app, _ = app_with()
        self.assertIn("claude-fable-5-2", app.anthropic().models())
        with self.assertRaises(AnthropicError):
            AnthropicClient("").chat("m", [{"role": "user", "content": "x"}])

    def test_error_is_friendly_subclass_and_never_leaks_key(self):
        app, tr = app_with()
        tr.anthropic_fail = 401
        with self.assertRaises(OpenAIError) as cm:                                               # penangan galat OpenAI yang ada tetap menangkapnya
            app.anthropic().chat("claude-fable-5-2", [{"role": "user", "content": "x"}])
        self.assertIn("menolak kunci", str(cm.exception))
        self.assertNotIn("sk-ant", str(cm.exception))
        self.assertNotIn(CKEY, str(cm.exception))


class ProviderTests(unittest.TestCase):
    def test_anthropic_provider_uses_claude_model_and_not_openai(self):
        app, tr = app_with()
        r = thesis.generate(app, "market", {"coin": "BTC"}, "en")
        self.assertEqual((r["provider"], r["model"], r["cached"]), ("anthropic", "claude-fable-5-2", False))
        self.assertEqual((len(calls(tr, "a")), len(calls(tr, "o"))), (1, 0))
        self.assertEqual(r["thesis"]["confidence"], "medium")
        self.assertIn("FACTS", calls(tr, "a")[0]["body"]["messages"][0]["content"])

    def test_openai_stays_default_and_uses_top_gpt_model(self):
        app, tr = make_app({"ai": {"enabled": True, "api_key": OKEY}, "terminal": {"heat_coins": ["BTC"]}})
        r = thesis.generate(app, "market", {"coin": "BTC"}, "en")
        self.assertEqual((r["provider"], r["model"]), ("openai", "gpt-6.2-astra"))
        self.assertEqual((len(calls(tr, "a")), len(calls(tr, "o"))), (0, 1))

    def test_missing_claude_key_means_ai_off_even_with_openai_key(self):
        app, _ = app_with(claude_key="")
        with self.assertRaises(PermissionError) as cm:
            thesis.generate(app, "market", {"coin": "BTC"}, "en")
        self.assertEqual(str(cm.exception), "ai_off")

    def test_cache_is_per_provider_and_switching_provider_calls_the_other_api(self):
        app, tr = app_with()
        thesis.generate(app, "market", {"coin": "BTC"}, "en")
        again = thesis.generate(app, "market", {"coin": "BTC"}, "en")
        self.assertTrue(again["cached"])
        app.cfg.update({"ai": {"provider": "openai"}}, save=False)
        sw = thesis.generate(app, "market", {"coin": "BTC"}, "en")
        self.assertEqual((sw["provider"], sw["cached"], len(calls(tr, "o"))), ("openai", False, 1))

    def test_preview_reports_provider_and_sends_nothing(self):
        app, tr = app_with(claude_key="")
        pv = thesis.generate(app, "market", {"coin": "BTC"}, "en", preview=True)
        self.assertEqual((pv["provider"], pv["model"]), ("anthropic", "claude-fable-5-2"))
        self.assertEqual(tr.anthropic_requests, [])

    def test_secret_is_masked_in_public_config(self):
        app, _ = app_with()
        pub = app.cfg.public()["ai"]
        self.assertEqual((pub["claude_key"], pub["configured"]), ("********", True))
        self.assertNotIn(CKEY, json.dumps(app.cfg.public()))


class CompareTests(unittest.TestCase):
    def test_compare_returns_both_models_side_by_side(self):
        app, tr = app_with()
        r = thesis.generate_compare(app, "market", {"coin": "BTC"}, "en")
        self.assertTrue(r["compare"])
        self.assertEqual((r["results"]["openai"]["model"], r["results"]["anthropic"]["model"]), ("gpt-6.2-astra", "claude-fable-5-2"))
        self.assertEqual((len(calls(tr, "o")), len(calls(tr, "a")), r["errors"]), (1, 1, {}))
        self.assertEqual(thesis.used_today(app.db), 2)                                       # kedua panggilan dihitung ke batas harian
        again = thesis.generate_compare(app, "market", {"coin": "BTC"}, "en")
        self.assertTrue(all(x["cached"] for x in again["results"].values()))                 # cache per penyedia: tidak memanggil ulang
        self.assertEqual((len(calls(tr, "o")), len(calls(tr, "a"))), (1, 1))

    def test_one_side_failing_does_not_hide_the_other(self):
        app, tr = app_with()
        tr.anthropic_fail = 401
        r = thesis.generate_compare(app, "market", {"coin": "BTC"}, "en")
        self.assertEqual(list(r["results"]), ["openai"])
        self.assertIn("menolak kunci", r["errors"]["anthropic"])
        self.assertNotIn("sk-ant", json.dumps(r))

    def test_daily_limit_applies_per_call(self):
        app, _ = app_with(daily_limit=1)
        r = thesis.generate_compare(app, "market", {"coin": "BTC"}, "en")
        self.assertEqual((list(r["results"]), r["errors"]), (["openai"], {"anthropic": "ai_limit"}))

    def test_needs_both_keys_and_ai_on(self):
        for kw, code in (({"claude_key": ""}, "ai_compare_keys"), ({"api_key": ""}, "ai_compare_keys"), ({"enabled": False}, "ai_off")):
            app, _ = app_with(**kw)
            with self.assertRaises(PermissionError) as cm:
                thesis.generate_compare(app, "market", {"coin": "BTC"}, "en")
            self.assertEqual(str(cm.exception), code)

    def test_invalid_input_raises_instead_of_per_side_errors(self):
        app, _ = app_with()
        with self.assertRaises(ValueError):
            thesis.generate_compare(app, "market", {"coin": "../x"}, "en")

    def test_public_config_flags_each_key_separately(self):
        app, _ = make_app({"ai": {"api_key": OKEY}})
        pub = app.cfg.public()["ai"]
        self.assertEqual((pub["configured"], pub["api_key_set"], pub["claude_key_set"]), (True, True, False))
        app2, _ = make_app({"ai": {"claude_key": CKEY}})
        pub2 = app2.cfg.public()["ai"]
        self.assertEqual((pub2["configured"], pub2["api_key_set"], pub2["claude_key_set"]), (True, False, True))


if __name__ == "__main__":
    unittest.main()
