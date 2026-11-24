"""Pantau dompet EVM pilihan (Ethereum/Base): transfer token ERC-20 baru -> event EVMW (IN/OUT). Putaran pertama = baseline (tanpa event).
Transfer masuk dalam jumlah besar sering airdrop/token spam, jadi masuk hanya dicatat, bukan dianggap pembelian. Data publik Blockscout, bisa tertunda."""
import logging
import time

from ..clients.blockscout import BlockscoutClient
from .base import Worker

log = logging.getLogger("sonar.evmwatch")
MAX_NEW = 10      # batas event per dompet per putaran (cegah banjir saat airdrop massal)


def process_evm_wallets(app, now=None, fetch=None):
    now = now or time.time()
    fetch = fetch or BlockscoutClient(app._bs_http).token_transfers
    made = errs = 0
    for w in app.db.q("SELECT * FROM evm_watch"):
        try:
            tr = fetch(w["chain"], w["address"])
            newest = max([t["ts"] for t in tr], default=w["last_ts"])
            if w["initialized"]:
                fresh = [t for t in tr if t["ts"] > w["last_ts"]][-MAX_NEW:]
                for t in fresh:
                    who = w["label"] or w["address"][:8]
                    verb = "MENERIMA" if t["dir"] == "IN" else "MENGIRIM"
                    ev = app.db.add_event({"kind": "EVMW", "type": t["dir"], "address": w["address"], "coin": t["symbol"], "side": None, "size": t["amount"],
                                           "notional": None, "ts": t["ts"] or now,
                                           "title": f"{who} {verb} {t['amount']:,.2f} {t['symbol']} (EVM)",
                                           "detail": {"contract": t["token"], "chain": w["chain"], "hash": t["hash"], "other": t["other"], "label": w["label"]},
                                           "dedupe_key": f"evmw:{t['hash']}:{t['log']}:{w['address']}"})
                    made += 1 if ev else 0
            app.db.exec("UPDATE evm_watch SET last_ts=?, initialized=1 WHERE address=?", (max(newest, w["last_ts"]), w["address"]))
        except Exception as e:  # noqa: BLE001 - satu dompet gagal tidak menghentikan yang lain
            errs += 1
            log.info("dompet EVM %s gagal: %s", w["address"], e)
    return made, errs


class EvmWatchWorker(Worker):
    name_id = "evm-watch"

    def interval(self):
        return 180

    def tick(self):
        process_evm_wallets(self.app)
