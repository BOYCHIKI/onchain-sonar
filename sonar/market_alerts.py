"""Alert pasar ke Telegram: pergerakan harga (24 jam dan 1 jam), funding ekstrem, lonjakan/penurunan open interest, dan klaster likuidasi
paus di dekat harga. Semua dari data Hyperliquid yang sudah direkam Sonar (tanpa API tambahan). Dedupe: kunci + cooldown tersimpan di kv,
jadi restart tidak mengulang pesan. Peta likuidasi hanya memuat posisi wallet yang dipantau (bukan seluruh pasar)."""
import html
import time

from . import fmt
from .analysis import terminal as T

E = html.escape
LOG_KEY = "mkt_alert_log"

TX = {
    "en": {"px24": "PRICE MOVE · 24H", "px1h": "PRICE MOVE · 1H", "fund": "FUNDING EXTREME", "oi": "OPEN INTEREST SHIFT", "liq": "LIQUIDATION CLUSTER",
           "mark": "Mark", "fund_l": "Funding", "oi_l": "Open interest", "up": "up", "down": "down", "in24": "in 24h", "in1h": "in 1h",
           "fund_pos": "Longs pay shorts: crowded long, squeeze risk is on the long side.", "fund_neg": "Shorts pay longs: crowded short, squeeze risk is on the short side.",
           "oi_up": "Open interest rose: new positions are being opened.", "oi_dn": "Open interest fell: positions are being closed.",
           "liq_short": "Tracked whale SHORTS liquidate {d}% above the mark", "liq_long": "Tracked whale LONGS liquidate {d}% below the mark",
           "cluster": "{n} position(s) · {usd} notional within ±{s}%", "scope": "Tracked whales only, not the whole market.", "nfa": "NFA&DYOR",
           "grp": "MARKET ALERTS · {n}", "s_px24": "{sign}{v}% in 24h", "s_px1h": "{sign}{v}% in 1h", "s_fund": "funding {v:+.0f}% APR", "s_oi": "open interest {v:+.1f}% in 1h",
           "s_liq": "{usd} of whale {side}s liquidate {d}% {dir} price", "above": "above", "below": "below", "short": "short", "long": "long",
           "brief": "DAILY BRIEF", "alerts24": "Alerts in the last 24h: {n}", "heat": "Meme market heat: {score} ({label})", "devs": "Dev alerts in 24h: {n}", "conv": "conviction {c}%",
           "bias": {"bearish": "bearish", "lean_bear": "leans down", "mixed": "mixed", "lean_bull": "leans up", "bullish": "bullish"}, "nodata": "Not enough recorded data yet.",
           "track": "Track record (strong scores, {h}h): {hit}% moved the same way, {n} samples.", "heur": "Heuristic from recorded data, not a prediction."},
    "id": {"px24": "PERGERAKAN HARGA · 24J", "px1h": "PERGERAKAN HARGA · 1J", "fund": "FUNDING EKSTREM", "oi": "PERGESERAN OPEN INTEREST", "liq": "KLASTER LIKUIDASI",
           "mark": "Harga mark", "fund_l": "Funding", "oi_l": "Open interest", "up": "naik", "down": "turun", "in24": "dalam 24 jam", "in1h": "dalam 1 jam",
           "fund_pos": "Long membayar short: posisi long ramai, risiko squeeze ada di sisi long.", "fund_neg": "Short membayar long: posisi short ramai, risiko squeeze ada di sisi short.",
           "oi_up": "Open interest naik: posisi baru sedang dibuka.", "oi_dn": "Open interest turun: posisi sedang ditutup.",
           "liq_short": "SHORT paus yang dipantau terlikuidasi {d}% di atas harga mark", "liq_long": "LONG paus yang dipantau terlikuidasi {d}% di bawah harga mark",
           "cluster": "{n} posisi · {usd} notional dalam ±{s}%", "scope": "Hanya paus yang dipantau, bukan seluruh pasar.", "nfa": "NFA&DYOR",
           "grp": "ALERT PASAR · {n}", "s_px24": "{sign}{v}% dalam 24 jam", "s_px1h": "{sign}{v}% dalam 1 jam", "s_fund": "funding {v:+.0f}% APR", "s_oi": "open interest {v:+.1f}% dalam 1 jam",
           "s_liq": "{usd} {side} paus terlikuidasi {d}% {dir} harga", "above": "di atas", "below": "di bawah", "short": "short", "long": "long",
           "brief": "RINGKASAN HARIAN", "alerts24": "Alert 24 jam terakhir: {n}", "heat": "Panas pasar meme: {score} ({label})", "devs": "Alert dev dalam 24 jam: {n}", "conv": "keyakinan {c}%",
           "bias": {"bearish": "bearish", "lean_bear": "condong turun", "mixed": "campuran", "lean_bull": "condong naik", "bullish": "bullish"}, "nodata": "Data rekaman belum cukup.",
           "track": "Jejak rekam (skor kuat, {h} jam): {hit}% searah, {n} sampel.", "heur": "Heuristik dari data rekaman, bukan prediksi."},
}


