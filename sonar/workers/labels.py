"""Resolusi nama ENS untuk wallet EVM yang dipantau (paus HL, dev watch, fokus). Maks 3 alamat per putaran, dicek ulang tiap 7 hari."""
import logging
import time

from .. import labels
from ..clients.etherscan import EtherscanError
from .base import Worker

log = logging.getLogger("sonar.labels")
RECHECK = 7 * 86400


def resolve_pending(app, limit=3, now=None):
    now = now or time.time()
    db = app.db
    if not (app.cfg.get("etherscan.api_key") or app.cfg.get("etherscan.api_keys")):
        return 0
    addrs = [r["address"] for r in db.q("""SELECT address FROM focus WHERE kind='h' UNION SELECT address FROM dev_watch
                                           UNION SELECT address FROM wallets WHERE watched=1 AND is_bot=0""")]
    done = 0
    for a in addrs:
        if done >= limit:
            break
        if now - db.kv_get(f"ens:{a}", 0) < RECHECK:
            continue
        try:
            name = labels.ens_name(app.etherscan(), a)
        except EtherscanError as e:
            log.info("ENS %s gagal: %s", a, e)
            break  # kemungkinan rate limit/kunci bermasalah: coba lagi putaran berikutnya
        db.kv_set(f"ens:{a}", now)
        if name:
            labels.set_label(db, a, name, "ens", "ens")
        done += 1
    return done


class LabelWorker(Worker):
    name_id = "labels"

    def interval(self):
        return 30

    def tick(self):
        resolve_pending(self.app)
