"""Reputasi developer Solana dari riwayat token yang sudah dipindai Sonar: berapa token lain milik pembuat yang sama, dan berapa yang bermasalah.

Bermasalah = risiko tinggi, atau klaster/pembuat sudah melepas sebagian besar kepemilikan (turun >= 30 poin dari puncak).
Hanya mencakup token yang pernah dipindai Sonar, jadi riwayat bisa tidak lengkap; bukan bukti niat jahat dan bukan saran finansial.
"""
from __future__ import annotations

DUMP_DROP = 30.0


def _bad(r):
    if r["level"] == "high":
        return True
    for held, peak in ((r["cluster_held_pct"], r["cluster_peak_pct"]), (r["creator_held_pct"], r["creator_peak_pct"])):
        if held is not None and peak is not None and peak - held >= DUMP_DROP:
            return True
    return False


def reputation(db, creator, exclude=None):
    """{n, bad, verdict, tokens:[{mint,symbol,bad}]} untuk token lain dari pembuat ini, atau None bila tidak ada riwayat."""
    if not creator:
        return None
    rows = db.q("SELECT mint, symbol, level, cluster_held_pct, cluster_peak_pct, creator_held_pct, creator_peak_pct FROM sol_tokens "
                "WHERE creator=? AND status='done' AND mint<>?", (creator, exclude or ""))
    if not rows:
        return None
    toks = [{"mint": r["mint"], "symbol": r["symbol"] or "", "bad": _bad(r)} for r in rows]
    n, bad = len(toks), sum(1 for t in toks if t["bad"])
    verdict = "serial" if n >= 2 and bad / n >= 0.5 else "warn" if bad >= 1 else "ok"
    return {"n": n, "bad": bad, "verdict": verdict, "tokens": toks[:10]}
