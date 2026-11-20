import json
import unittest
import urllib.error
import urllib.request

from sonar import labels
from sonar.app import App
from sonar.clients.etherscan import EtherscanError
from sonar.config import Config
from sonar.db import DB
from sonar.fixtures import FixtureTransport
from sonar.keccak import keccak256, namehash
from sonar.web.server import serve
from sonar.workers.alerts import process_alerts
from sonar.workers.labels import resolve_pending
from tests.helpers import make_app
from tests.test_alerts_web import TG

A = "0x" + "ab" * 20
B = "0x" + "cd" * 20
SOL = "S" * 44
RESOLVER = "0x" + "11" * 20
T0 = 1_700_000_000


def word(addr):
    return "0x" + "0" * 24 + addr[2:]


def abi_string(s):
    b = s.encode()
    return "0x" + (32).to_bytes(32, "big").hex() + len(b).to_bytes(32, "big").hex() + b.ljust(32 * ((len(b) + 31) // 32), b"\0").hex()


class FakeES:
    """Meniru registry + resolver ENS lewat eth_call: alamat -> nama (reverse) dan nama -> alamat (forward)."""
    def __init__(self, reverse, forward):
        self.rev = {namehash(a[2:] + ".addr.reverse").hex(): n for a, n in reverse.items()}
        self.fwd = {namehash(n).hex(): a for n, a in forward.items()}
        self.calls = 0

    def eth_call(self, chain, to, data):
        self.calls += 1
        sel, node = data[:10], data[10:]
        if sel == "0x0178b8bf":                                # registry.resolver(node)
            return word(RESOLVER) if node in self.rev or node in self.fwd else "0x" + "0" * 64
        if sel == "0x691f3431":                                # resolver.name(node)
            return abi_string(self.rev[node])
        if sel == "0x3b3b57de":                                # resolver.addr(node)
            return word(self.fwd[node])
        raise EtherscanError("selector tak dikenal")


class KeccakTests(unittest.TestCase):
    def test_known_vectors(self):
        self.assertEqual(keccak256(b"").hex(), "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470")
        self.assertEqual(keccak256(b"abc").hex(), "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45")
        self.assertEqual(namehash("").hex(), "00" * 32)
        self.assertEqual(namehash("eth").hex(), "93cdeb708b7545dc668eb9280176169d1c33cfd8ed6f04690a0bcc88a93fc4ae")
        self.assertEqual(len(keccak256(b"x" * 500)), 32)       # lintas beberapa blok 136 byte


class LabelStoreTests(unittest.TestCase):
    def test_priority_never_downgrades(self):
        app, _ = make_app()
        db = app.db
        self.assertTrue(labels.set_label(db, A, "Foo dev cluster", "cluster", "derived"))
        self.assertTrue(labels.set_label(db, A.upper().replace("0X", "0x"), "vitalik.eth", "ens", "ens"))   # alamat dinormalisasi
        self.assertTrue(labels.set_label(db, A, "My friend", "whale", "user"))
        self.assertFalse(labels.set_label(db, A, "vitalik.eth", "ens", "ens"))
        self.assertFalse(labels.set_label(db, A, "Foo dev cluster", "cluster", "derived"))
        self.assertEqual(labels.name_of(db, A), "My friend")
        self.assertFalse(labels.set_label(db, "bukan-alamat", "x"))
        self.assertFalse(labels.set_label(db, A, "   "))

    def test_import_text_formats_and_errors(self):
        app, _ = make_app()
        txt = f"address,name,kind\n{A}, Wintermute ,mm\n{SOL};Some Fund;fund\n# komentar\n{B}\tBinance 14\tcex\nngawur,xx\n{B},Binance 14 baru,aneh"
        r = labels.import_text(app.db, txt)
        self.assertEqual(r["added"], 4)
        self.assertEqual(r["skipped"], 2)                                        # baris judul + baris ngawur
        self.assertEqual(len(r["errors"]), 1)                                    # judul tidak dilaporkan sebagai galat
        self.assertEqual(labels.label_of(app.db, A)["kind"], "mm")
        self.assertEqual(labels.label_of(app.db, B)["kind"], "other")            # jenis tak dikenal -> other
        self.assertEqual(labels.name_of(app.db, SOL), "Some Fund")                # base58 tidak di-lowercase

    def test_import_does_not_override_user_label(self):
        app, _ = make_app()
        labels.set_label(app.db, A, "Mine", "whale", "user")
        r = labels.import_text(app.db, f"{A},Other name,cex")
        self.assertEqual((r["added"], r["skipped"]), (0, 1))
        self.assertEqual(labels.name_of(app.db, A), "Mine")

    def test_derive_cluster_marks_deployer_and_members(self):
        app, _ = make_app()
        labels.derive_cluster(app.db, [A, B], "PEPE", deployer=A)
        self.assertEqual(labels.name_of(app.db, A), "PEPE deployer")
        self.assertEqual(labels.name_of(app.db, B), "PEPE dev cluster")


class EnsTests(unittest.TestCase):
    def test_verified_name_accepted(self):
        es = FakeES({A: "vitalik.eth"}, {"vitalik.eth": A})
        self.assertEqual(labels.ens_name(es, A), "vitalik.eth")

    def test_spoofed_reverse_record_rejected(self):
        es = FakeES({A: "vitalik.eth"}, {"vitalik.eth": B})     # nama menunjuk ke alamat lain -> palsu
        self.assertIsNone(labels.ens_name(es, A))
        self.assertIsNone(labels.ens_name(FakeES({}, {}), A))   # tanpa resolver

    def test_non_ascii_or_non_eth_names_rejected(self):
        for bad in ("vitаlik.eth", "evil<b>.eth", "foo.xyz"):  # huruf Kiril, HTML, TLD lain
            es = FakeES({A: bad}, {bad: A})
            self.assertIsNone(labels.ens_name(es, A), bad)

    def test_worker_resolves_labels_and_rechecks_weekly(self):
        app, _ = make_app()
        app.db.add_manual_wallet(A)
        es = FakeES({A: "whale.eth"}, {"whale.eth": A})
        app.etherscan = lambda: es
        self.assertEqual(resolve_pending(app, now=T0), 1)
        self.assertEqual(labels.name_of(app.db, A), "whale.eth")
        n = es.calls
        self.assertEqual(resolve_pending(app, now=T0 + 1000), 0)          # belum 7 hari
        self.assertEqual(es.calls, n)
        self.assertEqual(resolve_pending(app, now=T0 + 8 * 86400), 1)

    def test_worker_stops_on_etherscan_error_and_needs_key(self):
        app, _ = make_app()
        app.db.add_manual_wallet(A)
        app.db.add_manual_wallet(B)

        class Bad:
            def eth_call(self, *a):
                raise EtherscanError("rate limit")
        app.etherscan = lambda: Bad()
        self.assertEqual(resolve_pending(app), 0)
        self.assertEqual(app.db.kv_get(f"ens:{A}", 0), 0)             # gagal tidak ditandai sudah dicek
        app.cfg.update({"etherscan": {"api_key": ""}}, save=False)
        self.assertEqual(resolve_pending(app), 0)


class DisplayTests(unittest.TestCase):
    def test_whale_alert_and_dev_alert_show_owner(self):
        app, tr = make_app(TG)
        app.cfg.update({"telegram": {"max_per_minute": 50}}, save=False)
        labels.set_label(app.db, A, "Wintermute", "mm", "import")
        app.db.add_event({"kind": "HL", "type": "OPEN", "address": A, "coin": "BTC", "side": "LONG", "size": 1, "notional": 2e6, "entry_px": 1,
                          "leverage": 3, "liq_px": None, "upnl": 0, "title": "t", "ts": 1000, "dedupe_key": "w1"})
        app.db.add_event({"kind": "DEV", "type": "DEV_SELL", "address": B, "coin": "T", "ts": 1000, "dedupe_key": "d1", "title": "t",
                          "detail": {"contract": "0x" + "9" * 40, "chain": 8453, "pct": 12.0}})
        labels.set_label(app.db, B, "TOK deployer", "dev", "derived")
        process_alerts(app, now=1010)
        texts = [m["text"] for m in tr.telegram_sent]
        self.assertTrue(any("<b>Wintermute</b>" in t for t in texts))
        self.assertTrue(any("<b>TOK deployer</b>" in t for t in texts))

    def test_whales_api_rows_include_owner(self):
        app, _ = make_app()
        app.db.add_manual_wallet(A)
        labels.set_label(app.db, A, "Jump", "mm", "import")
        from sonar import services
        self.assertEqual([w["owner"] for w in services.whales(app)], ["Jump"])
        self.assertEqual(services.whale_detail(app, A)["wallet"]["owner"], "Jump")


class LabelApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = App(Config(data={}), DB(":memory:"), transport=FixtureTransport())
        cls.httpd = serve(cls.app, "127.0.0.1", 0, block=False)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def req(self, path, method="GET", body=None):
        r = urllib.request.Request(self.base + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                                   headers={"Content-Type": "application/json"} if method != "GET" else {})
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_add_import_search_remove(self):
        self.assertEqual(self.req("/api/labels", "POST", {"address": "x", "name": "n"})[0], 400)
        self.assertEqual(self.req("/api/labels", "POST", {"address": A, "name": ""})[0], 400)
        self.assertEqual(self.req("/api/labels", "POST", {"address": A, "name": "Alpha", "kind": "whale"})[0], 200)
        r = self.req("/api/labels/import", "POST", {"text": f"{B},Beta,cex"})[1]
        self.assertEqual(r["added"], 1)
        d = self.req("/api/labels")[1]
        self.assertEqual(d["total"], 2)
        self.assertEqual([x["name"] for x in self.req("/api/labels?q=beta")[1]["labels"]], ["Beta"])
        self.assertEqual(self.req("/api/labels/" + A, "DELETE")[0], 200)
        self.assertEqual(self.req("/api/labels")[1]["total"], 1)
        self.assertEqual(self.req("/api/labels/lookup", "POST", {"address": SOL})[0], 400)


if __name__ == "__main__":
    unittest.main()
