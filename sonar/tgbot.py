"""Bot Telegram untuk bertanya: /btc, /coin ETH, /token <mint>, /heat, /brief, /thesis BTC, /alerts, /help.
Hanya chat_id yang dikonfigurasi yang dilayani (chat lain diabaikan tanpa balasan). Semua jawaban dari data yang sudah dikumpulkan Sonar;
/thesis memakai kuota OpenAI milikmu hanya bila kamu mengetiknya. Bukan saran finansial."""
import html
import re
import time

from . import fmt, market_alerts, services
from .analysis import confluence, intel, terminal as T, thesis

E = html.escape
SOL = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
EVM = re.compile(r"^0x[0-9a-fA-F]{40}$")

TX = {
    "en": {"help": "<b>Onchain Sonar commands</b>\n/btc, /eth, /sol … or /coin BTC: market summary\n/token &lt;mint&gt;: token risk summary (Solana)\n/heat: meme market heat\n/brief: daily brief now\n/thesis BTC: AI thesis (uses your OpenAI quota)\n/wallets: wallet categories panel (dev, bot, smart money, whale)\n/alerts: alert status\nNFA&amp;DYOR",
           "nocoin": "No recent data for {c}. Only coins Sonar records are available.", "notoken": "Token not known to Sonar yet. Scan it from the dashboard first.", "usage_token": "Usage: /token &lt;Solana mint&gt;  (EVM: /token &lt;chain id&gt; &lt;0x…&gt;)",
           "fund": "Funding", "oi": "OI", "whales": "Whales", "net_long": "net long", "net_short": "net short", "pos": "positions", "conf": "Confluence", "conv": "conviction {c}%",
           "bias": {"bearish": "bearish", "lean_bear": "leans down", "mixed": "mixed", "lean_bull": "leans up", "bullish": "bullish"}, "why": "Why",
           "risk": "Risk", "liq": "Liquidity", "fdv": "FDV", "flags": "Flags", "none": "none", "heat": "Meme market heat", "act": "Activity", "press": "Buy pressure", "qual": "Liquidity", "danger": "Risky tokens",
           "alerts_on": "Market alerts: on", "alerts_off": "Market alerts: off", "alerts24": "Sent in the last 24h: {n}", "th": "move {p}% · 1h {h}% · funding {f}% APR · OI {o}%", "unknown": "Unknown command. Send /help.",
           "ai_off": "AI thesis is off. Enable it in Settings first.", "ai_limit": "Today's AI call limit has been reached.", "ai_fail": "AI thesis failed: {e}", "obs": "Observations", "risks": "Risks", "watch": "Watch", "gaps": "Data gaps", "nfa": "NFA&DYOR",
           "thesis_usage": "Usage: /thesis BTC"},
    "id": {"help": "<b>Perintah Onchain Sonar</b>\n/btc, /eth, /sol … atau /coin BTC: ringkasan pasar\n/token &lt;mint&gt;: ringkasan risiko token (Solana)\n/heat: panas pasar meme\n/brief: ringkasan harian sekarang\n/thesis BTC: AI thesis (memakai kuota OpenAI-mu)\n/wallets: panel kategori dompet (dev, bot, smart money, whale)\n/alerts: status alert\nNFA&amp;DYOR",
           "nocoin": "Belum ada data terbaru untuk {c}. Hanya koin yang direkam Sonar yang tersedia.", "notoken": "Token belum dikenal Sonar. Pindai dulu dari dashboard.", "usage_token": "Pakai: /token &lt;mint Solana&gt;  (EVM: /token &lt;chain id&gt; &lt;0x…&gt;)",
           "fund": "Funding", "oi": "OI", "whales": "Paus", "net_long": "net long", "net_short": "net short", "pos": "posisi", "conf": "Konfluensi", "conv": "keyakinan {c}%",
           "bias": {"bearish": "bearish", "lean_bear": "condong turun", "mixed": "campuran", "lean_bull": "condong naik", "bullish": "bullish"}, "why": "Alasan",
           "risk": "Risiko", "liq": "Likuiditas", "fdv": "FDV", "flags": "Penanda", "none": "tidak ada", "heat": "Panas pasar meme", "act": "Aktivitas", "press": "Tekanan beli", "qual": "Likuiditas", "danger": "Token berisiko",
           "alerts_on": "Alert pasar: aktif", "alerts_off": "Alert pasar: mati", "alerts24": "Terkirim 24 jam terakhir: {n}", "th": "gerak {p}% · 1j {h}% · funding {f}% APR · OI {o}%", "unknown": "Perintah tidak dikenal. Kirim /help.",
           "ai_off": "AI thesis mati. Aktifkan dulu di Pengaturan.", "ai_limit": "Batas panggilan AI hari ini tercapai.", "ai_fail": "AI thesis gagal: {e}", "obs": "Pengamatan", "risks": "Risiko", "watch": "Pantau", "gaps": "Celah data", "nfa": "NFA&DYOR",
           "thesis_usage": "Pakai: /thesis BTC"},
}


def _t(app):
    return TX.get(app.cfg.get("telegram.lang", "en"), TX["en"])


def _px(v):
    return market_alerts._px(v)


