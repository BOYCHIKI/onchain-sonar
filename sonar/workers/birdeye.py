"""Birdeye (tier gratis): leaderboard wallet Solana berdasarkan PnL terealisasi -> label + daftar kandidat untuk dipantau.
Hemat kuota: 1 panggilan = 25 CU, bawaan 1 kali/hari (~750 CU/bulan dari jatah gratis 30.000) dengan batas anggaran bulanan yang bisa diatur.
Catatan: leaderboard hanya memuat wallet bernilai total >= $100.000 (batas dari Birdeye) dan PnL tinggi bisa saja karena keberuntungan/bot."""
import logging
import time

from .. import labels
from ..analysis import rank
from ..clients.birdeye import CU_LEADERBOARD, BirdeyeError
from .base import Worker

log = logging.getLogger("sonar.birdeye")


def month_key(now):
    return "birdeye_cu:" + time.strftime("%Y-%m", time.gmtime(now))


def usage(db, now=None):
    return db.kv_get(month_key(now or time.time()), 0)


def can_spend(db, cfg, cu, now=None):
    return usage(db, now) + cu <= int(cfg.get("monthly_cu_budget", 25000))


def spend(db, cu, now=None):
    now = now or time.time()
    db.kv_set(month_key(now), usage(db, now) + cu)


def _money(x):
    x = float(x or 0)
    return f"{'+' if x >= 0 else '-'}${abs(x):,.0f}" if abs(x) < 1e4 else f"{'+' if x >= 0 else '-'}${abs(x) / 1e3:,.0f}K" if abs(x) < 1e6 else f"{'+' if x >= 0 else '-'}${abs(x) / 1e6:,.1f}M"


def process_birdeye(app, now=None, force=False):
    now = now or time.time()
    cfg, db = app.cfg.get("birdeye"), app.db
    if not cfg.get("enabled") or not cfg.get("api_key"):
        return {"skipped": "disabled"}
    if not force and now - db.kv_get("birdeye_last", 0) < float(cfg.get("poll_hours", 24)) * 3600:
        return {"skipped": "interval"}
    used, budget = usage(db, now), int(cfg.get("monthly_cu_budget", 25000))
    if not can_spend(db, cfg, CU_LEADERBOARD, now):
        return {"skipped": "budget", "used": used, "budget": budget}
    rows = app.birdeye().leaderboard(cfg.get("sort_by", "realized_pnl"), cfg.get("interval", "7d"), cfg.get("limit", 50),
                                     cfg.get("min_trade", 10), cfg.get("min_volume_usd", 10000))
    spend(db, CU_LEADERBOARD, now)
    db.kv_set("birdeye_last", now)
    top = [{"rank": i + 1, "owner": r["owner"], "total_value": r.get("total_value"), "trade_count": r.get("trade_count"),
            "volume_usd": r.get("volume_usd"), "realized_pnl": r.get("realized_pnl"), "unrealized_pnl": r.get("unrealized_pnl"),
            "interval": cfg.get("interval", "7d"), "ts": now} for i, r in enumerate(rows)]
    db.kv_set("birdeye_top", top)
    rank.save_birdeye(db, rows, cfg.get("interval", "7d"), now)
    n_label = min(len(top), int(cfg.get("label_top", 20)))
    labelled = sum(1 for t in top[:n_label] if labels.set_label(
        db, t["owner"], f"Birdeye #{t['rank']} {t['interval']} {_money(t['realized_pnl'])}", "smart", "birdeye", overwrite_equal=False))
    tracked = 0
    for t in top[:int(cfg.get("track_top", 0))]:                      # opsional, mati bawaan: pantau swap wallet teratas
        try:
            focus_free = db.one("SELECT 1 AS x FROM sol_watch WHERE address=?", (t["owner"],))
            if not focus_free:
                db.exec("INSERT INTO sol_watch(address,label,added_at) VALUES(?,?,?)", (t["owner"], f"Birdeye #{t['rank']}", now))
                tracked += 1
        except Exception as e:  # noqa: BLE001
            log.info("track gagal: %s", e)
    return {"rows": len(top), "labelled": labelled, "tracked": tracked, "used": used + CU_LEADERBOARD, "budget": budget}


class BirdeyeWorker(Worker):
    name_id = "birdeye"

    def interval(self):
        return 600

    def tick(self):
        r = process_birdeye(self.app)
        if r.get("skipped") == "budget":
            log.info("anggaran CU Birdeye bulan ini habis (%s/%s)", r["used"], r["budget"])
