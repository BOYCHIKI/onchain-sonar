"""Worker Hyperliquid: refresh leaderboard -> daftar paus; polling clearinghouseState -> diff -> event."""
import logging
import time

from ..analysis import rank
from ..analysis.backtest import record_entries
from ..analysis.positions import diff_positions, looks_like_mm
from ..texts import hl_title
from .base import Worker

log = logging.getLogger("sonar.hl")


def apply_leaderboard(app, rows):
    thr = app.cfg.get("hyperliquid")
    try:
        rank.save_hl(app.db, rows, lambda r: looks_like_mm(r, thr))        # peringkat lintas platform: seluruh leaderboard, bukan hanya yang dipantau
    except Exception as e:  # noqa: BLE001 - pelengkap; jangan ganggu penyaringan whale
        log.info("simpan peringkat gagal: %s", e)
    ok = [r for r in rows
          if r["week_pnl"] >= thr["week_pnl_min"] and r["month_pnl"] > thr["month_pnl_min"]
          and r["account_value"] >= thr["account_value_min"]]
    ok.sort(key=lambda r: -r["week_pnl"])
    ok = ok[: int(thr["max_watched"])]
    keep = set()
    for r in ok:
        bot, why = looks_like_mm(r, thr)
        app.db.upsert_leaderboard_wallet(r, True, bot, why)
        keep.add(r["address"])
    # wallet leaderboard lama yang tidak lolos lagi -> berhenti dipantau (manual tidak disentuh)
    for w in app.db.q("SELECT address FROM wallets WHERE source='leaderboard' AND watched=1"):
        if w["address"] not in keep:
            app.db.exec("UPDATE wallets SET watched=0 WHERE address=?", (w["address"],))
    app.db.prune()
    return len(ok)


def process_state(app, address, state, now=None):
    with app.state_lock:  # polling dan WebSocket tidak boleh menghitung diff yang sama bersamaan
        return _process_state(app, address, state, now)


def _process_state(app, address, state, now=None):
    now = now or time.time()
    db, thr = app.db, app.cfg.get("hyperliquid")
    prev = db.current_positions(address)
    had = db.has_snapshot(address)
    events = []
    if had:
        events = diff_positions(prev, {p["coin"]: p for p in state["positions"]},
                                thr["min_event_notional_usd"], thr["size_change_pct"])
    db.save_state(address, now, state)
    w = db.one("SELECT * FROM wallets WHERE address=?", (address,)) or {}
    if not w.get("is_bot") and len(state["positions"]) >= thr["mm_min_positions"]:
        db.exec("UPDATE wallets SET is_bot=1, bot_reason=? WHERE address=?",
                (f"{len(state['positions'])} posisi terbuka sekaligus", address))
    ids, made = [], []
    for ev in events:
        ev.update(kind="HL", address=address, ts=now, title=hl_title(ev),
                  dedupe_key=f"hl:{address}:{ev['coin']}:{ev['type']}:{int(now * 1000)}")
        i = db.add_event(ev)
        if i:
            ids.append(i)
            made.append(ev)
    record_entries(app, address, made, ids, now)
    return ids


def poll_wallets(app, now=None):
    n = errs = 0
    for w in app.db.watched_wallets():
        try:
            process_state(app, w["address"], app.hyperliquid().clearinghouse_state(w["address"]), now)
            n += 1
        except Exception as e:  # satu dompet error tidak menghentikan yang lain
            errs += 1
            log.warning("poll %s gagal: %s", w["address"], e)
    return n, errs


class HLLeaderboardWorker(Worker):
    name_id = "hl-leaderboard"

    def interval(self):
        return self.app.cfg.get("hyperliquid.leaderboard_refresh_seconds", 3600)

    def tick(self):
        apply_leaderboard(self.app, self.app.hyperliquid().leaderboard())


class HLPollWorker(Worker):
    name_id = "hl-poll"

    def interval(self):
        return self.app.cfg.get("hyperliquid.poll_seconds", 60)

    def tick(self):
        try:
            mids = self.app.hyperliquid().all_mids()
            self.app.mids, self.app.mids_ts = mids, time.time()
            self.app.db.kv_set("mids", {k: mids[k] for k in ("ETH", "BNB", "AVAX", "BTC", "SOL") if k in mids})
        except Exception as e:
            log.debug("allMids gagal: %s", e)
        n, errs = poll_wallets(self.app)
        if errs and not n:
            raise RuntimeError(f"semua {errs} dompet gagal dipoll")
