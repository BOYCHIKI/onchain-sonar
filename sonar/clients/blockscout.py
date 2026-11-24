"""Klien Blockscout (API publik tanpa kunci) untuk transfer token ERC-20 sebuah dompet EVM.

  GET {base}/api/v2/addresses/{addr}/token-transfers?type=ERC-20   (terbaru dulu)
Hanya data publik di rantai; jaringan yang didukung: Ethereum (1) dan Base (8453).
"""
import calendar
import time

BASES = {1: "https://eth.blockscout.com", 8453: "https://base.blockscout.com"}


def _ts(s):
    try:
        return calendar.timegm(time.strptime(str(s)[:19], "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, TypeError):
        return 0


def _amount(total, token):
    try:
        dec = int(total.get("decimals") or token.get("decimals") or 0)
        return int(total.get("value") or 0) / (10 ** dec if dec else 1)
    except (ValueError, TypeError):
        return 0.0


class BlockscoutClient:
    def __init__(self, http):
        self.http = http

    def token_transfers(self, chain, address):
        """Transfer ERC-20 terbaru dinormalisasi: [{hash, ts, symbol, token, amount, dir, other, log}], lama -> baru."""
        base = BASES.get(int(chain))
        if not base:
            raise ValueError("jaringan EVM tidak didukung")
        r = self.http.get(f"{base}/api/v2/addresses/{address}/token-transfers?type=ERC-20", headers={"Accept": "application/json"})
        items = (r.data or {}).get("items") or [] if isinstance(r.data, dict) else []
        me, out = address.lower(), []
        for x in items:
            t, to, fr = x.get("token") or {}, x.get("to") or {}, x.get("from") or {}
            incoming = (to.get("hash") or "").lower() == me
            other = fr if incoming else to
            out.append({"hash": (x.get("transaction_hash") or x.get("tx_hash") or ""), "ts": _ts(x.get("timestamp")), "symbol": t.get("symbol") or "?",
                        "token": t.get("address_hash") or t.get("address") or "", "amount": _amount(x.get("total") or {}, t), "dir": "IN" if incoming else "OUT",
                        "other": other.get("ens_domain_name") or other.get("hash") or "", "log": x.get("log_index", 0)})
        out.sort(key=lambda z: z["ts"])
        return out