def coin_text(app, coin, now=None):
    t, now = _t(app), now or time.time()
    last = app.db.one("SELECT ts FROM oi_hist WHERE coin=? ORDER BY ts DESC LIMIT 1", (coin,))
    if not last or now - last["ts"] > 3600:
        return t["nocoin"].format(c=E(coin))
    try:
        m = services.terminal_market(app, coin)
    except Exception:  # noqa: BLE001 - bila API sedang gagal, pakai data rekaman saja
        m = None
    s = confluence.score(app, coin, now)
    if not m and not s:
        return t["nocoin"].format(c=E(coin))
    L = []
    if m:
        L.append(f"<b>{E(coin)}</b> ${_px(m['mark'])} ({m['chg24']:+.2f}% 24h)")
        L.append(f"{t['fund']} {m['apr']:+.0f}% APR · {t['oi']} {fmt.usd(m['oi_usd'])}")
        w = m["whales"]
        if w["long_usd"] + w["short_usd"] > 0:
            net = w["long_usd"] - w["short_usd"]
            L.append(f"{t['whales']}: {t['net_long'] if net >= 0 else t['net_short']} {fmt.usd(abs(net))} ({w['n_long'] + w['n_short']} {t['pos']})")
    else:
        L.append(f"<b>{E(coin)}</b> ${_px(s['mark'])}")
    if s:
        L.append(f"{t['conf']}: {t['bias'][s['label']]} {s['bias']:+d} · " + t["conv"].format(c=s["conviction"]))
        L.append(f"<i>{t['why']}: " + ", ".join(f"{f['id']} {f['s']:+.1f}" for f in s["factors"]) + "</i>")
    L.append(t["nfa"])
    return "\n".join(L)


def token_text(app, chain, contract):
    t = _t(app)
    c = intel.case(app.db, chain, contract)
    if not c:
        return t["notoken"]
    m = c.get("market") or {}
    v = c["verdict"]
    L = [f"<b>{E(c.get('symbol') or contract[:6])}</b> · {t['risk']} {v['level'].upper() if v.get('level') else '?'}" + (f" ({round(v['score'])}/100)" if v.get("score") is not None else "")]
    if m:
        L.append(f"{t['liq']} {fmt.usd(m.get('liquidity'))} · {t['fdv']} {fmt.usd(m.get('fdv'))} · {m.get('buys_h1')}/{m.get('sells_h1')} buys/sells 1h")
    inds = sorted(c["indicators"], key=lambda i: {"high": 0, "medium": 1, "low": 2}.get(i["severity"], 3))[:4]
    L.append(f"{t['flags']}: " + (", ".join(f"{E(i['id'].replace('_', ' '))} ({i['severity']})" for i in inds) if inds else t["none"]))
    L.append(t["nfa"])
    return "\n".join(L)


def heat_text(app):
    t = _t(app)
    h = intel.heat_index(app.db)
    c = h["components"]
    return (f"<b>{t['heat']}</b>: {h['score']} ({h['label']})\n{t['act']} {c['activity'] * 100:.0f}% · {t['press']} {c['pressure'] * 100:.0f}% · "
            f"{t['qual']} {c['quality'] * 100:.0f}% · {t['danger']} {c['danger'] * 100:.0f}%\n{t['nfa']}")


def alerts_text(app, now=None):
    t, now = _t(app), now or time.time()
    m = app.cfg.get("market_alerts")
    n = sum(1 for v in app.db.kv_get(market_alerts.LOG_KEY, {}).values() if now - v < 86400)
    return "\n".join([t["alerts_on"] if m.get("enabled", True) else t["alerts_off"],
                      t["th"].format(p=m.get("price_move_pct"), h=m.get("hour_move_pct"), f=m.get("funding_apr"), o=m.get("oi_change_pct")), t["alerts24"].format(n=n)])


def thesis_text(app, coin):
    t = _t(app)
    try:
        r = thesis.generate(app, "market", {"coin": coin}, app.cfg.get("telegram.lang", "en"))
    except PermissionError as e:
        return t["ai_limit"] if str(e) == "ai_limit" else t["ai_off"]
    except (ValueError, LookupError) as e:
        return t["ai_fail"].format(e=E(str(e)))
    except Exception as e:  # noqa: BLE001
        return t["ai_fail"].format(e=E(type(e).__name__))
    d = r["thesis"]
    L = [f"<b>AI thesis · {E(coin)}</b>", E(d["summary"])]
    for key, items in (("obs", d["observations"]), ("risks", d["risks"]), ("watch", d["watch"]), ("gaps", d["data_gaps"])):
        if items:
            L += ["", f"<b>{t[key]}</b>"] + [f"• {E(x)}" for x in items]
    L += ["", f"<i>{E(r['model'])} · {d['confidence']}</i>", t["nfa"]]
    return "\n".join(L)


def handle_text(app, text, now=None):
    """Teks perintah -> teks balasan (HTML), atau None bila bukan perintah."""
    text = (text or "").strip()
    if not text.startswith("/"):
        return None
    parts = text.split()
    cmd = parts[0][1:].split("@")[0].lower()
    args = parts[1:]
    t = _t(app)
    if cmd in ("start", "help"):
        return t["help"]
    if cmd == "heat":
        return heat_text(app)
    if cmd == "alerts":
        return alerts_text(app, now)
    if cmd == "brief":
        return market_alerts.render_digest(app, now or time.time(), app.cfg.get("telegram.lang", "en"))
    if cmd == "token":
        if len(args) == 1 and SOL.match(args[0]):
            return token_text(app, "solana", args[0])
        if len(args) == 2 and args[0].isdigit() and EVM.match(args[1]):
            return token_text(app, args[0], args[1])
        return t["usage_token"]
    if cmd == "thesis":
        coin = (args[0] if args else "").upper()
        return thesis_text(app, coin) if T.valid_coin(coin) else t["thesis_usage"]
    coin = (args[0] if cmd == "coin" and args else cmd).upper()
    if T.valid_coin(coin) and app.db.one("SELECT 1 AS x FROM oi_hist WHERE coin=? LIMIT 1", (coin,)):
        return coin_text(app, coin, now)
    return t["unknown"] if cmd != "coin" else t["nocoin"].format(c=E(coin or "?"))
