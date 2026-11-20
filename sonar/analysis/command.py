"""Command Center (Home): beberapa kartu prioritas "apa yang penting sekarang?". Hanya membaca data yang sudah direkam Sonar
(oi_hist, posisi paus, events, sol_tokens, heat), jadi murah dan tanpa panggilan API. Ambang mengikuti `market_alerts` agar konsisten
dengan alert Telegram. Hasil terstruktur ({t, sev, ...}); teks dirender di frontend sesuai bahasa."""
import json
import time

from . import confluence, intel
from . import terminal as T

SEV = {"high": 0, "med": 1, "info": 2}


def _latest(db, coin):
    return db.one("SELECT ts, oi_usd, funding, mark FROM oi_hist WHERE coin=? ORDER BY ts DESC LIMIT 1", (coin,))


def _ago(db, coin, now, hours=24):
    return db.one("SELECT mark FROM oi_hist WHERE coin=? AND ts<=? AND ts>=? ORDER BY ts DESC LIMIT 1", (coin, now - hours * 3600 + 1800, now - (hours + 3) * 3600))


def build(app, now=None, limit=6):
    now = now or time.time()
    db, cfg = app.db, app.cfg
    m = cfg.get("market_alerts")
    cards = []
    move, apr_t, near, minliq = float(m.get("price_move_pct", 5)), float(m.get("funding_apr", 100)), float(m.get("liq_near_pct", 5)) / 100, float(m.get("liq_min_usd", 5_000_000))
    for coin in cfg.get("terminal.heat_coins", []):
        last = _latest(db, coin)
        if not last or not last["mark"] or now - last["ts"] > 1800:        # data basi (> 30 menit) tidak ditampilkan
            continue
        mark, base = last["mark"], {"coin": coin, "mark": last["mark"], "ts": last["ts"]}
        old = _ago(db, coin, now)
        if old and old["mark"]:
            chg = (mark / old["mark"] - 1) * 100
            if abs(chg) >= move:
                cards.append({**base, "t": "move", "sev": "high" if abs(chg) >= 2 * move else "med", "chg": round(chg, 2), "href": f"#/terminal/{coin}"})
        apr = last["funding"] * 24 * 365 * 100
        if abs(apr) >= apr_t:
            cards.append({**base, "t": "funding", "sev": "high" if abs(apr) >= 2 * apr_t else "med", "apr": round(apr), "href": f"#/terminal/{coin}"})
        lm = T.liq_map(db, coin, mark, span=near, bins=20)
        for side in ("short", "long"):
            usd = lm[side + "_usd"]
            if usd >= minliq:
                bins = [b for b in lm["bins"] if b[side + "_usd"]]
                cards.append({**base, "t": "liq", "sev": "high" if usd >= 4 * minliq else "med", "side": side, "usd": usd, "n": sum(b["n"] for b in bins), "span": round(near * 100, 1), "href": f"#/terminal/{coin}"})
    for s in confluence.all_scores(app, now):
        if abs(s["bias"]) >= 50 and s["conviction"] >= 70:
            cards.append({"t": "conf", "sev": "med", "coin": s["coin"], "bias": s["bias"], "conviction": s["conviction"], "label": s["label"], "ts": s["ts"], "href": f"#/terminal/{s['coin']}"})
    # token Solana berisiko tinggi yang baru dipindai (24 jam)
    risky = db.q("SELECT mint, symbol, risk FROM sol_tokens WHERE status='done' AND level='high' AND last_scan>? ORDER BY risk DESC", (now - 86400,))
    if risky:
        top = risky[0]
        cards.append({"t": "risky", "sev": "med", "n": len(risky), "symbol": top["symbol"] or "?", "risk": round(top["risk"] or 0), "href": f"#/intel/solana/{top['mint']}", "ts": now})
    dev = db.one("SELECT ts, type, title, detail FROM events WHERE kind='DEV' AND ts>? ORDER BY ts DESC LIMIT 1", (now - 6 * 3600,))
    if dev:
        try:
            d = json.loads(dev["detail"] or "{}")
        except ValueError:
            d = {}
        href = f"#/solana/{d['mint']}" if d.get("mint") else "#/solana"
        sym = db.one("SELECT symbol FROM sol_tokens WHERE mint=?", (d.get("mint"),)) if d.get("mint") else None
        cards.append({"t": "dev", "sev": "high", "type": dev["type"], "symbol": (sym and sym["symbol"]) or "?", "pct": round(d["pct"], 1) if isinstance(d.get("pct"), (int, float)) else None, "ts": dev["ts"], "href": href})
    w = db.one("SELECT ts, coin, side, type, notional FROM events WHERE kind='HL' AND ts>? AND notional>=? ORDER BY notional DESC LIMIT 1", (now - 3600, float(cfg.get("telegram.min_notional_usd", 500000))))
    if w:
        cards.append({"t": "whale", "sev": "info", "coin": w["coin"], "side": w["side"], "type": w["type"], "usd": w["notional"], "ts": w["ts"], "href": "#/paus"})
    h = intel.heat_index(db, now)
    if h["raw"]["active_pools"] >= 10 and (h["score"] >= 70 or h["score"] <= 30):      # tanpa data pool, skor tidak bermakna
        cards.append({"t": "heat", "sev": "info", "score": h["score"], "label": h["label"], "href": "#/meme"})
    cards.sort(key=lambda c: (SEV[c["sev"]], -(c.get("ts") or 0)))
    return {"cards": cards[:limit], "total": len(cards), "ts": now}
