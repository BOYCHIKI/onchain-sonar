"""Skor kualitas paus (0-100) dari riwayat fill + riwayat portofolio Hyperliquid.

Tujuan: membedakan trader yang konsisten dari yang hanya beruntung satu kali, dan dari bot/market-maker yang tidak bisa diikuti.
Sumber data (semuanya publik):
  - `userFillsByTime` (dengan fallback `userFills`): statistik per-trade (win rate, profit factor tangguh, porsi untung terbesar).
    Untuk akun berfrekuensi tinggi, API hanya menyimpan fill terbaru (ribuan fill = beberapa menit/jam), jadi rentang fill pendek itu WAJAR.
  - `portfolio` (riwayat nilai akun + PnL kumulatif, jendela bulan & sepanjang waktu): dipakai untuk drawdown dan konsistensi
    jangka panjang, karena tidak terpotong seperti fill dan sudah memuat PnL belum terealisasi.
Komponen skor: win rate 25%, profit factor tangguh (tanpa trade untung terbesar) 25%, konsistensi 20%, anti-keberuntungan 15%, drawdown 15%.
Drawdown dinilai dari DUA sisi: % terhadap rata-rata nilai akun (batas 15%) dan terhadap laba (drawdown >= 1x laba = nol).
Keyakinan = min(1, trade/30) * min(1, horizon_hari/7); skor dikecilkan ke nilai netral bila keyakinan rendah.
Batas skor: frekuensi tinggi (> 200 trade/hari) maksimal 40 (market maker/HFT sulit diikuti); win rate > 97% maksimal 70
(pola tidak lazim: arbitrase/hedge). Hanya perkiraan, bukan saran finansial.
"""
import time

QV = 3  # versi rumus; naik => skor lama dihitung ulang otomatis
MIN_TRADES = 5
FULL_CONF_TRADES = 30
FULL_CONF_DAYS = 7.0
HFT_PER_DAY = 200.0
HFT_CAP, ARB_CAP, ARB_WR = 40.0, 70.0, 0.97


