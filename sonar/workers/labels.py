"""Resolusi nama ENS (.eth) untuk wallet EVM yang dipantau (paus HL, dev watch, fokus) dan nama .sol (Solana Name Service) untuk dompet Solana
(dev, sniper/bundle, wallet pantau). Maks 3 alamat per putaran, dicek ulang tiap 7 hari."""
import logging
import time

from .. import labels, sns
from ..analysis import walletcat
from ..clients.solana import SolanaError
from ..clients.etherscan import EtherscanError
from .base import Worker

log = logging.getLogger("sonar.labels")
RECHECK = 7 * 86400


def resolve_pending(app, limit=3, now=None):
    now = now or time.time()
    db = app.db
    if not (app.cfg.get("etherscan.api_key") or app.cfg.get("etherscan.api_keys")):
        return 0
    addrs = [r["address"] for r in db.q("""SELECT address FROM focus WHERE kind='h' UNION SELECT address FROM dev_watch UNION SELECT address FROM evm_watch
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


def sol_candidates(db, cap=400):
    """Alamat Solana yang layak diberi nama: wallet pantau, dev yang bermakna, dan wallet sniper/bundle (urut dari yang paling penting)."""
    out = [r["address"] for r in db.q("SELECT address FROM sol_watch")]
    g = walletcat.groups(db, limit=cap)["groups"]
    for cat in ("dev", "bot", "smart", "whale"):
        out += [x["address"] for x in g[cat] if not x["address"].startswith("0x")]
    return list(dict.fromkeys(out))[:cap]


def resolve_pending_sol(app, limit=3, now=None):
    """Nama .sol utama untuk dompet Solana. Berhenti bila RPC membatasi laju (dicoba lagi putaran berikutnya)."""
    now = now or time.time()
    db, done = app.db, 0
    for a in sol_candidates(db):
        if done >= limit:
            break
        if now - db.kv_get(f"sns:{a}", 0) < RECHECK:
            continue
        try:
            name = sns.primary_domain(app.solana(), a)
        except SolanaError as e:
            log.info("SNS %s gagal: %s", a, e)
            break
        db.kv_set(f"sns:{a}", now)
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
        try:
            resolve_pending_sol(self.app)
        except Exception as e:  # noqa: BLE001 - pelengkap, jangan ganggu resolusi ENS
            log.info("nama .sol gagal: %s", e)
