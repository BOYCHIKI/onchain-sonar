import unittest

from sonar import labels
from sonar.analysis import walletcat
from sonar.clients.blockscout import BlockscoutClient
from sonar.config import Config
from sonar.db import DB
from sonar.workers.evmwatch import process_evm_wallets

ADDR = "0xbb2ab5259f7d86be9e955bdc0076607fbbbc31da"


class App:
    def __init__(self):
        self.db = DB()
        self.cfg = Config()


def tr(ts, d="IN", sym="PEPE", h=None, amt=10.0):
    return {"hash": h or f"h{ts}", "ts": ts, "symbol": sym, "token": "0xtoken", "amount": amt, "dir": d, "other": "0xother", "log": 0}


class EvmWatchTests(unittest.TestCase):
    def test_baseline_then_new_transfers_then_no_repeat(self):
        a = App()
        a.db.exec("INSERT INTO evm_watch(address,chain,label,added_at) VALUES(?,1,'requisiem.eth',1)", (ADDR,))
        data = [tr(100), tr(200)]
        fetch = lambda chain, addr: list(data)
        self.assertEqual(process_evm_wallets(a, now=1000, fetch=fetch), (0, 0))                 # baseline: tidak ada event
        self.assertEqual(a.db.one("SELECT COUNT(*) AS n FROM events")["n"], 0)
        data.append(tr(300, "OUT", "WIF", amt=5.0))
        self.assertEqual(process_evm_wallets(a, now=1100, fetch=fetch), (1, 0))
        ev = a.db.q("SELECT kind,type,coin,title FROM events")[0]
        self.assertEqual((ev["kind"], ev["type"], ev["coin"]), ("EVMW", "OUT", "WIF"))
        self.assertIn("requisiem.eth", ev["title"])
        self.assertEqual(process_evm_wallets(a, now=1200, fetch=fetch), (0, 0))                 # tidak mengulang

    def test_one_wallet_failure_does_not_stop_others(self):
        a = App()
        other = "0x" + "11" * 20
        for x in (ADDR, other):
            a.db.exec("INSERT INTO evm_watch(address,chain,label,added_at,initialized,last_ts) VALUES(?,1,'',1,1,0)", (x,))

        def fetch(chain, addr):
            if addr == ADDR:
                raise RuntimeError("429")
            return [tr(50)]
        made, errs = process_evm_wallets(a, now=1000, fetch=fetch)
        self.assertEqual((made, errs), (1, 1))

    def test_burst_is_capped(self):
        a = App()
        a.db.exec("INSERT INTO evm_watch(address,chain,label,added_at,initialized,last_ts) VALUES(?,1,'',1,1,0)", (ADDR,))
        made, _ = process_evm_wallets(a, now=1000, fetch=lambda c, x: [tr(i + 1) for i in range(40)])
        self.assertEqual(made, 10)

    def test_blockscout_normalization(self):
        class H:
            def get(self, url, headers=None):
                return type("R", (), {"data": {"items": [
                    {"transaction_hash": "0xa", "timestamp": "2026-10-19T20:45:11.000000Z", "token": {"symbol": "TENDIE", "address_hash": "0xt", "decimals": "18"},
                     "total": {"value": "42000000000000000000000000", "decimals": "18"}, "from": {"hash": "0xSender"}, "to": {"hash": ADDR.upper().replace("0X", "0x")}, "log_index": 3},
                    {"transaction_hash": "0xb", "timestamp": "2026-10-20T00:00:00.000000Z", "token": {"symbol": "X", "address_hash": "0xx", "decimals": "6"},
                     "total": {"value": "5000000"}, "from": {"hash": ADDR}, "to": {"hash": "0xDest", "ens_domain_name": "dest.eth"}, "log_index": 0}]}})()
        rows = BlockscoutClient(H()).token_transfers(1, ADDR)
        self.assertEqual([r["dir"] for r in rows], ["IN", "OUT"])                                  # lama -> baru, arah dari sisi dompet
        self.assertEqual(rows[0]["amount"], 42_000_000.0)
        self.assertEqual(rows[1]["other"], "dest.eth")
        with self.assertRaises(ValueError):
            BlockscoutClient(H()).token_transfers(137, ADDR)

    def test_ens_name_validation(self):
        self.assertIsNone(labels.ens_address(None, "not-ens"))                                     # bukan .eth
        self.assertIsNone(labels.ens_address(None, "exаmple.eth"))                            # huruf mirip (Cyrillic) ditolak


if __name__ == "__main__":
    unittest.main()
