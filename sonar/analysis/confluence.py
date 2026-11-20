"""Skor konfluensi per koin: menggabungkan lima faktor yang sudah direkam Sonar menjadi satu arah (bias -100..+100) dan satu
keyakinan (0-100 = seberapa banyak faktor sepakat). Setiap faktor terlihat beserta alasannya, jadi skor tidak pernah menjadi kotak hitam.
Ini heuristik, bukan prediksi: riwayat skor direkam tiap jam dan dievaluasi terhadap harga sesudahnya (evaluate) supaya kamu bisa melihat
apakah skor ini benar-benar berguna. Bukan saran finansial."""
import json
import time

from . import terminal as T

# faktor -> bobot. Faktor yang datanya belum ada dilewati (bobot dinormalisasi ulang).
WEIGHTS = {"momentum": 0.15, "funding": 0.20, "oi": 0.15, "whales": 0.25, "liq": 0.15, "book": 0.10}
HIST_KEY = "conf_hist"
LABELS = [(-60, "bearish"), (-20, "lean_bear"), (20, "mixed"), (60, "lean_bull"), (101, "bullish")]


def _clip(x, lim=1.0):
    return max(-lim, min(lim, x))


def _hist(db, coin, lo_age, hi_age, now):
    return db.one("SELECT ts, oi_usd, mark FROM oi_hist WHERE coin=? AND ts<=? AND ts>=? ORDER BY ts DESC LIMIT 1", (coin, now - lo_age, now - hi_age))


def factors(app, coin, now=None):
    """[{id, s (-1..1), v (nilai mentah), w}] untuk faktor yang datanya tersedia."""
    now = now or time.time()
    db, m = app.db, app.cfg.get("market_alerts")
    last = db.one("SELECT ts, oi_usd, funding, mark FROM oi_hist WHERE coin=? ORDER BY ts DESC LIMIT 1", (coin,))
    if not last or not last["mark"] or now - last["ts"] > 1800:
        return None, None
    mark, out = last["mark"], []
    old24 = _hist(db, coin, 23 * 3600, 27 * 3600, now)
    chg24 = (mark / old24["mark"] - 1) * 100 if old24 and old24["mark"] else None
    if chg24 is not None:
        out.append({"id": "momentum", "s": _clip(chg24 / 8), "v": round(chg24, 2)})
    apr = last["funding"] * 24 * 365 * 100
    out.append({"id": "funding", "s": _clip(-apr / 150), "v": round(apr)})              # kontrarian: funding sangat positif = long ramai = condong turun
    old1 = _hist(db, coin, 3000, 5400, now)
    if old1 and old1["mark"] and old1["oi_usd"] and last["oi_usd"]:
        oi_chg, px_chg = (last["oi_usd"] / old1["oi_usd"] - 1) * 100, (mark / old1["mark"] - 1) * 100
        out.append({"id": "oi", "s": _clip((oi_chg / 5) * (1 if px_chg >= 0 else -1)) if abs(px_chg) >= 0.05 else 0.0, "v": round(oi_chg, 2)})   # OI naik + harga naik = long baru
    sides = T.whale_sides(db).get(coin)
    if sides and sides["long_usd"] + sides["short_usd"] > 0:
        out.append({"id": "whales", "s": (sides["long_usd"] - sides["short_usd"]) / (sides["long_usd"] + sides["short_usd"]), "v": round(sides["long_usd"] - sides["short_usd"]), "n": sides["n_long"] + sides["n_short"]})
    lm = T.liq_map(db, coin, mark, span=float(m.get("liq_near_pct", 5)) / 100 * 2, bins=20)     # bahan bakar likuidasi: short di atas = dorongan naik, long di bawah = dorongan turun
    if lm["short_usd"] + lm["long_usd"] > 0:
        out.append({"id": "liq", "s": (lm["short_usd"] - lm["long_usd"]) / (lm["short_usd"] + lm["long_usd"]), "v": round(lm["short_usd"] - lm["long_usd"])})
    snap = db.one("SELECT ts, bids, asks FROM l2_snaps WHERE coin=? ORDER BY ts DESC LIMIT 1", (coin,))
    if snap and now - snap["ts"] <= 900:
        depth = lambda rows: sum(float(p) * float(sz) for p, sz in rows)
        bid, ask = depth(json.loads(snap["bids"])), depth(json.loads(snap["asks"]))
        if bid + ask > 0:
            out.append({"id": "book", "s": _clip((bid - ask) / (bid + ask) * 2), "v": round(bid / (bid + ask) * 100, 1)})
    for f in out:
        f["w"] = WEIGHTS[f["id"]]
    return out, last


def score(app, coin, now=None):
    now = now or time.time()
    fs, last = factors(app, coin, now)
    if not fs:
        return None
    wt = sum(f["w"] for f in fs)
    bias = 100 * sum(f["w"] * f["s"] for f in fs) / wt
    sign = 1 if bias > 0 else -1 if bias < 0 else 0
    agree = sum(f["w"] for f in fs if f["s"] * sign > 0.1) / wt if sign else 0.0
    label = next(name for lim, name in LABELS if bias < lim)
    for f in fs:
        f["s"] = round(f["s"], 2)
    return {"coin": coin, "bias": round(bias), "conviction": round(100 * agree), "label": label, "mark": last["mark"], "ts": last["ts"],
            "factors": fs, "coverage": round(100 * wt / sum(WEIGHTS.values()))}


def all_scores(app, now=None):
    return [s for s in (score(app, c, now) for c in app.cfg.get("terminal.heat_coins", [])) if s]


def record(app, now=None, min_gap=3000):
    """Simpan satu titik per koin per ~jam: [ts, coin, bias, conviction, mark] (maks. 14 hari)."""
    now = now or time.time()
    h = app.db.kv_get(HIST_KEY, [])
    if h and now - h[-1][0] < min_gap:
        return 0
    n = 0
    for s in all_scores(app, now):
        h.append([int(now), s["coin"], s["bias"], s["conviction"], s["mark"]])
        n += 1
    cut = now - 14 * 86400
    app.db.kv_set(HIST_KEY, [r for r in h if r[0] >= cut][-3000:])
    return n


def evaluate(db, now=None, horizons=(4, 24), min_bias=40):
    """Jejak rekam jujur: untuk skor |bias| >= min_bias, apakah harga bergerak searah setelah N jam?
    {horizon: {n, hit_rate, avg_move_pct}}. n kecil = belum bermakna (frontend menampilkan peringatan)."""
    now = now or time.time()
    h = db.kv_get(HIST_KEY, [])
    out = {}
    for hz in horizons:
        hits = moves = n = 0
        for ts, coin, bias, conv, mark in h:
            if abs(bias) < min_bias or not mark or now - ts < hz * 3600:
                continue
            fut = db.one("SELECT mark FROM oi_hist WHERE coin=? AND ts>=? AND ts<=? ORDER BY ts LIMIT 1", (coin, ts + hz * 3600, ts + hz * 3600 + 3600))
            if not fut or not fut["mark"]:
                continue
            mv = (fut["mark"] / mark - 1) * 100 * (1 if bias > 0 else -1)     # positif = searah dengan bias
            n += 1
            hits += mv > 0
            moves += mv
        out[str(hz)] = {"n": n, "hit_rate": round(100 * hits / n) if n else None, "avg_move_pct": round(moves / n, 2) if n else None}
    return {"horizons": out, "samples": len(h), "min_bias": min_bias}
