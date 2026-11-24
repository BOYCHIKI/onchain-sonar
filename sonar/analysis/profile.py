"""Profil langsung satu dompet Hyperliquid: ekuitas, leverage, margin, bias arah, ROE, grafik PnL per periode, posisi, order terbuka,
fill terbaru, funding, dan deposit/penarikan. Semua dari API info publik Hyperliquid; tiap bagian gagal sendiri-sendiri (bagian lain tetap tampil).
Data diambil saat halaman dibuka dan di-cache sebentar. Bukan saran finansial."""
from __future__ import annotations

import time

TTL = 60
PERIODS = {"1d": "perpDay", "1w": "perpWeek", "1m": "perpMonth", "all": "perpAllTime"}
PERIOD_FALLBACK = {"1d": "day", "1w": "week", "1m": "month", "all": "allTime"}
_cache: dict = {}


def downsample(points, n=120):
    if len(points) <= n:
        return [[round(t), v] for t, v in points]
    step = (len(points) - 1) / (n - 1)
    return [[round(points[round(i * step)][0]), points[round(i * step)][1]] for i in range(n)]


def bias(long_v, short_v):
    """(label, long_pct, short_pct) dari nilai posisi long/short."""
    tot = long_v + short_v
    if tot <= 0:
        return "flat", 0.0, 0.0
    lp, sp = long_v / tot * 100, short_v / tot * 100
    label = "long" if lp >= 65 else "short" if sp >= 65 else "neutral"
    return label, round(lp, 1), round(sp, 1)


def metrics(raw, state):
    """Angka ringkasan dari clearinghouseState mentah + hasil parse_state."""
    ms = (raw or {}).get("marginSummary") or {}
    eq = state["account_value"]
    ntl = state["total_ntl"]
    used = float(ms.get("totalMarginUsed") or 0)
    long_v = sum(p["position_value"] for p in state["positions"] if p["side"] == "LONG")
    short_v = sum(p["position_value"] for p in state["positions"] if p["side"] == "SHORT")
    label, lp, sp = bias(long_v, short_v)
    upnl = sum(p["upnl"] for p in state["positions"])
    return {"equity": eq, "position_value": ntl, "withdrawable": state["withdrawable"], "margin_used": used,
            "margin_ratio": round(used / eq * 100, 2) if eq else None, "leverage": round(ntl / eq, 2) if eq else None,
            "long_value": long_v, "short_value": short_v, "long_pct": lp, "short_pct": sp, "bias": label,
            "upnl": upnl, "roe": round(upnl / eq * 100, 2) if eq else None, "n_positions": len(state["positions"])}


def _safe(fn, default):
    try:
        return fn(), None
    except Exception as e:  # noqa: BLE001 - satu bagian gagal tidak menggagalkan seluruh profil
        return default, f"{type(e).__name__}"


def build(hl, address, now=None):
    now = now or time.time()
    errors = {}
    raw, err = _safe(lambda: hl.clearinghouse_state_raw(address), {})
    if err:
        errors["state"] = err
    state = hl.parse_state(raw)
    out = {"address": address, "ts": now, "metrics": metrics(raw, state)}
    # posisi + funding kumulatif sejak dibuka
    cum = {}
    for ap in (raw or {}).get("assetPositions", []):
        p = ap.get("position") or {}
        cum[p.get("coin")] = float(((p.get("cumFunding") or {}).get("sinceOpen")) or 0)
    out["positions"] = [{**p, "cum_funding": cum.get(p["coin"])} for p in sorted(state["positions"], key=lambda x: -x["position_value"])]
    pf, err = _safe(lambda: hl.portfolio(address), {})
    if err:
        errors["portfolio"] = err
    series = {}
    for k, name in PERIODS.items():
        src = pf.get(name) or pf.get(PERIOD_FALLBACK[k]) or {}
        pts = src.get("pnl") or []
        series[k] = {"pnl": downsample(pts), "last": pts[-1][1] if pts else None}
    out["pnl"] = series
    fills, err = _safe(lambda: hl.user_fills(address)[:40], [])
    if err:
        errors["fills"] = err
    out["fills"] = fills
    fund, err = _safe(lambda: sorted(hl.user_funding(address, (now - 7 * 86400) * 1000), key=lambda x: -x["ts"])[:60], [])
    if err:
        errors["funding"] = err
    out["funding"] = fund
    out["funding_7d"] = sum(f["usdc"] for f in fund)
    orders, err = _safe(lambda: hl.open_orders(address)[:60], [])
    if err:
        errors["orders"] = err
    out["orders"] = orders
    led, err = _safe(lambda: sorted(hl.ledger_updates(address, (now - 90 * 86400) * 1000), key=lambda x: -x["ts"])[:60], [])
    if err:
        errors["ledger"] = err
    out["ledger"] = led
    out["errors"] = errors
    out["note"] = "Data langsung dari API publik Hyperliquid, diambil saat halaman dibuka. Bukan saran finansial."
    return out


def get(hl, address, now=None, ttl=TTL):
    """build() dengan cache singkat per alamat."""
    now = now or time.time()
    hit = _cache.get(address)
    if hit and now - hit[0] < ttl:
        return hit[1]
    data = build(hl, address, now)
    _cache[address] = (now, data)
    if len(_cache) > 200:
        for k in sorted(_cache, key=lambda k: _cache[k][0])[:100]:
            _cache.pop(k, None)
    return data
