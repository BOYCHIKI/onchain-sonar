"""Halaman Terminal (Hyperliquid): ringkasan pasar, peta likuidasi dari posisi paus yang dipantau, riwayat OI/funding, dan heatmap order book
yang DIREKAM sendiri (Hyperliquid tidak menyediakan riwayat order book, jadi heatmap kosong di awal dan terisi seiring waktu).
Batasan jujur: peta likuidasi hanya memuat posisi wallet yang Sonar pantau (bukan seluruh pasar); l2Book hanya 20 level per sisi."""
import json
import re
import time

COIN_RE = re.compile(r"^[A-Za-z0-9:_-]{1,24}$")


def valid_coin(c):
    return bool(c and COIN_RE.match(c))


def whale_sides(db):
    """{coin: {long_usd, short_usd, n_long, n_short}} dari posisi wallet manusia yang dipantau."""
    out = {}
    for r in db.q("""SELECT p.coin, p.side, SUM(p.position_value) AS usd, COUNT(*) AS n FROM positions p JOIN wallets w ON w.address=p.address
                     WHERE w.watched=1 AND w.is_bot=0 GROUP BY p.coin, p.side"""):
        d = out.setdefault(r["coin"], {"long_usd": 0.0, "short_usd": 0.0, "n_long": 0, "n_short": 0})
        k = "long" if r["side"] == "LONG" else "short"
        d[k + "_usd"] += r["usd"] or 0.0
        d["n_" + k] += r["n"]
    return out


def overview(db, ctxs, top=30):
    sides = whale_sides(db)
    rows = []
    for coin, c in ctxs.items():
        if not c["mark"] or ":" in coin:       # lewati dex HIP-3 agar daftar fokus pada perp utama
            continue
        chg = (c["mark"] / c["prev"] - 1) * 100 if c["prev"] else 0.0
        w = sides.get(coin, {})
        rows.append({"coin": coin, "mark": c["mark"], "chg24": round(chg, 2), "funding": c["funding"], "apr": round(c["funding"] * 24 * 365 * 100, 1),
                     "oi_usd": c["oi"] * c["mark"], "vol24": c["vol24"], "premium": c["premium"], "whale_long": w.get("long_usd", 0.0), "whale_short": w.get("short_usd", 0.0)})
    rows.sort(key=lambda r: -r["vol24"])
    return rows[:top]


def liq_map(db, coin, mark, span=0.30, bins=60):
    """Sebaran harga likuidasi posisi paus yang dipantau untuk satu koin, dalam rentang +-span dari harga mark."""
    lo, hi = mark * (1 - span), mark * (1 + span)
    width = (hi - lo) / bins
    out = [{"lo": lo + i * width, "hi": lo + (i + 1) * width, "long_usd": 0.0, "short_usd": 0.0, "n": 0} for i in range(bins)]
    n_pos = tot_l = tot_s = 0
    for r in db.q("""SELECT p.side, p.liq_px, p.position_value FROM positions p JOIN wallets w ON w.address=p.address
                     WHERE p.coin=? AND p.liq_px IS NOT NULL AND p.liq_px>0 AND w.watched=1 AND w.is_bot=0""", (coin,)):
        px = r["liq_px"]
        n_pos += 1
        if not (lo <= px < hi):
            continue
        b = out[min(bins - 1, int((px - lo) / width))]
        k = "long_usd" if r["side"] == "LONG" else "short_usd"
        b[k] += r["position_value"] or 0.0
        b["n"] += 1
        if k == "long_usd":
            tot_l += r["position_value"] or 0.0
        else:
            tot_s += r["position_value"] or 0.0
    return {"mark": mark, "span": span, "bins": out, "positions_with_liq": n_pos, "long_usd": tot_l, "short_usd": tot_s}


def record_l2(app, now=None):
    """Satu snapshot order book per koin terpilih (1 panggilan API/koin). Aman dipanggil tiap menit."""
    now = now or time.time()
    cfg, db, hl = app.cfg.get("terminal"), app.db, app.hyperliquid()
    n = 0
    for coin in cfg.get("heat_coins", []):
        if not valid_coin(coin):
            continue
        b = hl.l2_book(coin, cfg.get("n_sig_figs", 3))
        if not (b["bids"] and b["asks"]):
            continue
        mid = (b["bids"][0][0] + b["asks"][0][0]) / 2
        db.exec("INSERT OR REPLACE INTO l2_snaps VALUES(?,?,?,?,?)", (coin, int(now), mid, json.dumps(b["bids"]), json.dumps(b["asks"])))
        n += 1
    db.exec("DELETE FROM l2_snaps WHERE ts<?", (now - float(cfg.get("heat_days", 7)) * 86400,))
    return n


def record_oi(app, now=None):
    now = now or time.time()
    cfg, db = app.cfg.get("terminal"), app.db
    ctxs = app.hyperliquid().asset_ctxs()
    rows = sorted(((c, v) for c, v in ctxs.items() if v["mark"] and ":" not in c), key=lambda kv: -kv[1]["vol24"])[:int(cfg.get("oi_top", 20))]
    for coin, v in rows:
        db.exec("INSERT OR REPLACE INTO oi_hist VALUES(?,?,?,?,?)", (coin, int(now), v["oi"] * v["mark"], v["funding"], v["mark"]))
    db.exec("DELETE FROM oi_hist WHERE ts<?", (now - 14 * 86400,))
    return len(rows)


def heat_series(db, coin, hours=6, max_cols=240):
    since = time.time() - hours * 3600
    rows = db.q("SELECT ts, mid, bids, asks FROM l2_snaps WHERE coin=? AND ts>=? ORDER BY ts", (coin, since))
    total = len(rows)
    if total > max_cols:
        step = total / max_cols
        rows = [rows[int(i * step)] for i in range(max_cols)]
    snaps = [{"t": r["ts"], "mid": r["mid"], "bids": json.loads(r["bids"]), "asks": json.loads(r["asks"])} for r in rows]
    first = db.one("SELECT MIN(ts) AS t FROM l2_snaps WHERE coin=?", (coin,))["t"]
    return {"coin": coin, "snaps": snaps, "count": total, "recording_since": first, "hours": hours}


def oi_series(db, coin, hours=72):
    rows = db.q("SELECT ts, oi_usd, funding, mark FROM oi_hist WHERE coin=? AND ts>=? ORDER BY ts", (coin, time.time() - hours * 3600))
    return [{"t": r["ts"], "oi_usd": r["oi_usd"], "funding": r["funding"], "mark": r["mark"]} for r in rows]
