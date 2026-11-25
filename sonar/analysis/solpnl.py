"""Profit terealisasi dompet Solana dihitung dari riwayat swap (Helius), tanpa bergantung pada ringkasan swap tiap DEX.

Dasar: perubahan saldo dompet di tiap transaksi bertipe SWAP. Satu swap dihitung bila tepat SATU token non-quote berubah saldonya dan sisi quote
(SOL / wSOL / USDC / USDT) berlawanan arah. Swap multi-token dilewati (dilaporkan). Biaya dihitung ulang (fee payer dikembalikan).
Biaya rata-rata per token: untung = hasil jual - biaya rata-rata x jumlah dijual. SOL dikonversi dengan harga SOL SAAT INI (perkiraan).
Hanya yang terealisasi (token yang belum dijual tidak dihitung). Dompet berfrekuensi sangat tinggi ditandai bot dan riwayatnya biasanya terpotong. Bukan saran finansial.
"""
from __future__ import annotations

import math

WSOL = "So11111111111111111111111111111111111111112"
STABLES = {"EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"}      # USDC, USDT
LAMPORTS = 1e9
DUST = 1e-9
HFT_SWAPS_PER_DAY = 150
HFT_MIN_SWAPS = 60


def _amount(change):
    raw = change.get("rawTokenAmount") or {}
    try:
        return int(raw.get("tokenAmount") or 0) / (10 ** int(raw.get("decimals") or 0))
    except (TypeError, ValueError):
        return 0.0


def parse_swap(tx, wallet, sol_usd):
    """Satu transaksi Helius -> {ts, sig, mint, side, qty, usd} atau None (bukan swap sederhana). usd = nilai quote (selalu positif)."""
    if tx.get("type") != "SWAP" or not wallet or not sol_usd:
        return None
    sol = 0.0
    for a in tx.get("accountData") or []:
        if a.get("account") == wallet:
            sol += (a.get("nativeBalanceChange") or 0) / LAMPORTS
    if tx.get("feePayer") == wallet:
        sol += (tx.get("fee") or 0) / LAMPORTS                      # biaya jaringan bukan bagian dari harga swap
    stable, tokens = 0.0, {}
    for a in tx.get("accountData") or []:
        for ch in a.get("tokenBalanceChanges") or []:
            if ch.get("userAccount") != wallet:
                continue
            mint, amt = ch.get("mint"), _amount(ch)
            if mint == WSOL:
                sol += amt
            elif mint in STABLES:
                stable += amt
            else:
                tokens[mint] = tokens.get(mint, 0.0) + amt
    tokens = {m: v for m, v in tokens.items() if abs(v) > DUST}
    quote = sol * sol_usd + stable                                      # perubahan nilai quote (USD): negatif = membayar
    if abs(quote) < 0.01:
        return None
    # arah dari sisi quote: membayar -> beli token yang saldonya NAIK; menerima -> jual token yang saldonya TURUN.
    # Token lain (debu, sisa rute agregator) diabaikan; bila yang searah tidak tepat satu, swap dilewati.
    side = "BUY" if quote < 0 else "SELL"
    same = {m: v for m, v in tokens.items() if (v > 0) == (side == "BUY")}
    if len(same) != 1:
        return None
    mint, qty = next(iter(same.items()))
    return {"ts": tx.get("timestamp") or 0, "sig": tx.get("signature"), "mint": mint, "side": side, "qty": abs(qty), "usd": abs(quote)}


EARLY_MC_USD = 250_000          # masuk pada kapitalisasi pasar sekecil ini dianggap "awal"
MIN_CLOSED = 10                 # jumlah token yang sudah ditutup untuk keyakinan penuh pada skor


