"""Diff posisi Hyperliquid -> event OPEN / INCREASE / REDUCE / CLOSE / FLIP, plus heuristik market-maker."""


def _mark(p):
    return p["position_value"] / abs(p["szi"]) if p and p["szi"] else 0.0


def diff_positions(prev, new, min_notional=25000.0, size_change_pct=1.0):
    """prev/new: dict coin -> posisi (kunci: szi, side, entry_px, position_value, leverage, liq_px, upnl).
    Perubahan di bawah size_change_pct persen atau di bawah min_notional USD diabaikan (noise/funding)."""
    events = []
    for coin in sorted(set(prev) | set(new)):
        a, b = prev.get(coin), new.get(coin)
        sa = a["szi"] if a else 0.0
        sb = b["szi"] if b else 0.0
        if sa == sb:
            continue
        ref = b or a
        if a and not b:
            typ, delta, mark, pos = "CLOSE", abs(sa), _mark(a), a
        elif b and not a:
            typ, delta, mark, pos = "OPEN", abs(sb), _mark(b), b
        elif (sa > 0) != (sb > 0):
            typ, delta, mark, pos = "FLIP", abs(sb) + abs(sa), _mark(b), b
        else:
            if abs(sa) > 0 and abs(sb - sa) / abs(sa) * 100 < size_change_pct:
                continue
            typ = "INCREASE" if abs(sb) > abs(sa) else "REDUCE"
            delta, mark, pos = abs(sb - sa), _mark(b), b
        notional = delta * mark
        if notional < min_notional:
            continue
        events.append({
            "type": typ, "coin": coin, "side": pos["side"], "size": delta, "notional": notional,
            "entry_px": pos["entry_px"], "leverage": pos["leverage"], "liq_px": pos["liq_px"], "upnl": pos["upnl"],
            "detail": {"prev_size": sa, "new_size": sb, "mark": mark,
                       "prev_side": a["side"] if a else None},
        })
    return events


def looks_like_mm(row, thr, n_positions=None):
    """Kembalikan (bool, alasan). Heuristik kasar: perputaran volume sangat tinggi atau banyak posisi dua arah.
    Hanya menandai (flag), tidak membuang wallet."""
    av = max(row.get("account_value", 0), 1.0)
    turnover = row.get("month_vlm", 0) / av
    if turnover >= thr["mm_turnover_ratio"]:
        return True, f"perputaran volume bulanan {turnover:,.0f}x nilai akun"
    if n_positions is not None and n_positions >= thr["mm_min_positions"]:
        return True, f"{n_positions} posisi terbuka sekaligus"
    return False, ""
