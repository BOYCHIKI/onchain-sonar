"""Kategori dompet yang dipisah jelas: Dev, Bot, Smart money, Whale. Setiap dompet punya alasan yang bisa dicek.

dev    : pembuat/deployer dengan >= 2 token yang dipindai Sonar, atau yang punya token berisiko tinggi (Solana dan EVM)
bot    : ditandai bot/market maker (Hyperliquid) atau wallet sniper/bundle saat peluncuran token Solana
whale  : akun Hyperliquid yang dipantau dengan nilai akun besar (bukan bot)
smart  : akun Hyperliquid yang dipantau dengan skor kualitas tinggi, cukup banyak trade, dan PnL positif
Semua heuristik dari data yang sudah dikumpulkan Sonar (tidak mencakup seluruh rantai). Satu dompet bisa masuk lebih dari satu
kategori. Label bukan bukti niat dan bukan saran finansial.
"""
from __future__ import annotations

import json

WHALE_MIN_USD = 1_000_000
SMART_MIN_SCORE = 60.0
SMART_MIN_TRADES = 20
DEV_MIN_TOKENS = 2          # dev: pembuat >= 2 token yang dipindai, atau punya token berisiko tinggi
CATS = ("dev", "bot", "smart", "whale")


def _name(w, lm):
    return w.get("label") or w.get("display_name") or (lm.get(w["address"]) or {}).get("name", "")


def _hl_wallets(db):
    from .. import labels
    lm = labels.label_map(db)
    qm = db.quality_map()
    rows = db.q("SELECT address,label,display_name,account_value,week_pnl,month_pnl,is_bot,bot_reason FROM wallets WHERE watched=1")
    return rows, qm, lm


def smart_ok(q):
    return bool(q and q.get("score") is not None and q["score"] >= SMART_MIN_SCORE and (q.get("n_trades") or 0) >= SMART_MIN_TRADES
                and (q.get("total_pnl") or 0) > 0)


def solana_bots(db, max_tokens=300):
    """{owner: {"n": jumlah peluncuran, "tokens": [simbol], "kind": ...}} dari wallet sniper/bundle di token yang dipindai."""
    out = {}
    for r in db.q("SELECT mint, symbol, bundle FROM sol_tokens WHERE status='done' AND bundle IS NOT NULL ORDER BY last_scan DESC LIMIT ?", (max_tokens,)):
        try:
            ws = json.loads(r["bundle"] or "{}").get("wallets") or []
        except ValueError:
            continue
        for w in ws:
            if w.get("kind") in ("sniper", "bundle") and w.get("owner"):
                e = out.setdefault(w["owner"], {"n": 0, "tokens": [], "kind": w["kind"]})
                e["n"] += 1
                if len(e["tokens"]) < 4:
                    e["tokens"].append(r["symbol"] or r["mint"][:6])
    return out


def creators(db):
    """{alamat: {"n": jumlah token, "chain": ...}} untuk pembuat/deployer yang dikenal Sonar."""
    out = {}
    for r in db.q("SELECT creator AS a, COUNT(*) AS n, SUM(CASE WHEN level='high' THEN 1 ELSE 0 END) AS bad FROM sol_tokens "
                  "WHERE creator IS NOT NULL AND creator<>'' GROUP BY creator"):
        out[r["a"]] = {"n": r["n"], "bad": r["bad"] or 0, "chain": "Solana"}
    for r in db.q("SELECT deployer AS a, COUNT(*) AS n FROM token_dev WHERE deployer IS NOT NULL AND deployer<>'' GROUP BY deployer"):
        e = out.setdefault(r["a"], {"n": 0, "bad": 0, "chain": "EVM"})
        e["n"] += r["n"]
    return out


def groups(db, limit=50):
    """{kategori: [{address, name, chain, reason, metric}]} terurut dari yang paling penting."""
    rows, qm, lm = _hl_wallets(db)
    g = {c: [] for c in CATS}
    for w in rows:
        a, nm = w["address"], _name(w, lm)
        if w["is_bot"]:
            g["bot"].append({"address": a, "name": nm, "chain": "Hyperliquid", "reason": w["bot_reason"] or "bot/MM", "metric": w["account_value"] or 0, "href": f"#/paus/{a}"})
        elif (w["account_value"] or 0) >= WHALE_MIN_USD:
            g["whale"].append({"address": a, "name": nm, "chain": "Hyperliquid", "reason": f"account ${w['account_value']:,.0f}", "metric": w["account_value"], "href": f"#/paus/{a}"})
        q = qm.get(a)
        if smart_ok(q):
            g["smart"].append({"address": a, "name": nm, "chain": "Hyperliquid", "reason": f"score {q['score']:.0f}, {q['n_trades']} trades, PnL ${q['total_pnl']:,.0f}",
                               "metric": q["score"], "href": f"#/paus/{a}"})
    for a, e in solana_bots(db).items():
        g["bot"].append({"address": a, "name": (lm.get(a) or {}).get("name", ""), "chain": "Solana", "reason": f"{e['n']} launch(es) as {e['kind']}: " + ", ".join(e["tokens"]),
                         "metric": e["n"] * 1000, "href": ""})
    for a, e in creators(db).items():
        if e["n"] < DEV_MIN_TOKENS and not e["bad"]:
            continue                     # pembuat satu token yang tidak bermasalah terlalu banyak dan tidak informatif
        g["dev"].append({"address": a, "name": (lm.get(a) or {}).get("name", ""), "chain": e["chain"],
                         "reason": f"creator of {e['n']} scanned token(s)" + (f", {e['bad']} high-risk" if e["bad"] else ""), "metric": e["n"] * 10 + e["bad"] * 100, "href": ""})
    for c in CATS:
        g[c].sort(key=lambda x: -(x["metric"] or 0))
    counts = {c: len(g[c]) for c in CATS}
    return {"groups": {c: g[c][:limit] for c in CATS}, "counts": counts,
            "note": "Kategori adalah heuristik dari data yang dikumpulkan Sonar, bukan fakta dan bukan saran finansial. Satu dompet bisa masuk beberapa kategori."}


def categories(db, address):
    """Kategori satu alamat (Hyperliquid, Solana atau EVM) beserta alasannya."""
    a = (address or "").strip()
    if not a:
        return []
    out = []
    g = groups(db, limit=10_000)["groups"]
    low = a.lower()
    for c in CATS:
        for x in g[c]:
            if x["address"] == a or x["address"].lower() == low:
                out.append({"id": c, "reason": x["reason"]})
                break
    return out
