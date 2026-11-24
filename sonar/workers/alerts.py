"""Worker alert Telegram: ambang notional, dedupe, rate-limit, thread per posisi paus (reply/edit), notifikasi senyap
untuk prioritas rendah, dan deteksi ticker kembar pada radar meme."""
import json
import logging
import time

from .. import focus, labels, tgbuttons
from ..texts import history_line, telegram_text
from .base import Worker

log = logging.getLogger("sonar.alerts")
SILENT_FLAGS = {"no_sells", "fake_liq"}  # token meme dengan bendera ini tetap dikabarkan, tetapi tanpa bunyi


def _lang(app):
    return app.cfg.get("telegram.lang", "id")


def check_dup(app, ev):
    """Ticker kembar (peluncuran tiruan): simbol sama, chain sama, kontrak BERBEDA dalam jendela waktu. Mengembalikan
    {contract, minutes} dari kemunculan pertama, atau None. Simbol pendek (< 3 huruf) diabaikan agar tak salah tandai."""
    d = ev.get("detail") or {}
    if ev["kind"] != "SIGNAL" or d.get("source") != "meme_new":
        return None
    sym, chain, contract = str(d.get("ticker") or "").strip().lower(), str(d.get("chain") or ""), d.get("contract")
    if len(sym) < 3 or not contract:
        return None
    now = ev["ts"]
    window = float(app.cfg.get("telegram.dup_window_min", 30)) * 60
    seen = [x for x in app.db.kv_get("tg_syms", []) if 0 <= now - x["ts"] <= window]
    first = next((x for x in seen if x["sym"] == sym and x["chain"] == chain and x["contract"] != contract), None)
    if not any(x["sym"] == sym and x["chain"] == chain and x["contract"] == contract for x in seen):
        seen.append({"sym": sym, "chain": chain, "contract": contract, "ts": now})
    app.db.kv_set("tg_syms", seen[-300:])
    return {"contract": first["contract"], "minutes": max(1, round((now - first["ts"]) / 60))} if first else None


def dev_ctx(app, ev):
    """Konteks token untuk alert DEV: nama, umur sejak peluncuran, level risiko (Solana)."""
    d, db = ev.get("detail") or {}, app.db
    try:
        if d.get("mint"):
            r = db.one("SELECT name, created_ts, risk, level FROM sol_tokens WHERE mint=?", (d["mint"],))
            born = r and r["created_ts"]
        elif d.get("token_id"):
            r = db.one("SELECT name, launch_ts FROM tokens WHERE id=?", (d["token_id"],))
            born = r and r["launch_ts"]
        else:
            return None
        if not r:
            return None
        out = {"name": (r["name"] or "").strip(), "age": max(0, ev["ts"] - born) if born else None}
        if "level" in r.keys() and r["level"]:
            out.update(level=r["level"], risk=r["risk"])
        return out
    except Exception as e:  # noqa: BLE001 - konteks hanya pemanis; alert tetap terkirim
        log.info("konteks dev gagal: %s", e)
        return None


def is_silent(app, ev, quality, is_focus=False):
    """Alert prioritas rendah: pesan tetap masuk tetapi tidak membunyikan/menggetarkan HP. Wallet fokus tidak pernah senyap."""
    if is_focus:
        return False
    c = app.cfg.get("telegram")
    if ev["kind"] == "HL":
        s, u = c.get("silent_below_score", 0), c.get("silent_below_usd", 0)
        if s and quality and quality.get("score") is not None and quality["score"] < s:
            return True
        if u and (ev.get("notional") or 0) < u:
            return True
    if ev["kind"] == "SIGNAL":
        d = ev.get("detail") or {}
        if d.get("source") in ("meme_new", "meme_spike") and SILENT_FLAGS & set(d.get("flags") or []):
            return True
    return False


