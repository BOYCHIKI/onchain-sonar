import json
import unittest

from sonar import tgwallets
from sonar.analysis import walletcat
from sonar.config import Config
from sonar.db import DB
from sonar.workers import tgpoll


def add_wallet(db, addr, value=0.0, bot=0, reason="", label=""):
    db.exec("INSERT INTO wallets(address,label,account_value,is_bot,bot_reason,watched) VALUES(?,?,?,?,?,1)", (addr, label, value, bot, reason))


def add_quality(db, addr, score, n, pnl):
    db.exec("INSERT INTO wallet_quality(address,score,grade,n_trades,total_pnl,detail) VALUES(?,?,?,?,?,'{}')", (addr, score, "B", n, pnl))


def seed():
    db = DB()
    add_wallet(db, "0xwhale", 5_000_000.0)
    add_wallet(db, "0xsmall", 10_000.0)
    add_wallet(db, "0xbotmm", 9_000_000.0, bot=1, reason="market maker")
    add_wallet(db, "0xsmart", 200_000.0, label="Alice")
    add_quality(db, "0xsmart", 72.0, 40, 150_000.0)
    add_wallet(db, "0xweak", 300_000.0)
    add_quality(db, "0xweak", 80.0, 5, 10_000.0)                          # skor tinggi tapi trade terlalu sedikit
    bundle = {"wallets": [{"owner": "SnipeA", "kind": "sniper", "pct": 3.0}, {"owner": "Hold", "kind": "holder", "pct": 4.0}]}
    db.exec("INSERT INTO sol_tokens(mint,status,added_at,auto,symbol,creator,level,last_scan,bundle) VALUES('m1','done',1,0,'AAA','DevA','high',5,?)", (json.dumps(bundle),))
    db.exec("INSERT INTO sol_tokens(mint,status,added_at,auto,symbol,creator,level,last_scan,bundle) VALUES('m2','done',1,0,'BBB','DevA','low',6,?)", (json.dumps(bundle),))
    return db


class WalletCatTests(unittest.TestCase):
    def test_groups_are_separated_with_reasons(self):
        g = walletcat.groups(seed())
        self.assertEqual([x["address"] for x in g["groups"]["whale"]], ["0xwhale"])                 # bot dan akun kecil tidak ikut
        self.assertEqual([x["address"] for x in g["groups"]["smart"]], ["0xsmart"])                 # skor tinggi tapi sampel kecil tidak lolos
        bots = {x["address"]: x for x in g["groups"]["bot"]}
        self.assertIn("0xbotmm", bots)
        self.assertIn("2 launch(es)", bots["SnipeA"]["reason"])
        self.assertNotIn("Hold", bots)                                                                # pemegang biasa bukan bot
        dev = g["groups"]["dev"][0]
        self.assertEqual((dev["address"], dev["chain"]), ("DevA", "Solana"))
        self.assertIn("1 high-risk", dev["reason"])
        self.assertEqual(g["counts"], {"dev": 1, "bot": 2, "smart": 1, "whale": 1})
        self.assertIn("bukan saran finansial", g["note"].lower())

    def test_categories_for_one_address(self):
        db = seed()
        self.assertEqual([c["id"] for c in walletcat.categories(db, "0xSMART")], ["smart"])        # tidak peka huruf besar untuk EVM
        self.assertEqual([c["id"] for c in walletcat.categories(db, "DevA")], ["dev"])
        self.assertEqual(walletcat.categories(db, "0xnobody"), [])


class FakeTG:
    def __init__(self):
        self.sent, self.edited, self.answered = [], [], []

    def send(self, text, reply_to=None, silent=False, markup=None):
        self.sent.append((text, markup))

    def edit(self, message_id, text, markup=None):
        self.edited.append((message_id, text, markup))

    def answer_callback(self, cid, text=""):
        self.answered.append(cid)


class App:
    def __init__(self):
        self.db = seed()
        self.cfg = Config()
        self.cfg.set("telegram.chat_id", "42") if hasattr(self.cfg, "set") else None
        self.tg = FakeTG()

    def telegram(self):
        return self.tg


class TelegramPanelTests(unittest.TestCase):
    def test_menu_and_category_views(self):
        a = App()
        text, mk = tgwallets.panel(a, "menu")
        self.assertIn("Whale", text)
        labels = [b["text"] for row in mk["inline_keyboard"] for b in row]
        self.assertEqual(len(labels), 5)                                                             # ranking + 4 kategori
        self.assertTrue(all(len(b["callback_data"].encode()) <= 64 for row in mk["inline_keyboard"] for b in row))
        text, mk = tgwallets.panel(a, "smart")
        self.assertIn("Alice", text)
        self.assertEqual(mk["inline_keyboard"][-1][0]["callback_data"], "W|menu")                   # tombol kembali
        a.db.exec("INSERT INTO trader_rank(platform,address,name,pnl_30d,pnl_all,equity,is_bot) VALUES('hyperliquid','0xtop','Top',2500000,9000000,5000000,0)")
        text, mk = tgwallets.panel(a, "rank")
        self.assertIn("Top", text)
        self.assertIn("$2.50M", text)
        self.assertIn("Hyperliquid", text)
        self.assertEqual(mk["inline_keyboard"][-1][0]["callback_data"], "W|menu")
        text, _ = tgwallets.panel(a, "bogus")                                                        # kategori tak dikenal -> menu
        self.assertIn("Pick a category", text)

    def test_callback_edits_same_message_and_ignores_other_chats(self):
        a = App()
        a.cfg.data["telegram"]["chat_id"] = "42"
        cq = {"id": "c1", "data": "W|whale", "message": {"message_id": 7, "chat": {"id": 42}}}
        self.assertTrue(tgpoll.process_update(a, {"callback_query": cq}))
        self.assertEqual(a.tg.edited[0][0], 7)
        self.assertIn("0xwhale", a.tg.edited[0][1])
        other = {"id": "c2", "data": "W|whale", "message": {"message_id": 8, "chat": {"id": 99}}}
        self.assertFalse(tgpoll.process_update(a, {"callback_query": other}))
        self.assertEqual(len(a.tg.edited), 1)


if __name__ == "__main__":
    unittest.main()
