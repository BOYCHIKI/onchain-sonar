"""Pelacak narasi: mengelompokkan perp Hyperliquid per tema (AI, meme, L1, DeFi, ...) lalu meranking tiap tema.

Data hanya dari snapshot pasar yang sudah ada (perubahan 24 jam, volume, funding). Pemetaan koin ke narasi adalah daftar statis yang
bisa salah/usang; satu koin bisa masuk beberapa narasi. Bukan saran finansial dan bukan sinyal beli.
"""
from __future__ import annotations

NARRATIVES: dict[str, tuple[str, ...]] = {
    "AI": ("TAO", "WLD", "VVV", "FET", "RENDER", "NEAR", "ARKM"),
    "Meme": ("kPEPE", "DOGE", "TRUMP", "FARTCOIN", "PUMP", "kBONK", "WIF", "kSHIB"),
    "Layer 1": ("SOL", "ETH", "AVAX", "SUI", "NEAR", "ADA", "DOT", "TRX", "BNB", "HYPE"),
    "DeFi": ("AAVE", "UNI", "CRV", "ENA", "LINK", "HYPE", "LIT"),
    "Privacy": ("ZEC", "XMR"),
    "Majors": ("BTC", "ETH", "XRP", "BNB"),
}
MIN_COINS = 2


def build(markets: list[dict]) -> dict:
    """Ranking narasi dari daftar pasar terminal. Skor = rata-rata perubahan 24j berbobot volume (akar volume agar satu koin raksasa tidak mendominasi)."""
    by = {m["coin"]: m for m in markets if m.get("coin")}
    rows = []
    for name, coins in NARRATIVES.items():
        ms = [by[c] for c in coins if c in by and by[c].get("chg24") is not None]
        if len(ms) < MIN_COINS:
            continue
        w = [max(float(m.get("vol24") or 0), 1.0) ** 0.5 for m in ms]
        chg = sum(float(m["chg24"]) * x for m, x in zip(ms, w)) / sum(w)
        up = sum(1 for m in ms if float(m["chg24"]) > 0)
        fund = [float(m["funding"]) for m in ms if m.get("funding") is not None]
        ranked = sorted(ms, key=lambda m: float(m["chg24"]), reverse=True)
        rows.append({
            "name": name, "chg24": round(chg, 2), "breadth": round(up / len(ms), 2), "coins": len(ms),
            "vol24": round(sum(float(m.get("vol24") or 0) for m in ms)),
            "funding": (sum(fund) / len(fund)) if fund else None,
            "leader": {"coin": ranked[0]["coin"], "chg24": ranked[0]["chg24"]},
            "laggard": {"coin": ranked[-1]["coin"], "chg24": ranked[-1]["chg24"]},
            "members": [m["coin"] for m in ranked],
            "detail": [{k: m.get(k) for k in ("coin", "mark", "chg24", "vol24", "funding", "oi_usd")} for m in ranked],
        })
    rows.sort(key=lambda r: r["chg24"], reverse=True)
    return {"narratives": rows, "note": "Pemetaan koin ke narasi bersifat statis dan perkiraan. Data 24 jam dari perp Hyperliquid; bukan saran finansial."}