def _deliver(app, tg, ev, label, extra=None):
    """Posisi paus = satu thread (dompet+koin). Mode "reply" (default): OPEN/FLIP membuka thread, INCREASE/REDUCE/CLOSE dikirim sebagai
    pesan BARU yang membalas pesan pertama (berbunyi, tetap menyambung). Mode "edit": pesan pertama diedit di tempat (tanpa bunyi)."""
    db, rate, lang = app.db, app.cfg.get("idr_rate"), _lang(app)
    q = db.one("SELECT score, grade FROM wallet_quality WHERE address=?", (ev.get("address"),)) if ev["kind"] == "HL" else None
    silent = is_silent(app, ev, q, bool((extra or {}).get("focus")))
    try:
        mk = tgbuttons.markup(app, ev, lang)
    except Exception as e:  # noqa: BLE001 - tombol hanya pelengkap
        log.info("tombol gagal: %s", e)
        mk = None
    if ev["kind"] != "HL":
        tg.send(telegram_text(ev, label, rate, lang=lang, extra=extra), silent=silent, markup=mk)
        return
    key = (ev["address"], ev["coin"])
    mode = app.cfg.get("telegram.thread_mode", "reply")
    th = db.one("SELECT * FROM tg_threads WHERE address=? AND coin=?", key)
    hist = json.loads(th["history"]) if th else []
    if ev["type"] in ("OPEN", "FLIP"):
        th, hist = None, []  # posisi baru -> thread baru
    hist.append(history_line(ev, lang))
    root = None
    if th and ev["type"] in ("INCREASE", "REDUCE", "CLOSE"):
        if mode == "edit":
            try:
                tg.edit(th["message_id"], telegram_text(ev, label, rate, hist, q, lang, extra), markup=mk)
                root = th["message_id"]
            except Exception as e:  # pesan hilang/tidak bisa diedit -> kirim baru
                log.info("edit gagal (%s), kirim pesan baru", e)
        else:
            tg.send(telegram_text(ev, label, rate, None, q, lang, extra), reply_to=th["message_id"], silent=silent, markup=mk)
            root = th["message_id"]
    if root is None:
        root = ((tg.send(telegram_text(ev, label, rate, hist if mode == "edit" else None, q, lang, extra), silent=silent, markup=mk) or {}).get("result") or {}).get("message_id")
    if ev["type"] == "CLOSE" or root is None:
        db.exec("DELETE FROM tg_threads WHERE address=? AND coin=?", key)
    else:
        db.exec("INSERT OR REPLACE INTO tg_threads VALUES(?,?,?,?)", (key[0], key[1], root, json.dumps(hist[-20:])))


def process_alerts(app, now=None):
    now = now or time.time()
    db, cfg = app.db, app.cfg
    tg = app.telegram()
    rows = db.q("SELECT * FROM events WHERE alerted=0 ORDER BY id LIMIT 50")
    sent = 0
    for ev in rows:
        ev["detail"] = json.loads(ev["detail"] or "{}")
        mark = lambda v: db.exec("UPDATE events SET alerted=? WHERE id=?", (v, ev["id"]))
        if not tg.configured or now - ev["ts"] > 3600:
            mark(2)
            continue
        foc = ev["kind"] in ("HL", "SOLW") and focus.is_focus(db, ev.get("address"))
        if ev["kind"] == "HL" and not foc and focus.is_muted(db, ev.get("address")):
            mark(2)  # dibisukan lewat tombol Telegram
            continue
        minq = cfg.get("telegram.min_quality", 0)
        if ev["kind"] == "HL" and minq and not foc:
            q = db.one("SELECT score FROM wallet_quality WHERE address=?", (ev["address"],))
            if not q or q["score"] is None or q["score"] < minq:
                mark(2)  # paus belum/kurang berkualitas menurut skor -> tidak di-alert
                continue
        ok = (foc and ev["kind"] in ("HL", "SOLW")) or ((ev["kind"] == "HL" and (ev["notional"] or 0) >= cfg.get("telegram.min_notional_usd"))
              or (ev["kind"] == "SIGNAL" and cfg.get("telegram.kirim_sinyal"))
              or (ev["kind"] == "DEV" and cfg.get("telegram.kirim_dev"))
              or (ev["kind"] == "EVMW" and cfg.get("telegram.kirim_sol"))
              or (ev["kind"] == "SOLW" and cfg.get("telegram.kirim_sol") and (ev["notional"] or 0) >= cfg.get("solana.min_alert_usd")))
        key = ev["dedupe_key"] or str(ev["id"])
        if not ok or db.one("SELECT 1 AS x FROM alert_log WHERE dedupe_key=?", (key,)):
            mark(2)
            continue
        recent = db.one("SELECT COUNT(*) AS n FROM alert_log WHERE ts>?", (now - 60,))["n"]
        if recent >= cfg.get("telegram.max_per_minute"):
            break  # biarkan menunggu putaran berikutnya (rate limit)
        w = db.one("SELECT label, display_name FROM wallets WHERE address=?", (ev["address"],)) or {}
        try:
            _deliver(app, tg, ev, w.get("label") or w.get("display_name") or labels.name_of(db, ev.get("address")), {"owner": labels.name_of(db, ev.get("address")), "focus": foc, "dup": check_dup(app, ev), "tok": dev_ctx(app, ev) if ev["kind"] == "DEV" else None})
            db.exec("INSERT OR REPLACE INTO alert_log VALUES(?,?)", (key, now))
            mark(1)
            sent += 1
        except Exception as e:
            log.warning("kirim Telegram gagal: %s", e)
            mark(3)
    db.exec("DELETE FROM alert_log WHERE ts<?", (now - 7 * 86400,))
    return sent


class AlertWorker(Worker):
    name_id = "alerts"

    def interval(self):
        return 5

    def tick(self):
        process_alerts(self.app)
