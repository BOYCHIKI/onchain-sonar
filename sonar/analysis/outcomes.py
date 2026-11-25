"""Pelacak hasil sinyal meme: harga saat sinyal muncul, lalu diukur ulang pada +1j, +6j, +24j.

Hasilnya statistik jujur (berapa persen naik, median, berapa yang ambruk), dipisah per tingkat keyakinan dan ada/tidaknya peringatan.
Harga dari DexScreener (satu panggilan untuk hingga 30 token), dengan GeckoTerminal sebagai cadangan per token. Data publik, tertunda dan tanpa biaya
trading; bukan prediksi dan bukan saran finansial.
"""
from __future__ import annotations

import json
import statistics
import time

HORIZONS = {"1": 3600, "6": 21600, "24": 86400}
COLS = {"1": "p1", "6": "p6", "24": "p24"}
RUG_PCT = -50.0        # penurunan sebesar ini dianggap "ambruk"
MAX_PER_TICK = 60
MAX_FALLBACK = 6          # panggilan GeckoTerminal per putaran untuk token yang tidak ditemukan DexScreener (GeckoTerminal sering 429)


def grace(h_sec):
    return max(1800, h_sec // 2)          # terlambat mengukur lebih dari ini = dilewati (-1), agar tidak menyesatkan


def record(db, sid, p, flags, confidence, ts, kind="new"):
    """Catat harga awal sebuah sinyal meme. Dilewati bila tidak ada harga."""
    price = p.get("price")
    if not sid or not price or price <= 0:
        return False
    db.exec("INSERT OR IGNORE INTO meme_outcomes(sig_id,network,token,symbol,confidence,flags,ts,p0,kind,pool) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (sid, p["network"], p["token"], p.get("symbol") or "", confidence, json.dumps(sorted(flags or [])), ts, float(price), kind, p.get("pool")))
    return True


def _pool_of(db, r):
    """Pool yang dipakai pada harga awal sinyal: dari baris hasil, atau (baris lama) dari tabel pool meme."""
    if r.get("pool"):
        return r["pool"]
    row = db.one("SELECT pool FROM meme_pools WHERE network=? AND token=? ORDER BY last_seen DESC LIMIT 1", (r["network"], r["token"]))
    return row["pool"] if row else None


def process(app, now=None, fetch=None, fetch_batch=None):
    """Ukur ulang harga untuk sinyal yang jatuh tempo.
    fetch(network, token) -> harga atau None: pencari per token. fetch_batch(network, [pool]) -> {pool(huruf kecil): harga}: pencari massal per POOL.
    Bawaan: batch DexScreener per pool (harga pool yang sama dengan harga awal), lalu GeckoTerminal per token (maks. MAX_FALLBACK) untuk yang tidak
    ditemukan. Bila `fetch` diberikan (tes), hanya itu yang dipakai."""
    now = now or time.time()
    db = app.db
    due = []
    for r in db.q("SELECT * FROM meme_outcomes WHERE ts>? ORDER BY ts", (now - 86400 - grace(86400),)):
        for k, h in HORIZONS.items():
            col = COLS[k]
            if r[col] is None and now >= r["ts"] + h:
                due.append((r, k, col, h))
                break                                   # satu horizon per sinyal per putaran
    due = due[:MAX_PER_TICK]
    live = [(r, k, col, h) for r, k, col, h in due if now - (r["ts"] + h) <= grace(h)]          # yang belum terlalu terlambat
    prices = {}                                         # (network, token) -> harga
    if fetch is None:
        batch = fetch_batch or (lambda net, pools: app.dexscreener().pool_prices(net, pools))
        by_net = {}
        for r, *_ in live:
            pool = _pool_of(db, r)
            if pool:
                by_net.setdefault(r["network"], {})[pool.lower()] = r["token"]
        for net, pmap in by_net.items():
            try:
                got = batch(net, list(pmap)) or {}
            except Exception:  # noqa: BLE001 - DexScreener gagal: semua jatuh ke cadangan per token
                got = {}
            for pool, px in got.items():
                if pool.lower() in pmap:
                    prices[(net, pmap[pool.lower()])] = px
        left = MAX_FALLBACK
        for r, *_ in live:
            key = (r["network"], r["token"])
            pool = _pool_of(db, r)
            if key in prices or left <= 0 or not pool:
                continue                                    # tanpa pool tidak ada harga yang sebanding: lebih baik dilewati daripada menebak
            left -= 1
            try:
                px = app.geckoterminal().pool_price(r["network"], pool)
            except Exception:  # noqa: BLE001
                px = None
            if px:
                prices[key] = px
    else:
        for r, *_ in live:
            try:
                px = fetch(r["network"], r["token"])
            except Exception:  # noqa: BLE001 - satu token gagal tidak boleh menghentikan sisanya
                px = None
            if px:
                prices[(r["network"], r["token"])] = px
    done = 0
    for r, k, col, h in due:
        late = now - (r["ts"] + h)
        price = prices.get((r["network"], r["token"])) if late <= grace(h) else None
        if price and price > 0:
            db.exec(f"UPDATE meme_outcomes SET {col}=? WHERE sig_id=?", (float(price), r["sig_id"]))
            done += 1
        elif late > grace(h):
            db.exec(f"UPDATE meme_outcomes SET {col}=-1 WHERE sig_id=?", (r["sig_id"],))      # terlewat, jangan dihitung
    return done


def _ret(p0, p):
    return (p / p0 - 1) * 100 if p0 and p and p > 0 else None


def _stats(rows, col):
    rets = [x for x in (_ret(r["p0"], r[col]) for r in rows) if x is not None]
    if not rets:
        return {"n": 0}
    return {"n": len(rets), "up_pct": round(100 * sum(1 for x in rets if x > 0) / len(rets), 1), "median": round(statistics.median(rets), 1),
            "rug_pct": round(100 * sum(1 for x in rets if x <= RUG_PCT) / len(rets), 1)}


def summary(db):
    rows = db.q("SELECT * FROM meme_outcomes")
    for r in rows:
        r["flagged"] = bool(json.loads(r["flags"] or "[]"))
    groups = {"all": rows, "clean": [r for r in rows if not r["flagged"]], "flagged": [r for r in rows if r["flagged"]],
              "sedang": [r for r in rows if r["confidence"] == "sedang"], "rendah": [r for r in rows if r["confidence"] == "rendah"],
              "spike": [r for r in rows if r.get("kind") == "spike"]}
    out = {g: {k: _stats(rs, COLS[k]) for k in HORIZONS} for g, rs in groups.items()}
    missed = {k: sum(1 for r in rows if r[COLS[k]] == -1) for k in HORIZONS}
    return {"tracked": len(rows), "groups": out, "missed": missed, "min_sample": 20,
            "note": "Harga publik GeckoTerminal, tertunda dan tanpa biaya/slippage. Sampel kecil tidak bermakna. Bukan prediksi dan bukan saran finansial."}
