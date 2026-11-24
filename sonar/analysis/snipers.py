"""Pelacak keluarnya sniper/bundle: wallet yang membeli di slot peluncuran (atau beberapa slot setelahnya) sering menjadi bot.
Saat mereka mulai menjual, pemegang lain berisiko menjadi likuiditas keluar. Sonar memantau total kepemilikan mereka dan memberi tahu
bila turun jauh dari puncaknya. Hanya wallet yang terdeteksi saat pemindaian; deteksi bot bersifat heuristik. Bukan saran finansial.
"""
from __future__ import annotations

KINDS = ("bundle", "sniper")
MAX_WALLETS = 8
MIN_PEAK_PCT = 1.0        # abaikan token yang puncak kepemilikan sniper-nya kurang dari ini (% suplai)
MIN_DROP_PCT = 1.0        # penurunan minimal (% suplai)
MIN_DROP_RATIO = 0.4      # dan minimal sekian bagian dari puncaknya


def initial_state(bundle):
    """Keadaan awal dari hasil analyze_bundle, atau None bila tidak ada wallet sniper/bundle yang bermakna."""
    ws = sorted([w for w in (bundle or {}).get("wallets", []) if w.get("kind") in KINDS and w.get("pct")], key=lambda w: -w["pct"])[:MAX_WALLETS]
    peak = sum(w["pct"] for w in ws)
    if not ws or peak < MIN_PEAK_PCT:
        return None
    return {"wallets": [{"owner": w["owner"], "kind": w["kind"]} for w in ws], "peak": peak, "cur": peak}


def exit_decision(state, cur, min_peak=MIN_PEAK_PCT, min_drop=MIN_DROP_PCT, ratio=MIN_DROP_RATIO):
    """(keluar?, turun) dengan membandingkan total kepemilikan sekarang dengan puncak."""
    peak = max(state["peak"], cur)
    drop = peak - cur
    return (peak >= min_peak and drop >= min_drop and drop >= ratio * peak), drop
