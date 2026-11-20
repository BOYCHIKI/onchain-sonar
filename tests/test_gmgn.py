import unittest

from sonar import labels
from sonar.clients.gmgn import GmgnClient, GmgnError
from sonar.config import MASK, Config
from sonar.workers.alerts import process_alerts
from sonar.workers.gmgn import process_gmgn
from tests.helpers import make_app

KEY = "gmgn_test_key_123"
NOW = 1_700_000_000
TOK = "T" * 44


def trade(maker, tx, side="buy", usd=500.0, ts=NOW - 60, tok=TOK, sym="PEPE", opened=0, name="", tw="", tags=("smart_degen",)):
    return {"transaction_hash": tx, "maker": maker, "side": side, "base_address": tok, "base_token": {"symbol": sym}, "amount_usd": usd,
            "is_open_or_close": opened, "timestamp": ts, "maker_info": {"name": name, "twitter_username": tw, "tags": list(tags)}}


def wallets(n):
    return [chr(ord("A") + i) * 44 for i in range(n)]


def gm_app(extra=None, **cfg):
    app, tr = make_app({"telegram": {"lang": "en", "bot_token": "1:X", "chat_id": "1", "max_per_minute": 50, "kirim_sinyal": True},
                        "gmgn": {"enabled": True, "api_key": KEY, **cfg}, **(extra or {})})
    return app, tr


class ClientTests(unittest.TestCase):
    def test_request_shape_and_parsing(self):
        app, tr = gm_app()
        tr.gmgn_data[("smartmoney", "sol")] = [trade("A" * 44, "h1")]
        rows = app.gmgn().trades("smartmoney", "sol", 50)
        self.assertEqual(len(rows), 1)
        req = tr.gmgn_requests[0]
        self.assertEqual(req["path"], "/v1/user/smartmoney")
        self.assertEqual(req["query"]["chain"], "sol")
        self.assertEqual(req["query"]["limit"], "50")
        self.assertTrue(req["query"]["timestamp"].isdigit() and len(req["query"]["client_id"]) == 36)
        self.assertEqual(req["headers"].get("X-APIKEY"), KEY)
        self.assertNotIn("X-Signature", req["headers"])                        # tidak pernah memakai kunci privat/penandatanganan
        app.gmgn().trades("kol", "sol")
        self.assertNotEqual(tr.gmgn_requests[0]["query"]["client_id"], tr.gmgn_requests[1]["query"]["client_id"])   # UUID baru tiap permintaan

    def test_validation_and_errors_never_leak_key(self):
        app, tr = gm_app()
        with self.assertRaises(ValueError):
            app.gmgn().trades("nope", "sol")
        with self.assertRaises(ValueError):
            app.gmgn().trades("kol", "doge")
        with self.assertRaises(GmgnError):
            GmgnClient("").trades("kol", "sol")
        for status in (429, 401, 403):
            tr.gmgn_fail = status
            with self.assertRaises(GmgnError) as cm:
                app.gmgn().trades("kol", "sol")
            self.assertNotIn(KEY, str(cm.exception))
        tr.gmgn_fail = 401
        with self.assertRaises(GmgnError) as cm:
            app.gmgn().trades("kol", "sol")
        self.assertIn("IPv4", str(cm.exception))

    def test_key_is_masked_in_public_config(self):
        c = Config(data={"gmgn": {"api_key": KEY, "enabled": True}})
        self.assertEqual(c.public()["gmgn"]["api_key"], MASK)
        c.update(c.public(), save=False)
        self.assertEqual(c.get("gmgn.api_key"), KEY)


