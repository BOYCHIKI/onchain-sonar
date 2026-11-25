"""Peringkat trader lintas platform berdasarkan profit, disimpan di tabel trader_rank.

Sumber:
  hyperliquid : seluruh leaderboard publik Hyperliquid (bukan hanya dompet yang dipantau): PnL 7 hari / 30 hari / sepanjang waktu
  solana_dex  : profit swap dihitung Sonar sendiri dari riwayat Helius (analysis/solpnl.py), satu dompet per putaran
  solana_kol  : peringkat KOL Solana dari MadeOnSol (butuh kunci API milikmu)
Platform lain (mis. DEX EVM, perp lain) belum punya sumber data di Sonar. Profit besar bisa karena keberuntungan atau bot/market maker
(market maker yang terdeteksi disembunyikan bawaan). Bukan saran finansial.
"""
from __future__ import annotations

import json
import time

from . import solpnl

PLATFORMS = {"hyperliquid": "Hyperliquid", "solana_dex": "Solana DEX", "solana_kol": "Solana KOL"}
WINDOWS = {"7d": "pnl_7d", "30d": "pnl_30d", "all": "pnl_all"}
KEEP_HL = 200


def save_hl(db, rows, is_mm, now=None):
    """Simpan peringkat Hyperliquid dari seluruh baris leaderboard. is_mm(row) -> (bool, alasan) untuk menandai market maker."""
    now = now or time.time()
    top = sorted(rows, key=lambda r: -(r.get("alltime_pnl") or 0))[:KEEP_HL]
    db.exec("DELETE FROM trader_rank WHERE platform='hyperliquid'")
    for r in top:
        bot, why = is_mm(r)
        db.exec("INSERT OR REPLACE INTO trader_rank(platform,address,name,pnl_7d,pnl_30d,pnl_all,equity,volume,is_bot,extra,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                ("hyperliquid", r["address"], r.get("display_name") or "", r.get("week_pnl"), r.get("month_pnl"), r.get("alltime_pnl"), r.get("account_value"),
                 r.get("month_vlm"), 1 if bot else 0, json.dumps({"bot_reason": why if bot else ""}), now))
    return len(top)


