"""Alarm lonjakan aktivitas token meme: transaksi 1 jam naik tajam dalam beberapa menit, dengan likuiditas memadai dan pembeli > penjual.

Memakai snapshot pool yang direkam Sonar tiap putaran (tanpa API tambahan). Hanya token yang masih muncul di daftar pool baru GeckoTerminal.
Lonjakan bukan sinyal beli: bisa juga wash trading atau bot. Bukan saran finansial.
"""
from __future__ import annotations

MIN_AGE, MAX_AGE = 420, 1500          # bandingkan dengan snapshot berumur 7-25 menit
KEEP = 7200


def snapshot(db, p, now):
    db.exec("INSERT INTO meme_snap(chain_id,token,ts,trades,buys,sells,price,liq) VALUES(?,?,?,?,?,?,?,?)",
            (p["chain_id"], p["token"], now, p["buys_h1"] + p["sells_h1"], p["buys_h1"], p["sells_h1"], p.get("price"), p["liquidity"]))


def prune(db, now):
    db.exec("DELETE FROM meme_snap WHERE ts<?", (now - KEEP,))


def detect(db, p, cfg, now, flags=()):
    """Dict rincian lonjakan atau None. Tidak mengeluarkan sinyal sendiri."""
    old = db.one("SELECT ts, trades FROM meme_snap WHERE chain_id=? AND token=? AND ts<=? AND ts>=? ORDER BY ts DESC LIMIT 1",
                 (p["chain_id"], p["token"], now - MIN_AGE, now - MAX_AGE))
    if not old:
        return None
    trades = p["buys_h1"] + p["sells_h1"]
    delta, ratio = trades - old["trades"], trades / max(old["trades"], 1)
    if delta < int(cfg.get("spike_min_delta", 40)) or ratio < float(cfg.get("spike_ratio", 2.0)):
        return None
    if p["buys_h1"] <= p["sells_h1"] or p["liquidity"] < float(cfg.get("signal_min_liquidity_usd", 25000)):
        return None
    if {"no_sells", "fake_liq"} & set(flags):
        return None
    return {"before": old["trades"], "after": trades, "ratio": round(ratio, 1), "minutes": round((now - old["ts"]) / 60)}