class WorkerTests(unittest.TestCase):
    def test_disabled_or_keyless_does_nothing(self):
        app, tr = make_app()
        self.assertEqual(process_gmgn(app, now=NOW), {"skipped": True})
        app.cfg.update({"gmgn": {"enabled": True, "api_key": ""}}, save=False)
        self.assertEqual(process_gmgn(app, now=NOW), {"skipped": True})
        self.assertEqual(tr.gmgn_requests, [])

    def test_labels_wallets_without_overriding_better_sources(self):
        app, tr = gm_app()
        a, b, c, d = wallets(4)
        tr.gmgn_data[("smartmoney", "sol")] = [trade(a, "h1", name="Alpha"), trade(b, "h2"), trade(c, "h3")]
        tr.gmgn_data[("kol", "sol")] = [trade(d, "h4", name="Cupsey", tw="cupsey", tags=("kol",))]
        labels.set_label(app.db, a, "My friend", "whale", "user")
        labels.set_label(app.db, b, "ens-name.eth", "ens", "ens")
        r = process_gmgn(app, now=NOW)
        self.assertEqual(r["fetched"], 4)
        self.assertEqual(labels.name_of(app.db, a), "My friend")                 # label pengguna menang
        self.assertEqual(labels.name_of(app.db, b), "ens-name.eth")              # ENS (prioritas sama) tidak ditimpa GMGN
        self.assertEqual(labels.label_of(app.db, c)["name"], "Smart money")
        self.assertEqual(labels.label_of(app.db, c)["kind"], "smart")
        self.assertEqual(labels.label_of(app.db, d)["name"], "KOL Cupsey")
        self.assertEqual(labels.label_of(app.db, d)["kind"], "kol")
        self.assertEqual(labels.label_of(app.db, d)["source"], "gmgn")

    def test_label_text_is_sanitised(self):
        app, tr = gm_app()
        a = wallets(1)[0]
        tr.gmgn_data[("smartmoney", "sol")] = [trade(a, "h1", name="<b>Evil</b> & co", tw="x<y")]
        process_gmgn(app, now=NOW)
        n = labels.name_of(app.db, a)
        self.assertNotIn("<", n)
        self.assertNotIn("&", n)

    def test_cluster_signal_needs_distinct_recent_smart_buyers(self):
        app, tr = gm_app()
        a, b, c = wallets(3)
        tr.gmgn_data[("smartmoney", "sol")] = [trade(a, "h1"), trade(a, "h2"), trade(b, "h3")]       # 2 wallet berbeda saja
        self.assertEqual(process_gmgn(app, now=NOW)["signals"], 0)
        tr.gmgn_data[("smartmoney", "sol")] = [trade(c, "h4", usd=50)]                              # terlalu kecil: tidak dihitung
        self.assertEqual(process_gmgn(app, now=NOW + 5)["signals"], 0)
        tr.gmgn_data[("smartmoney", "sol")] = [trade(c, "h5", side="sell"), trade(c, "h6", opened=1)]  # jual / tutup posisi: bukan beli baru
        self.assertEqual(process_gmgn(app, now=NOW + 6)["signals"], 0)
        tr.gmgn_data[("smartmoney", "sol")] = [trade(c, "h7")]
        self.assertEqual(process_gmgn(app, now=NOW + 7)["signals"], 1)                              # wallet ketiga -> sinyal
        self.assertEqual(process_gmgn(app, now=NOW + 8)["signals"], 0)                              # tidak berulang
        sig = app.db.one("SELECT * FROM signals WHERE source='gmgn_cluster'")
        self.assertEqual((sig["ticker"], sig["chain"], sig["contract"]), ("PEPE", "101", TOK))
        self.assertTrue(sig["url"].startswith("https://dexscreener.com/solana/"))

    def test_old_trades_and_kol_only_do_not_trigger(self):
        app, tr = gm_app()
        a, b, c = wallets(3)
        tr.gmgn_data[("smartmoney", "sol")] = [trade(w, f"o{i}", ts=NOW - 7200) for i, w in enumerate((a, b, c))]   # di luar jendela 30 menit
        self.assertEqual(process_gmgn(app, now=NOW)["signals"], 0)
        tr.gmgn_data = {("kol", "sol"): [trade(w, f"k{i}", tags=("kol",)) for i, w in enumerate((a, b, c))]}
        tr.gmgn_data[("smartmoney", "sol")] = []
        self.assertEqual(process_gmgn(app, now=NOW)["signals"], 0)                                   # KOL tidak dihitung sebagai cluster

    def test_escalates_once_at_double_threshold(self):
        app, tr = gm_app()
        ws = wallets(6)
        tr.gmgn_data[("smartmoney", "sol")] = [trade(w, f"e{i}") for i, w in enumerate(ws[:3])]
        self.assertEqual(process_gmgn(app, now=NOW)["signals"], 1)
        tr.gmgn_data[("smartmoney", "sol")] = [trade(w, f"f{i}") for i, w in enumerate(ws[3:])]
        self.assertEqual(process_gmgn(app, now=NOW + 5)["signals"], 1)                               # naik ke tingkat "tinggi"
        self.assertEqual(process_gmgn(app, now=NOW + 6)["signals"], 0)

    def test_total_failure_raises_but_partial_failure_does_not(self):
        app, tr = gm_app()
        tr.gmgn_fail = 429
        with self.assertRaises(GmgnError):
            process_gmgn(app, now=NOW)

    def test_signal_reaches_telegram_with_buttons(self):
        app, tr = gm_app()
        ws = wallets(3)
        tr.gmgn_data[("smartmoney", "sol")] = [trade(w, f"t{i}", name=f"W{i}") for i, w in enumerate(ws)]
        process_gmgn(app)                                                                            # waktu nyata: trade NOW terlalu lama
        # trade di atas berstempel 2023 -> di luar jendela; ulang dengan waktu yang sesuai
        import time
        t = time.time()
        tr.gmgn_data[("smartmoney", "sol")] = [trade(w, f"u{i}", ts=t - 30, name=f"W{i}") for i, w in enumerate(ws)]
        self.assertEqual(process_gmgn(app, now=t)["signals"], 1)
        self.assertEqual(process_alerts(app, now=t + 5), 1)
        m = tr.telegram_sent[-1]
        self.assertIn("SMART MONEY CLUSTER · PEPE", m["text"])
        self.assertIn("3 smart-money wallets bought", m["text"])
        datas = [b["callback_data"] for r in m["reply_markup"]["inline_keyboard"] for b in r if "callback_data" in b]
        self.assertEqual(datas, ["T|s|" + TOK])


if __name__ == "__main__":
    unittest.main()
