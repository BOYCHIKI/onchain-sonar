import base64
import unittest

from sonar import sns
from sonar.config import Config
from sonar.db import DB
from sonar.workers.labels import resolve_pending_sol

OWNER = "Fw1ETanDZafof7xEULsnq9UY6o71Tpds89tNwPkWLb1v"
ROOT = "58PwtjSDuFHuUkYjH9BYnnQKHfwo9reZhC2zMJv9JPkx"


def reverse_data(label):
    b = label.encode()
    return b"\x00" * 96 + len(b).to_bytes(4, "little") + b


class FakeSC:
    """RPC palsu: peta alamat -> byte akun (None = tidak ada)."""

    def __init__(self, accounts):
        self.accounts, self.calls = accounts, 0

    def _rpc(self, method, params):
        self.calls += 1
        raw = self.accounts.get(params[0])
        return {"value": None} if raw is None else {"value": {"data": [base64.b64encode(raw).decode(), "base64"]}}


class SnsTests(unittest.TestCase):
    def test_base58_roundtrip_and_pda_known_values(self):
        raw = sns.b58decode(ROOT)
        self.assertEqual(sns.b58encode(raw), ROOT)
        self.assertEqual(len(raw), 32)
        self.assertEqual(sns.domain_key("bonfida"), "Crf8hzfthWGbGbLTVCiqRqV5MVnbpHB1L9KQMd6gsinb")     # alamat akun bonfida.sol yang dikenal publik
        self.assertFalse(sns.on_curve(raw))                                                              # PDA bukan titik kurva

    def test_parsers(self):
        key = sns.b58decode(sns.domain_key("alice"))
        self.assertEqual(sns.parse_favourite(b"\x04" + key), sns.domain_key("alice"))
        self.assertIsNone(sns.parse_favourite(b"\x04"))
        self.assertEqual(sns.parse_reverse(reverse_data("alice")), "alice")
        self.assertIsNone(sns.parse_reverse(b"\x00" * 90))

    def test_primary_domain_requires_ownership_and_ascii(self):
        dom = sns.domain_key("alice")
        fav = b"\x04" + sns.b58decode(dom)
        owner_acc = b"\x00" * 32 + sns.b58decode(OWNER) + b"\x00" * 41
        accounts = {sns.favourite_key(OWNER): fav, dom: owner_acc, sns.reverse_key(dom): reverse_data("alice")}
        self.assertEqual(sns.primary_domain(FakeSC(accounts), OWNER), "alice.sol")
        other = "11111111111111111111111111111112"
        accounts[dom] = b"\x00" * 32 + sns.b58decode(other) + b"\x00" * 41                              # domain milik orang lain: tolak
        self.assertIsNone(sns.primary_domain(FakeSC(accounts), OWNER))
        accounts[dom] = owner_acc
        accounts[sns.reverse_key(dom)] = reverse_data("alïce")                                      # bukan ASCII: tolak
        self.assertIsNone(sns.primary_domain(FakeSC(accounts), OWNER))
        self.assertIsNone(sns.primary_domain(FakeSC({}), OWNER))                                         # tanpa nama utama

    def test_worker_labels_wallet_and_rechecks_weekly(self):
        class App:
            pass
        a = App()
        a.db, a.cfg = DB(), Config()
        a.db.exec("INSERT INTO sol_watch(address,label,added_at) VALUES(?,?,1)", (OWNER, ""))
        dom = sns.domain_key("alice")
        accounts = {sns.favourite_key(OWNER): b"\x04" + sns.b58decode(dom), dom: b"\x00" * 32 + sns.b58decode(OWNER) + b"\x00" * 41,
                    sns.reverse_key(dom): reverse_data("alice")}
        sc = FakeSC(accounts)
        a.solana = lambda: sc
        self.assertEqual(resolve_pending_sol(a, now=10_000_000.0), 1)
        row = a.db.one("SELECT name, source FROM labels WHERE address=?", (OWNER,))
        self.assertEqual((row["name"], row["source"]), ("alice.sol", "ens"))
        calls = sc.calls
        self.assertEqual(resolve_pending_sol(a, now=10_001_000.0), 0)                                          # belum 7 hari: tidak dicek ulang
        self.assertEqual(sc.calls, calls)


if __name__ == "__main__":
    unittest.main()