def save_dex(db, address, res, partial, skipped, now=None):
    """Simpan/ganti satu dompet hasil hitungan profit swap Helius (platform solana_dex). Dompet berfrekuensi sangat tinggi ditandai bot."""
    now = now or time.time()
    extra = {"source": "helius", "partial": bool(partial), "swaps": res["swaps"], "tokens": res["tokens"], "win_rate": res["win_rate"],
             "span_days": res["span_days"], "swaps_per_day": res["swaps_per_day"], "skipped": skipped, "roi": res.get("roi"),
             "profit_factor": res.get("profit_factor"), "top_win_share": res.get("top_win_share"), "median_entry_mc": res.get("median_entry_mc"),
             "early_pct": res.get("early_pct")}
    db.exec("INSERT OR REPLACE INTO trader_rank(platform,address,name,pnl_7d,pnl_30d,pnl_all,equity,volume,is_bot,extra,updated_at,score) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("solana_dex", address, "", res["pnl_7d"], res["pnl_30d"], res["pnl_all"], None, res["volume"], 1 if res["hft"] else 0, json.dumps(extra), now, res.get("score")))


def save_madeonsol(db, per, now=None):
    """Simpan peringkat KOL Solana dari MadeOnSol. per = {kolom_pnl: [{address, name, pnl_usd, volume}]} (7d, 30d, 180d dipetakan ke 7d/30d/semua)."""
    now = now or time.time()
    db.exec("DELETE FROM trader_rank WHERE platform='solana_kol'")
    merged = {}
    for col, rows in per.items():
        for r in rows:
            m = merged.setdefault(r["address"], {"name": r["name"], "volume": r.get("volume")})
            m[col] = r["pnl_usd"]
            m["name"] = m["name"] or r["name"]
    for a, m in merged.items():
        db.exec("INSERT OR REPLACE INTO trader_rank(platform,address,name,pnl_7d,pnl_30d,pnl_all,equity,volume,is_bot,extra,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                ("solana_kol", a, m["name"], m.get("pnl_7d"), m.get("pnl_30d"), m.get("pnl_all"), None, m.get("volume"), 0, json.dumps({"source": "madeonsol"}), now))
    return len(merged)


def leaderboard(db, platform="all", window="30d", limit=50, include_bots=False, sort="pnl"):
    """Peringkat terurut dari profit terbesar pada jendela waktu itu. Tiap baris punya platform, PnL, ekuitas, 'bermain di' (koin), kategori."""
    from .. import labels
    col = WINDOWS.get(window, "pnl_30d")
    where, args = [f"{col} IS NOT NULL"], []
    if platform in PLATFORMS:
        where.append("platform=?")
        args.append(platform)
    if not include_bots:
        where.append("is_bot=0")
    qm = db.quality_map()
    need = {"7d": 7, "30d": 30}.get(window)

    def covers(r):
        """Solana DEX: riwayat yang terpotong tidak boleh diranking pada jendela yang lebih panjang dari yang tercakup (PnL-nya menyesatkan)."""
        if r["platform"] != "solana_dex" or not need:
            return True
        try:
            x = json.loads(r["extra"] or "{}")
        except ValueError:
            return True
        return not (x.get("partial") and (x.get("span_days") or 0) < need)
    if sort == "score":                                                  # skor kualitas: Solana DEX dari mesin hitung; Hyperliquid dari kualitas dompet bila dipantau
        rows = db.q(f"SELECT * FROM trader_rank WHERE {' AND '.join(where)}", tuple(args))
        for r in rows:
            r["_s"] = r["score"] if r["score"] is not None else (qm.get(r["address"]) or {}).get("score")
        rows = sorted([r for r in rows if r["_s"] is not None and covers(r)], key=lambda r: -r["_s"])[:int(limit)]
    else:
        rows = [r for r in db.q(f"SELECT * FROM trader_rank WHERE {' AND '.join(where)} ORDER BY {col} DESC LIMIT ?", (*args, int(limit) * 3)) if covers(r)][:int(limit)]
    lm = labels.label_map(db)
    watched = {w["address"] for w in db.q("SELECT address FROM wallets WHERE watched=1")}
    coins = {}
    for p in db.q("SELECT address, coin, position_value FROM positions ORDER BY position_value DESC"):
        coins.setdefault(p["address"], []).append(p["coin"])
    out = []
    for i, r in enumerate(rows, 1):
        a = r["address"]
        sc = r["score"] if r["score"] is not None else (qm.get(a) or {}).get("score")
        try:
            detail = json.loads(r["extra"] or "{}")
        except ValueError:
            detail = {}
        out.append({"rank": i, "platform": r["platform"], "platform_name": PLATFORMS.get(r["platform"], r["platform"]), "address": a,
                    "name": r["name"] or (lm.get(a) or {}).get("name", ""), "pnl": r[col], "pnl_7d": r["pnl_7d"], "pnl_30d": r["pnl_30d"], "pnl_all": r["pnl_all"],
                    "equity": r["equity"], "volume": r["volume"], "tracked": a in watched, "coins": coins.get(a, [])[:4],
                    "href": f"#/paus/{a}" if a in watched else "", "score": sc, "grade": solpnl.grade_of(sc), "detail": detail})
    counts = {p: db.one("SELECT COUNT(*) AS n FROM trader_rank WHERE platform=?", (p,))["n"] for p in PLATFORMS}
    return {"rows": out, "window": window, "platform": platform, "counts": counts, "platforms": PLATFORMS,
            "updated_at": max([r["updated_at"] for r in rows], default=None),
            "note": "Peringkat profit dari data publik yang tersedia; profit besar bisa karena keberuntungan atau bot. Bukan saran finansial."}