def compute(trades, now, windows=(7, 30), supply_of=None):
    """Hitung profit terealisasi dan metrik kualitas dari daftar swap (urut waktu otomatis). None bila tidak ada swap.
    supply_of(mint) -> suplai token (satuan UI) atau None, dipakai menghitung kapitalisasi pasar saat masuk."""
    if not trades:
        return None
    pos, realized, per_token, cogs, entry = {}, [], {}, 0.0, {}
    for t in sorted(trades, key=lambda x: x["ts"]):
        p = pos.setdefault(t["mint"], {"qty": 0.0, "cost": 0.0})
        if t["side"] == "BUY":
            entry.setdefault(t["mint"], t["usd"] / t["qty"] if t["qty"] else None)              # harga masuk pertama per token
            p["qty"] += t["qty"]
            p["cost"] += t["usd"]
        elif p["qty"] > DUST:
            sold = min(t["qty"], p["qty"])
            avg = p["cost"] / p["qty"]
            proceeds = t["usd"] * (sold / t["qty"])                      # bagian hasil jual yang cocok dengan stok yang tercatat
            pnl = proceeds - avg * sold
            cogs += avg * sold
            p["qty"] -= sold
            p["cost"] -= avg * sold
            realized.append((t["ts"], pnl))
            per_token[t["mint"]] = per_token.get(t["mint"], 0.0) + pnl
    span = max((max(x["ts"] for x in trades) - min(x["ts"] for x in trades)) / 86400, 1 / 24)
    out = {f"pnl_{w}d": sum(p for ts, p in realized if ts >= now - w * 86400) for w in windows}
    out["pnl_all"] = sum(p for _, p in realized)
    gross_win = sum(v for v in per_token.values() if v > 0)
    gross_loss = -sum(v for v in per_token.values() if v < 0)
    wins = sum(1 for v in per_token.values() if v > 0)
    mcs = []
    for m in per_token:
        px, sup = entry.get(m), (supply_of(m) if supply_of else None)
        if px and sup:
            mcs.append(px * sup)
    mcs.sort()
    out.update(swaps=len(trades), tokens=len(per_token), win_rate=(wins / len(per_token)) if per_token else None, span_days=round(span, 2),
               swaps_per_day=round(len(trades) / span, 1), volume=sum(t["usd"] for t in trades),
               roi=(out["pnl_all"] / cogs) if cogs > 0 else None,
               profit_factor=(gross_win / gross_loss) if gross_loss > 0 else (None if gross_win == 0 else 99.0),
               top_win_share=(max(per_token.values()) / gross_win) if gross_win > 0 else None,
               median_entry_mc=(mcs[len(mcs) // 2] if mcs else None), early_pct=(sum(1 for x in mcs if x <= EARLY_MC_USD) / len(mcs)) if mcs else None)
    out["hft"] = out["swaps_per_day"] >= HFT_SWAPS_PER_DAY and len(trades) >= HFT_MIN_SWAPS      # rentetan singkat swap dari manusia bukan bot
    out["score"] = quality_score(out)
    return out


def grade_of(score):
    return "?" if score is None else "A" if score >= 75 else "B" if score >= 60 else "C" if score >= 45 else "D"


def quality_score(m):
    """Skor 0-100 yang menghukum sampel kecil dan profit dari satu trade. None untuk bot atau tanpa token yang sudah ditutup.
    Bobot: profit (35%), ROI (25%), win rate (20%), profit factor (20%); dikalikan keyakinan = min(1, token ditutup / 10); x0,7 bila satu token > 70% total keuntungan."""
    if m.get("hft") or not m.get("tokens"):
        return None
    pnl = max(m.get("pnl_30d") or 0, m.get("pnl_all") or 0) if (m.get("span_days") or 0) < 30 else (m.get("pnl_30d") or 0)
    if pnl <= 0:
        return 0.0
    profit = min(1.0, math.log10(1 + pnl) / 5)                        # $100 ribu ~ penuh
    roi = min(1.0, max(0.0, (m.get("roi") or 0)))                      # ROI 100% ~ penuh
    win = m.get("win_rate") or 0.0
    pf = m.get("profit_factor")
    pff = 1.0 if pf is None else min(1.0, max(0.0, (pf - 1) / 3))     # pf 4 ~ penuh; tanpa kerugian sama sekali = penuh
    conf = min(1.0, m["tokens"] / MIN_CLOSED)
    luck = 0.7 if (m.get("top_win_share") or 0) > 0.7 else 1.0
    return round(100 * conf * luck * (0.35 * profit + 0.25 * roi + 0.20 * win + 0.20 * pff), 1)