def _clip(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def grade_of(score):
    if score is None:
        return "?"
    return "A" if score >= 75 else "B" if score >= 60 else "C" if score >= 45 else "D"


def group_trades(fills):
    """Kelompokkan fill penutup menjadi trade. Mengembalikan list {coin, ts, pnl} berurutan waktu."""
    by = {}
    for f in fills:
        d = (f.get("dir") or "")
        closing = d.startswith("Close") or d.startswith("Liquidat") or f.get("closed_pnl")
        if not closing:
            continue
        k = (f["coin"], f.get("oid") if f.get("oid") is not None else f["ts"])
        t = by.setdefault(k, {"coin": f["coin"], "ts": f["ts"], "pnl": 0.0})
        t["pnl"] += f["closed_pnl"] - abs(f.get("fee") or 0.0)
        t["ts"] = max(t["ts"], f["ts"])
    return sorted(by.values(), key=lambda t: t["ts"])


def curve_stats(av, pnl):
    """Statistik dari kurva PnL kumulatif (list (ts, nilai)) dan nilai akun. Drawdown diukur dari puncak PnL (mulai 0)."""
    if len(pnl) < 3:
        return None
    vals = [v for _, v in pnl]
    avs = [v for _, v in av]
    avg_av = (sum(avs) / len(avs)) if avs else 0.0
    aligned = len(avs) == len(vals)
    peak = max_dd = max_pct = 0.0
    for i, v in enumerate(vals):
        peak = max(peak, v)
        max_dd = max(max_dd, peak - v)
        # persen terhadap nilai akun PADA TITIK WAKTU yang sama (akun tumbuh: jangan dibagi rata-rata masa lalu yang kecil)
        max_pct = max(max_pct, (peak - v) / max(avs[i] if aligned else avg_av, 1.0))
    gain = vals[-1]
    steps = [b - a for a, b in zip(vals, vals[1:]) if b != a]
    return {"dd_usd": max_dd, "avg_av": avg_av, "gain": gain,
            "dd_pct": _clip(max_pct),
            "dd_vs_gain": (max_dd / gain) if gain > 0 else (1.0 if max_dd > 0 else 0.0),
            "pos_share": (sum(1 for s in steps if s > 0) / len(steps)) if steps else 0.0,
            "n_points": len(pnl), "days": (pnl[-1][0] - pnl[0][0]) / 86400.0}


def _from_portfolio(portfolio):
    """Ambil drawdown (% dari bulan terakhir; rasio-ke-laba terburuk dari bulan & sepanjang waktu), konsistensi (bulan), umur akun."""
    if not portfolio:
        return None
    m = curve_stats(portfolio.get("month", {}).get("av", []), portfolio.get("month", {}).get("pnl", []))
    a = curve_stats(portfolio.get("allTime", {}).get("av", []), portfolio.get("allTime", {}).get("pnl", []))
    if not m and not a:
        return None
    used = [x for x in (m, a) if x]
    # persen drawdown dari 30 hari terakhir (perilaku sekarang); rasio terhadap laba dari yang terburuk antara bulan & sepanjang waktu
    return {"dd_pct": (m or a)["dd_pct"], "dd_vs_gain": max(x["dd_vs_gain"] for x in used),
            "dd_usd": max(x["dd_usd"] for x in used), "pos_share": (m or a)["pos_share"],
            "hist_days": a["days"] if a else m["days"], "month_gain": m["gain"] if m else None}


def score_fills(fills, account_value=0.0, portfolio=None):
    trades = group_trades(fills)
    n = len(trades)
    span = 0.0
    if fills:
        ts = [f["ts"] for f in fills]
        span = round((max(ts) - min(ts)) / 86400, 4)
    out = {"score": None, "grade": "?", "n_trades": n, "win_rate": None, "profit_factor": None, "pos_day_share": None,
           "top_win_share": None, "max_dd_pct": None, "total_pnl": sum(t["pnl"] for t in trades), "avg_win": None,
           "avg_loss": None, "span_days": span, "detail": {"v": QV}}
    if n < MIN_TRADES:
        return out
    wins = [t["pnl"] for t in trades if t["pnl"] > 0]
    losses = [-t["pnl"] for t in trades if t["pnl"] < 0]
    decided = len(wins) + len(losses)
    win_rate = len(wins) / decided if decided else 0.0
    gw, gl = sum(wins), sum(losses)
    pf = min((gw / gl) if gl > 0 else (5.0 if gw > 0 else 0.0), 5.0)
    # profit factor "tangguh": buang satu trade untung terbesar supaya satu keberuntungan tidak mengerek skor
    gw_rob = gw - (max(wins) if wins else 0.0)
    pf_rob = min((gw_rob / gl) if gl > 0 else (5.0 if gw_rob > 0 else 0.0), 5.0)
    top_share = (max(wins) / gw) if gw > 0 else 1.0
    days = {}
    for t in trades:
        d = int(t["ts"] // 86400)
        days[d] = days.get(d, 0.0) + t["pnl"]

    pf_port = _from_portfolio(portfolio)
    if pf_port:  # jangka panjang & sudah memuat PnL belum terealisasi
        dd_pct, dd_gain, dd_usd = pf_port["dd_pct"], pf_port["dd_vs_gain"], pf_port["dd_usd"]
        consistency, horizon, src = pf_port["pos_share"], min(30.0, max(pf_port["hist_days"], span)), "portfolio"
    else:  # cadangan: hanya dari kurva PnL fill yang terambil
        cum = peak = max_dd = 0.0
        for t in trades:
            cum += t["pnl"]
            peak = max(peak, cum)
            max_dd = max(max_dd, peak - cum)
        dd_usd = max_dd
        dd_pct = _clip(max_dd / max(account_value or 0.0, peak, 1.0))
        dd_gain = (max_dd / cum) if cum > 0 else (1.0 if max_dd > 0 else 0.0)
        consistency, horizon, src = sum(1 for v in days.values() if v > 0) / len(days), span, "fills"

    parts = {
        "win_rate": _clip((win_rate - 0.40) / 0.30),
        "profit_factor": _clip((pf_rob - 1.0) / 2.0),
        "consistency": _clip((consistency - 0.40) / 0.40),
        "no_luck": 1.0 - _clip((top_share - 0.25) / 0.50),
        "drawdown": 0.5 * (1.0 - _clip(dd_pct / 0.15)) + 0.5 * (1.0 - _clip(dd_gain / 1.0)),
    }
    raw = (0.25 * parts["win_rate"] + 0.25 * parts["profit_factor"] + 0.20 * parts["consistency"]
           + 0.15 * parts["no_luck"] + 0.15 * parts["drawdown"])
    conf = min(1.0, n / FULL_CONF_TRADES) * min(1.0, horizon / FULL_CONF_DAYS)
    score = 100 * (conf * raw + (1 - conf) * 0.30)
    per_day = n / max(span, 1 / 24)
    hft = n >= FULL_CONF_TRADES and per_day > HFT_PER_DAY
    arb = n >= FULL_CONF_TRADES and win_rate > ARB_WR
    if hft:
        score = min(score, HFT_CAP)
    if arb:
        score = min(score, ARB_CAP)
    score = round(score, 1)
    out.update(score=score, grade=grade_of(score), win_rate=round(win_rate, 4), profit_factor=round(pf, 3),
               pos_day_share=round(consistency, 4), top_win_share=round(top_share, 4), max_dd_pct=round(dd_pct, 4),
               avg_win=(gw / len(wins)) if wins else 0.0, avg_loss=(gl / len(losses)) if losses else 0.0,
               detail={"v": QV, "pf_robust": round(pf_rob, 3), "parts": {k: round(v, 3) for k, v in parts.items()},
                       "confidence": round(conf, 2), "n_days": len(days), "n_wins": len(wins), "n_losses": len(losses),
                       "dd_vs_gain": round(dd_gain, 3), "dd_usd": round(dd_usd, 2), "dd_source": src,
                       "horizon_days": round(horizon, 2), "hist_days": round(pf_port["hist_days"], 1) if pf_port else None,
                       "trades_per_day": round(per_day, 1), "hft": hft, "arb_like": arb})
    return out


def refresh_quality(app, now=None):
    """Hitung ulang skor paus yang basi atau berversi lama (maks. quality_batch per putaran, hormati batas laju API)."""
    now = now or time.time()
    thr = app.cfg.get("hyperliquid")
    stale = now - float(thr.get("quality_refresh_seconds", 21600))
    rows = app.db.q("""SELECT w.address, w.account_value FROM wallets w LEFT JOIN wallet_quality q ON q.address=w.address
                       WHERE w.watched=1 AND (q.updated_at IS NULL OR q.updated_at<? OR COALESCE(json_extract(q.detail,'$.v'),0)<?)
                       ORDER BY q.updated_at IS NOT NULL, q.updated_at, w.account_value DESC LIMIT ?""",
                    (stale, QV, int(thr.get("quality_batch", 10))))
    hl, done, errs = app.hyperliquid(), 0, 0
    for w in rows:
        try:
            try:
                fills = hl.fills_history(w["address"], days=int(thr.get("quality_lookback_days", 30)),
                                         max_pages=int(thr.get("quality_fill_pages", 5)), now=now)
            except Exception:  # userFillsByTime gagal -> cadangan userFills (2000 fill terbaru)
                fills = hl.user_fills(w["address"])
            try:
                port = hl.portfolio(w["address"])
            except Exception:  # tanpa portofolio, skor memakai kurva fill saja
                port = None
            q = score_fills(fills, w["account_value"], port)
            app.db.save_quality(w["address"], q, now)
            done += 1
        except Exception as e:  # satu dompet gagal tidak menghentikan yang lain
            errs += 1
            app.db.kv_set("quality_last_error", f"{w['address']}: {e}")
    return done, errs
