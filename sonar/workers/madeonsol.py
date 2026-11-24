"""MadeOnSol: peringkat KOL Solana per PnL (7 hari, 30 hari, 180 hari) -> tabel trader_rank (platform "solana_kol") + label nama KOL.
Hemat kuota kunci gratis (200/hari): 3 panggilan per putaran, bawaan tiap 6 jam (12/hari). Nonaktif bawaan; butuh kunci API milikmu."""
import logging
import time

from .. import labels
from ..analysis import rank
from ..clients.madeonsol import MadeOnSolClient, MadeOnSolError, normalize, rows_of
from .base import Worker

log = logging.getLogger("sonar.madeonsol")
PERIODS = (("7d", "pnl_7d"), ("30d", "pnl_30d"), ("180d", "pnl_all"))


def process_madeonsol(app, now=None, fetch=None, force=False):
    now = now or time.time()
    cfg, db = app.cfg.get("madeonsol"), app.db
    if not cfg.get("enabled") or not cfg.get("api_key"):
        return {"skipped": "disabled"}
    if not force and now - db.kv_get("mos_last", 0) < float(cfg.get("poll_hours", 6)) * 3600:
        return {"skipped": "interval"}
    cl = MadeOnSolClient(cfg.get("api_key"), app._mos_http)
    fetch = fetch or cl.leaderboard_raw
    sol_usd, _ = app.native_price(101)
    per, sample, err = {}, None, None
    for period, col in PERIODS:
        try:
            raw = fetch(period, int(cfg.get("limit", 50)))
        except Exception as e:  # noqa: BLE001 - satu periode gagal: jalan terus dengan yang lain
            err = f"{type(e).__name__}: {e}"[:200]
            log.info("madeonsol %s gagal: %s", period, e)
            continue
        rs = rows_of(raw)
        if rs and sample is None:
            sample = sorted(rs[0].keys())[:20]                     # bantu mendiagnosis bila nama kolom tidak dikenali
        per[col] = normalize(raw, sol_usd)
    db.kv_set("mos_last", now)
    db.kv_set("mos_status", {"ts": now, "error": err, "sample_keys": sample, "counts": {c: len(v) for c, v in per.items()}})
    n = rank.save_madeonsol(db, per, now) if any(per.values()) else 0
    named = 0
    for rows in per.values():
        for r in rows:
            if r["name"] and labels.set_label(db, r["address"], f"KOL {r['name']}", "kol", "import", overwrite_equal=False):
                named += 1
    return {"rows": n, "named": named, "error": err}


class MadeOnSolWorker(Worker):
    name_id = "madeonsol"

    def interval(self):
        return 900

    def tick(self):
        process_madeonsol(self.app)
