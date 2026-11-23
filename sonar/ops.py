"""Keandalan harian: backup database (aman saat Sonar berjalan) dan pemantauan kesehatan (jeda mati, worker yang terus gagal).
Backup memakai API online-backup SQLite (konsisten walau ada penulisan), diperiksa dengan quick_check, dikompres gzip, dan dirotasi.
Pemantauan tidak bisa memberi tahu SAAT Sonar mati (prosesnya sendiri yang mati); ia memberi tahu begitu Sonar hidup lagi dan
memberi peringatan bila worker gagal beruntun. config.json (berisi key) sengaja TIDAK ikut dibackup."""
import glob
import gzip
import html
import logging
import os
import shutil
import sqlite3
import time

log = logging.getLogger("sonar.ops")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREFIX = "sonar-"

TX = {
    "en": {"down": "⚠️ <b>SONAR WAS OFFLINE</b>\nNo data or alerts between {a} and {b} (≈ {m} min). It is running again.",
           "fail": "⚠️ <b>WORKER FAILING</b>\n<b>{n}</b> has failed {k} times in a row.\n<code>{e}</code>",
           "ok": "✅ <b>{n}</b> recovered.", "nfa": "NFA&DYOR"},
    "id": {"down": "⚠️ <b>SONAR SEMPAT MATI</b>\nTidak ada data atau alert antara {a} dan {b} (≈ {m} menit). Sekarang sudah jalan lagi.",
           "fail": "⚠️ <b>WORKER BERMASALAH</b>\n<b>{n}</b> gagal {k} kali beruntun.\n<code>{e}</code>",
           "ok": "✅ <b>{n}</b> pulih.", "nfa": "NFA&DYOR"},
}


# ------------------------------------------------------------------ backup
def already_running(host, port, timeout=1.0):
    """True bila sudah ada Sonar/layanan yang menjawab di host:port (mencegah dua instance: alert ganda & konflik polling Telegram)."""
    import socket
    h = "127.0.0.1" if host in ("0.0.0.0", "", "localhost") else host
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        return s.connect_ex((h, int(port))) == 0


def backup_dir(cfg):
    d = cfg.get("backup.dir", "backups")
    return d if os.path.isabs(d) else os.path.join(ROOT, d)


def list_backups(cfg):
    return sorted(glob.glob(os.path.join(backup_dir(cfg), PREFIX + "*.db.gz")))


def run_backup(app, now=None):
    """Salin DB hidup ke file .db.gz bertanggal. Mengembalikan {path, bytes, check} atau None (DB memori / dimatikan)."""
    path = getattr(app.db, "path", None)
    if not path or path == ":memory:":
        return None
    now = now or time.time()
    out_dir = backup_dir(app.cfg)
    os.makedirs(out_dir, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M", time.localtime(now))
    tmp, final = os.path.join(out_dir, f"{PREFIX}{stamp}.db.tmp"), os.path.join(out_dir, f"{PREFIX}{stamp}.db.gz")
    src = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
    dst = sqlite3.connect(tmp)
    try:
        src.backup(dst)
        check = dst.execute("PRAGMA quick_check").fetchone()[0]
    finally:
        dst.close()
        src.close()
    if check != "ok":
        os.remove(tmp)
        raise RuntimeError(f"backup gagal diperiksa: {check}")
    with open(tmp, "rb") as f, gzip.open(final + ".part", "wb", compresslevel=6) as g:
        shutil.copyfileobj(f, g)
    os.replace(final + ".part", final)
    os.remove(tmp)
    keep = max(1, int(app.cfg.get("backup.keep", 7)))
    for old in list_backups(app.cfg)[:-keep]:
        os.remove(old)
    app.db.kv_set("backup_last", {"ts": now, "path": final, "bytes": os.path.getsize(final)})
    log.info("backup: %s (%d KB)", final, os.path.getsize(final) // 1024)
    return {"path": final, "bytes": os.path.getsize(final), "check": check}


def backup_due(app, now=None):
    """Sekali sehari, setelah jam lokal backup.hour, bila belum ada backup untuk hari ini."""
    c = app.cfg.get("backup")
    if not c.get("enabled", True):
        return False
    now = now or time.time()
    lt = time.localtime(now)
    if lt.tm_hour < int(c.get("hour", 4)):
        return False
    today = time.strftime("%Y%m%d", lt)
    return not any(os.path.basename(p).startswith(PREFIX + today) for p in list_backups(app.cfg))


# ------------------------------------------------------------------ health
def _send(app, text, silent=False):
    tg = app.telegram()
    if tg.configured:
        tg.send(text, silent=silent)


def heartbeat(app, now=None):
    """Satu detak: catat waktu; bila jeda sejak detak terakhir (sebelum proses ini hidup) melebihi batas, kabarkan sekali."""
    now = now or time.time()
    c = app.cfg.get("health")
    if not c.get("enabled", True):
        return None
    prev = app.db.kv_get("hb_ts")
    first = not getattr(app, "_hb_started", False)
    app._hb_started = True
    app.db.kv_set("hb_ts", now)
    gap = (now - prev) / 60 if prev else 0
    if first and prev and gap >= float(c.get("offline_gap_min", 5)):
        t = TX.get(app.cfg.get("telegram.lang", "en"), TX["en"])
        fmt = lambda ts: time.strftime("%H:%M", time.localtime(ts))
        _send(app, t["down"].format(a=fmt(prev), b=fmt(now), m=round(gap)) + "\n" + t["nfa"])
        return round(gap)
    return None


def check_workers(app, now=None):
    """Peringatkan bila sebuah worker gagal >= health.worker_fails kali beruntun (ulang tiap renotify_hours); kabarkan saat pulih."""
    now = now or time.time()
    c = app.cfg.get("health")
    if not c.get("enabled", True):
        return []
    t = TX.get(app.cfg.get("telegram.lang", "en"), TX["en"])
    notified = app.db.kv_get("health_notified", {})
    out = []
    for w in app.workers:
        st, name = w.status, w.name_id
        if name in ("health", "backup"):
            continue
        if st["fails"] >= int(c.get("worker_fails", 5)):
            if now - notified.get(name, 0) >= float(c.get("renotify_hours", 6)) * 3600:
                err = html.escape((st.get("last_error") or "")[:160])
                _send(app, t["fail"].format(n=name, k=st["fails"], e=err))
                notified[name] = now
                out.append(("fail", name))
        elif st["fails"] == 0 and name in notified:
            _send(app, t["ok"].format(n=name), silent=True)
            notified.pop(name)
            out.append(("ok", name))
    app.db.kv_set("health_notified", notified)
    return out
