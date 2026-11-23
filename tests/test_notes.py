import json
import unittest
import urllib.error
import urllib.request

from sonar import notes
from sonar.app import App
from sonar.config import Config
from sonar.db import DB
from sonar.fixtures import FixtureTransport
from sonar.web.server import serve
from tests.helpers import make_app

EVM = "0x" + "AbC" * 13 + "a"            # 40 hex, campuran huruf besar/kecil
SOL = "7xumDqxh6AfkPov41c2R6SdCiPrZdWJJTsbogiSepump"


class NoteLogicTests(unittest.TestCase):
    def setUp(self):
        self.app, _ = make_app()
        self.db = self.app.db

    def test_set_get_normalises_evm_case_but_keeps_solana_case(self):
        n = notes.set_note(self.db, "wallet", EVM, "  whale from X  ", "Smart-Money, #KOL, kol, bad tag!!", "promising", now=100)
        self.assertEqual((n["subject"], n["note"], n["tags"], n["status"]), (EVM.lower(), "whale from X", ["smart-money", "kol"], "promising"))
        self.assertEqual(notes.get(self.db, "wallet", EVM.upper().replace("0X", "0x"))["note"], "whale from X")       # pencarian tidak peka huruf besar/kecil untuk EVM
        s = notes.set_note(self.db, "wallet", SOL, "sol wallet")
        self.assertEqual(s["subject"], SOL)

    def test_token_subject_is_chain_slash_contract(self):
        n = notes.set_note(self.db, "token", f"solana/{SOL}", "bundle 76%", "rug-risk")
        self.assertEqual(n["subject"], f"solana/{SOL}")
        e = notes.set_note(self.db, "token", f"8453/{EVM}", "base token")
        self.assertEqual(e["subject"], f"8453/{EVM.lower()}")
        with self.assertRaises(ValueError):
            notes.set_note(self.db, "token", SOL, "tanpa chain")

    def test_validation(self):
        for kind, subj, kw in (("wallet", "not-an-address", {}), ("nope", EVM, {}), ("wallet", EVM, {"status": "bogus"})):
            with self.assertRaises(ValueError):
                notes.set_note(self.db, kind, subj, "x", **kw)

    def test_all_empty_deletes_and_limits_apply(self):
        notes.set_note(self.db, "wallet", EVM, "x", "a,b")
        self.assertIsNone(notes.set_note(self.db, "wallet", EVM, "", "", ""))
        self.assertIsNone(notes.get(self.db, "wallet", EVM))
        big = notes.set_note(self.db, "wallet", EVM, "n" * 5000, ",".join(f"t{i}" for i in range(20)))
        self.assertEqual((len(big["note"]), len(big["tags"])), (2000, 8))

    def test_list_filters(self):
        notes.set_note(self.db, "wallet", EVM, "alpha caller", "kol", "follow", now=1)
        notes.set_note(self.db, "wallet", SOL, "dev wallet", "dev,rug", "ignore", now=2)
        notes.set_note(self.db, "token", f"solana/{SOL}", "rugged", "rug", now=3)
        self.assertEqual([r["kind"] for r in notes.list_notes(self.db)], ["token", "wallet", "wallet"])                  # terbaru dulu
        self.assertEqual(len(notes.list_notes(self.db, kind="wallet")), 2)
        self.assertEqual([r["subject"] for r in notes.list_notes(self.db, tag="rug")], [f"solana/{SOL}", SOL])
        self.assertEqual(len(notes.list_notes(self.db, status="follow")), 1)
        self.assertEqual(len(notes.list_notes(self.db, q="ALPHA")), 1)


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.app, _ = make_app()
        self.app.db.add_manual_wallet(EVM.lower(), "Whale 1")
        notes.set_note(self.app.db, "wallet", EVM, 'caller, "quoted" | pipe\nnewline', "kol", "follow")
        notes.set_note(self.app.db, "wallet", SOL, "solana only", "dev")

    def test_wallet_rows_join_notes_and_include_note_only_wallets(self):
        rows = {r["address"]: r for r in notes.wallet_rows(self.app)}
        self.assertEqual((rows[EVM.lower()]["status"], rows[EVM.lower()]["tags"], rows[EVM.lower()]["name"]), ("follow", "kol", "Whale 1"))
        self.assertEqual((rows[SOL]["chain"], rows[SOL]["note"]), ("solana", "solana only"))

    def test_csv_has_bom_header_and_escapes_quotes_commas_newlines(self):
        text = notes.to_csv(notes.wallet_rows(self.app))
        self.assertTrue(text.startswith("﻿address,chain,name"))
        import csv, io
        back = list(csv.DictReader(io.StringIO(text.lstrip("﻿"))))
        row = next(r for r in back if r["address"] == EVM.lower())
        self.assertEqual(row["note"], 'caller, "quoted" | pipe\nnewline')                                                 # round-trip utuh

    def test_markdown_escapes_pipes_and_newlines(self):
        md = notes.to_markdown(notes.wallet_rows(self.app))
        line = next(l for l in md.splitlines() if EVM.lower() in l)
        self.assertIn("pipe", line)
        self.assertNotIn("\n", line)
        self.assertIn("\\|", line)
        self.assertIn("not financial advice", md)
        self.assertIn("## Wallets", notes.notes_markdown(self.app.db))


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = App(Config(data={}), DB(":memory:"), transport=FixtureTransport())
        cls.httpd = serve(cls.app, "127.0.0.1", 0, block=False)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def req(self, path, body=None, method=None):
        r = urllib.request.Request(self.base + path, data=json.dumps(body).encode() if body is not None else None,
                                   method=method or ("POST" if body is not None else "GET"), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def test_crud_and_export_over_http(self):
        c, _, b = self.req("/api/note", {"kind": "wallet", "subject": SOL, "note": "watch dev", "tags": "dev,rug", "status": "watching"})
        self.assertEqual((c, json.loads(b)["note"]["tags"]), (200, ["dev", "rug"]))
        c, _, b = self.req(f"/api/note?kind=wallet&subject={SOL}")
        self.assertEqual(json.loads(b)["note"]["note"], "watch dev")
        c, _, b = self.req("/api/notes?tag=rug")
        self.assertEqual(len(json.loads(b)["notes"]), 1)
        self.assertEqual(self.req("/api/note", {"kind": "wallet", "subject": "bad"})[0], 400)
        c, h, b = self.req("/api/export/wallets?fmt=csv")
        self.assertEqual(c, 200)
        self.assertIn("text/csv", h["Content-Type"])
        self.assertIn("attachment", h["Content-Disposition"])
        self.assertIn(SOL.encode(), b)
        c, h, b = self.req("/api/export/notes?fmt=md")
        self.assertIn(b"## Wallets", b)
        self.assertEqual(self.req("/api/export/wallets?fmt=xml")[0], 400)
        c, _, _ = self.req(f"/api/note?kind=wallet&subject={SOL}", method="DELETE")
        self.assertEqual(c, 200)
        self.assertIsNone(json.loads(self.req(f"/api/note?kind=wallet&subject={SOL}")[2])["note"])


if __name__ == "__main__":
    unittest.main()
