"""Backtest sederhana: catat harga saat paus MEMBUKA/MENAMBAH/MEMBALIK posisi, lalu ukur hasilnya 1 jam, 24 jam, 7 hari.

Pertanyaan yang dijawab: "kalau saya ikut arah paus saat event itu, rata-rata untung atau rugi?"
Hasil = persen perubahan harga tengah (allMids) searah posisi paus; tanpa biaya, slippage, atau leverage.
Harga dasar = harga tengah saat event terdeteksi (bisa tertinggal sampai satu interval polling), bukan harga fill paus.
Bukan saran finansial: hasil masa lalu tidak menjamin masa depan.
"""
import statistics
import time

HORIZONS = (("1h", 3600), ("24h", 86400), ("7d", 604800))
ENTRY_TYPES = ("OPEN", "INCREASE", "FLIP")


def record_entries(app, address, events, ids, now):
    """Dipanggil dari worker saat event baru dibuat; menyimpan harga dasar untuk event arah masuk."""
    for ev, i in zip(events, ids):
        if ev["type"] not in ENTRY_TYPES:
            continue
        base = (app.mids or {}).get(ev["coin"]) or ev.get("entry_px")
        if base:
            app.db.add_outcome(i, address, ev["coin"], ev["side"], ev["type"], now, float(base))


def process_outcomes(app, now=None):
    """Isi harga/hasil untuk horizon yang sudah jatuh tempo. Horizon yang terlewat jauh (server mati) ditandai selesai tanpa hasil."""
    now = now or time.time()
    mids = app.mids or {}
    n = 0
    for r in app.db.q("SELECT * FROM event_outcomes WHERE done<7 ORDER BY ts LIMIT 500"):
        sign = 1.0 if r["side"] == "LONG" else -1.0
        upd, done = {}, r["done"]
        for bit, (name, h) in enumerate(HORIZONS):
            flag = 1 << bit
            due = r["ts"] + h
            if done & flag or now < due:
                continue
            px = mids.get(r["coin"])
            tol = max(900.0, 0.1 * h)
            if now - due > tol:
                done |= flag  # terlambat: harga sekarang tidak mewakili horizon itu
            elif px:
                upd[f"p_{name}"] = px
                upd[f"r_{name}"] = sign * (px / r["base_px"] - 1.0) * 100.0
                done |= flag
        if done != r["done"]:
            upd["done"] = done
            app.db.exec("UPDATE event_outcomes SET " + ",".join(f"{k}=?" for k in upd) + " WHERE event_id=?",
                        (*upd.values(), r["event_id"]))
            n += 1
    return n


def _stats(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return {"n": 0, "hit_rate": None, "avg": None, "median": None}
    return {"n": len(vals), "hit_rate": round(sum(1 for v in vals if v > 0) / len(vals), 4),
            "avg": round(sum(vals) / len(vals), 4), "median": round(statistics.median(vals), 4)}


def _by(rows, keyfn):
    groups = {}
    for r in rows:
        groups.setdefault(keyfn(r), []).append(r)
    return groups


def summarize(app, include_bots=False):
    db = app.db
    rows = db.q("""SELECT o.*, w.is_bot, w.label, w.display_name, q.score, q.grade
                   FROM event_outcomes o LEFT JOIN wallets w ON w.address=o.address
                   LEFT JOIN wallet_quality q ON q.address=o.address ORDER BY o.ts DESC""")
    if not include_bots:
        rows = [r for r in rows if not r["is_bot"]]
    hz = [n for n, _ in HORIZONS]
    per = lambda rs: {h: _stats([r[f"r_{h}"] for r in rs]) for h in hz}
    by_grade = {g: {"n_events": len(rs), **{"h": per(rs)}} for g, rs in
                sorted(_by(rows, lambda r: r["grade"] or "?").items())}
    by_type = {t: {"n_events": len(rs), "h": per(rs)} for t, rs in _by(rows, lambda r: r["type"]).items()}
    whales = []
    for addr, rs in _by(rows, lambda r: r["address"]).items():
        w = rs[0]
        whales.append({"address": addr, "name": w["label"] or w["display_name"] or "", "score": w["score"],
                       "grade": w["grade"] or "?", "n_events": len(rs), "h": per(rs)})
    whales.sort(key=lambda x: (-x["n_events"], x["address"]))
    return {
        "n_events": len(rows), "horizons": hz,
        "pending": {h: sum(1 for r in rows if r[f"r_{h}"] is None and not (r["done"] >> i) & 1)
                    for i, h in enumerate(hz)},
        "overall": per(rows), "by_grade": by_grade, "by_type": by_type, "by_whale": whales[:25],
        "recent": [{k: r[k] for k in ("event_id", "address", "coin", "side", "type", "ts", "base_px", "r_1h", "r_24h", "r_7d", "grade", "label", "display_name")}
                   for r in rows[:30]],
    }