def _px(v):
    return f"{v:,.0f}" if v >= 1000 else f"{v:,.2f}" if v >= 1 else f"{v:.5g}"


def _hist_ago(db, coin, now, min_age=3000, max_age=5400):
    """Sampel oi_hist terdekat yang berumur >= min_age detik (tapi tidak lebih tua dari max_age), atau None."""
    return db.one("SELECT ts, oi_usd, mark FROM oi_hist WHERE coin=? AND ts<=? AND ts>=? ORDER BY ts DESC LIMIT 1", (coin, now - min_age, now - max_age))


def detect(app, ctxs, now=None):
    """Daftar kandidat alert [{key, type, coin, ...}] dari kondisi saat ini (belum dedupe)."""
    now = now or time.time()
    db, m = app.db, app.cfg.get("market_alerts")
    out = []
    day = time.strftime("%Y%m%d", time.gmtime(now))
    for coin in m.get("coins", []):
        c = ctxs.get(coin)
        if not c or not c.get("mark"):
            continue
        mark = c["mark"]
        apr = c["funding"] * 24 * 365 * 100
        base = {"coin": coin, "mark": mark, "apr": apr}
        step = float(m.get("price_move_pct", 5))
        if c.get("prev") and step > 0:
            chg = (mark / c["prev"] - 1) * 100
            if abs(chg) >= step:
                lvl = int(abs(chg) // step)
                out.append({**base, "type": "px24", "chg": chg, "key": f"px24:{coin}:{'u' if chg > 0 else 'd'}:{lvl}:{day}", "cool": 0})
        old = _hist_ago(db, coin, now)
        if old and old["mark"]:
            chg1 = (mark / old["mark"] - 1) * 100
            if abs(chg1) >= float(m.get("hour_move_pct", 3)):
                out.append({**base, "type": "px1h", "chg": chg1, "key": f"px1h:{coin}:{'u' if chg1 > 0 else 'd'}", "cool": 1})
            oi_now = c["oi"] * mark
            if old["oi_usd"] and oi_now:
                dchg = (oi_now / old["oi_usd"] - 1) * 100
                if abs(dchg) >= float(m.get("oi_change_pct", 8)):
                    out.append({**base, "type": "oi", "chg": dchg, "oi_usd": oi_now, "key": f"oi:{coin}:{'u' if dchg > 0 else 'd'}", "cool": 1})
        if abs(apr) >= float(m.get("funding_apr", 100)):
            out.append({**base, "type": "fund", "key": f"fund:{coin}:{'p' if apr > 0 else 'n'}", "cool": 1})
        span = float(m.get("liq_near_pct", 5)) / 100
        lm = T.liq_map(db, coin, mark, span=span, bins=20)
        for side, usd in (("short", lm["short_usd"]), ("long", lm["long_usd"])):
            if usd >= float(m.get("liq_min_usd", 5_000_000)):
                bins = [b for b in lm["bins"] if b[side + "_usd"]]
                n = sum(b["n"] for b in bins)
                mid = sum(((b["lo"] + b["hi"]) / 2) * b[side + "_usd"] for b in bins) / usd
                out.append({**base, "type": "liq", "side": side, "usd": usd, "n": n, "dist": abs(mid / mark - 1) * 100, "span": span * 100, "key": f"liq:{coin}:{side}", "cool": 1})
    return out


def render(a, lang, rate=None):
    t = TX.get(lang, TX["en"])
    ty, coin, mark = a["type"], a["coin"], a["mark"]
    head = {"px24": "📈" if a.get("chg", 0) > 0 else "📉", "px1h": "⚡", "fund": "💸", "oi": "📊", "liq": "🎯"}[ty]
    L = [f"{head} <b>{t[ty]}</b>"]
    if ty in ("px24", "px1h"):
        L.append(f"<b>{E(coin)}</b> {t['up'] if a['chg'] > 0 else t['down']} <b>{abs(a['chg']):.2f}%</b> {t['in24'] if ty == 'px24' else t['in1h']}")
        L.append(f"{t['mark']} ${_px(mark)} · {t['fund_l']} {a['apr']:+.0f}% APR")
    elif ty == "fund":
        L.append(f"<b>{E(coin)}</b> {t['fund_l']} <b>{a['apr']:+.0f}% APR</b> · {t['mark']} ${_px(mark)}")
        L.append(t["fund_pos"] if a["apr"] > 0 else t["fund_neg"])
    elif ty == "oi":
        L.append(f"<b>{E(coin)}</b> {t['oi_l']} <b>{a['chg']:+.1f}%</b> {t['in1h']} · {fmt.usd(a['oi_usd'])}")
        L.append(t["oi_up"] if a["chg"] > 0 else t["oi_dn"])
    else:
        dist = f"{a['dist']:.1f}"
        L.append(f"<b>{E(coin)}</b> · " + t["liq_short" if a["side"] == "short" else "liq_long"].format(d=dist))
        L.append(t["cluster"].format(n=a["n"], usd=fmt.usd(a["usd"]), s=f"{a['span']:g}"))
        L.append(f"<i>{t['scope']}</i>")
    L.append(t["nfa"])
    return "\n".join(L)


def short_line(a, lang):
    t = TX.get(lang, TX["en"])
    ty = a["type"]
    if ty in ("px24", "px1h"):
        return ("📈 " if a["chg"] > 0 else "📉 ") + t["s_" + ty].format(sign="+" if a["chg"] > 0 else "−", v=f"{abs(a['chg']):.2f}")
    if ty == "fund":
        return "💸 " + t["s_fund"].format(v=a["apr"])
    if ty == "oi":
        return "📊 " + t["s_oi"].format(v=a["chg"])
    return "🎯 " + t["s_liq"].format(usd=fmt.usd(a["usd"]), side=t[a["side"]], d=f"{a['dist']:.1f}", dir=t["above" if a["side"] == "short" else "below"])


def render_group(alerts, lang):
    """Beberapa alert dalam satu putaran -> satu pesan, dikelompokkan per koin (lebih tenang daripada banjir pesan)."""
    t = TX.get(lang, TX["en"])
    L = [f"🔔 <b>{t['grp'].format(n=len(alerts))}</b>"]
    for coin in dict.fromkeys(a["coin"] for a in alerts):
        grp = [a for a in alerts if a["coin"] == coin]
        L.append(f"\n<b>{E(coin)}</b> · ${_px(grp[0]['mark'])}")
        L += [short_line(a, lang) for a in grp]
    L.append("\n" + t["nfa"])
    return "\n".join(L)


def render_digest(app, now, lang):
    """Ringkasan harian: arah per koin (konfluensi), jumlah alert 24 jam, panas meme, alert dev, dan jejak rekam bila sampel cukup."""
    from .analysis import confluence, intel
    t = TX.get(lang, TX["en"])
    L = [f"🗞 <b>{t['brief']}</b> · {time.strftime('%Y-%m-%d', time.localtime(now))}", ""]
    scores = confluence.all_scores(app, now)
    for s in scores:
        mom = next((f["v"] for f in s["factors"] if f["id"] == "momentum"), None)
        L.append(f"<b>{E(s['coin'])}</b> ${_px(s['mark'])}" + (f" ({mom:+.1f}%)" if mom is not None else "") + f" · {t['bias'][s['label']]} {s['bias']:+d}, " + t["conv"].format(c=s["conviction"]))
    if not scores:
        L.append(t["nodata"])
    log = app.db.kv_get(LOG_KEY, {})
    L.append("")
    L.append(t["alerts24"].format(n=sum(1 for v in log.values() if now - v < 86400)))
    ndev = app.db.one("SELECT COUNT(*) AS n FROM events WHERE kind='DEV' AND ts>?", (now - 86400,))["n"]
    if ndev:
        L.append(t["devs"].format(n=ndev))
    h = intel.heat_index(app.db, now)
    if h["raw"]["active_pools"] >= 10:
        L.append(t["heat"].format(score=h["score"], label=h["label"]))
    tr = confluence.evaluate(app.db, now)["horizons"].get("24") or {}
    if (tr.get("n") or 0) >= 20:
        L.append(t["track"].format(h=24, hit=tr["hit_rate"], n=tr["n"]))
    L += ["", f"<i>{t['heur']}</i>", t["nfa"]]
    return "\n".join(L)


def send_digest(app, now=None):
    """Satu ringkasan per hari (jam lokal >= market_alerts.digest_hour). Mengembalikan 1 bila terkirim."""
    now = now or time.time()
    m = app.cfg.get("market_alerts")
    tg = app.telegram()
    if not m.get("digest", True) or not tg.configured:
        return 0
    lt = time.localtime(now)
    day = time.strftime("%Y%m%d", lt)
    if lt.tm_hour < int(m.get("digest_hour", 8)) or app.db.kv_get("mkt_digest_day", "") == day:
        return 0
    tg.send(render_digest(app, now, app.cfg.get("telegram.lang", "en")), silent=True)          # ringkasan tidak perlu membunyikan HP
    app.db.kv_set("mkt_digest_day", day)
    return 1


def process(app, now=None):
    """Satu putaran: ambil konteks pasar, deteksi, dedupe/cooldown, kirim. Alert yang jatuh tempo bersamaan digabung jadi satu pesan.
    Saat pasar ramai (banyak alert dalam 1 jam), cooldown alert berulang diperpanjang agar tidak membanjiri."""
    now = now or time.time()
    m = app.cfg.get("market_alerts")
    tg = app.telegram()
    if not m.get("enabled", True) or not tg.configured:
        return 0
    log = {k: v for k, v in app.db.kv_get(LOG_KEY, {}).items() if now - v < 2 * 86400}
    cool = float(m.get("cooldown_min", 240)) * 60
    if sum(1 for v in log.values() if now - v < 3600) >= int(m.get("busy_n", 6)):
        cool *= float(m.get("busy_cooldown_x", 2.5))
    lang, silent = app.cfg.get("telegram.lang", "en"), bool(m.get("silent", False))
    due = []
    try:
        for a in detect(app, app.hyperliquid().asset_ctxs(), now):
            if len(due) >= int(m.get("max_per_cycle", 4)):
                break
            last = log.get(a["key"])
            if last is not None and (not a["cool"] or now - last < cool):
                continue
            due.append(a)
        if len(due) > 1 and m.get("group", True):
            tg.send(render_group(due, lang), silent=silent)
            for a in due:
                log[a["key"]] = now
        else:
            for a in due:                                        # satu alert (atau mode gabung dimatikan): satu pesan per alert
                tg.send(render(a, lang, app.cfg.get("idr_rate")), silent=silent)
                log[a["key"]] = now
    finally:
        app.db.kv_set(LOG_KEY, log)
    try:
        send_digest(app, now)
    except Exception:  # noqa: BLE001 - ringkasan hanya pelengkap; alert utama tetap berjalan
        pass
    return len(due)
