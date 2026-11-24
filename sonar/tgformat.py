"""Format pesan Telegram (HTML): judul beremoji, angka rapi dengan `$`, alamat bisa disalin sekali ketuk, tautan ringkas.
Dua bahasa: "id" (default) dan "en" (`telegram.lang`). Semua teks dinamis di-escape; tautan hanya http(s).
Telegram HTML hanya mengizinkan tag b, i, u, s, a, code, pre, jadi tata letak memakai baris dan emoji (tanpa tabel).
Prinsip: gampang dibaca sekilas saat pasar cepat. Disclaimer hanya satu baris pendek pada alert meme/sinyal/dev."""
import html
import math
import time

from . import fmt

E = html.escape

CHAINS = {1: ("Ethereum", "https://etherscan.io"), 56: ("BNB Chain", "https://bscscan.com"), 8453: ("Base", "https://basescan.org"),
          42161: ("Arbitrum", "https://arbiscan.io"), 10: ("Optimism", "https://optimistic.etherscan.io"),
          137: ("Polygon", "https://polygonscan.com"), 43114: ("Avalanche", "https://snowtrace.io"), 101: ("Solana", "https://solscan.io")}

T = {
    "id": {
        "whale": "PAUS", "score": "Skor", "history": "Riwayat posisi", "nfa": "NFA&DYOR",
        "actions": {"OPEN": "BUKA", "INCREASE": "TAMBAH", "REDUCE": "KURANGI", "CLOSE": "TUTUP", "FLIP": "BALIK ARAH"},
        "liq": "Likuiditas", "buys": "beli", "sells": "jual", "flags": "Peringatan", "noflags": "tidak ada peringatan", "conf": "Keyakinan",
        "confs": {"tinggi": "Tinggi", "sedang": "Sedang", "rendah": "Rendah"}, "contract": "Kontrak", "supply": "dari suplai",
        "left": "Sisa", "wallets": "wallet di klaster", "gmcl": "CLUSTER SMART MONEY", "gm_note": "{n} wallet smart money membeli dalam {m} mnt · total {usd}", "tok_age": "umur", "devw": "Dev", "risk": "Risiko", "lv": {"high": "TINGGI", "medium": "SEDANG", "low": "RENDAH", "unknown": "?"}, "sniper_exit": "SNIPER/BUNDLE MULAI KELUAR", "dev_sell": "ALERT DEV · PENJUALAN", "dev_move": "ALERT DEV · PEMINDAHAN", "dev_split": "ALERT DEV · PECAH WALLET",
        "dev_lp": "ALERT DEV · TARIK DARI POOL", "dev": "ALERT DEV", "solw": "WALLET SOLANA", "buy": "BELI", "sell": "JUAL", "wallet": "Dompet",
        "tx": "Transaksi", "token": "Token", "maxlev": "Leverage maks.",
        "delist_note": "Perp ini akan di-delist. Periksa posisi Anda.", "sig": "SINYAL PRA-LISTING", "spike": "LONJAKAN AKTIVITAS", "meme": "RADAR MEME BARU", "listing": "HYPERLIQUID · PERP BARU",
        "delist": "HYPERLIQUID · DELISTING", "spot": "HYPERLIQUID · TOKEN SPOT BARU", "mm": "SINYAL PRA-LISTING · MARKET MAKER", "devdeploy": "DEV PANTAUAN MERILIS KONTRAK",
        "test": "Tes notifikasi berhasil. Beginilah tampilan alert Anda.", "spot_user": "dibuat pengguna (HIP-1)", "spot_canon": "kanonik",
        "dup": "TICKER KEMBAR", "dup_note": "simbol sama muncul {m} mnt lalu dengan kontrak lain: waspada tiruan. Kontrak pertama:",
        "flagmap": {"very_new": "Baru sekali", "thin_liq": "Likuiditas tipis", "fdv_high": "FDV jauh di atas likuiditas", "no_sells": "Tanpa penjual (honeypot?)",
                    "fake_liq": "Likuiditas mencurigakan", "dev_high": "Risiko dev tinggi"},
    },
    "en": {
        "whale": "WHALE", "score": "Score", "history": "Position history", "nfa": "NFA&DYOR",
        "actions": {"OPEN": "OPEN", "INCREASE": "INCREASE", "REDUCE": "REDUCE", "CLOSE": "CLOSE", "FLIP": "FLIP"},
        "liq": "Liquidity", "buys": "buys", "sells": "sells", "flags": "Flags", "noflags": "no flags", "conf": "Confidence",
        "confs": {"tinggi": "High", "sedang": "Medium", "rendah": "Low"}, "contract": "Contract", "supply": "of supply",
        "left": "Remaining", "wallets": "wallets in the cluster", "gmcl": "SMART MONEY CLUSTER", "gm_note": "{n} smart-money wallets bought within {m} min · total {usd}", "tok_age": "age", "devw": "Dev", "risk": "Risk", "lv": {"high": "HIGH", "medium": "MEDIUM", "low": "LOW", "unknown": "?"}, "sniper_exit": "SNIPERS/BUNDLE EXITING", "dev_sell": "DEV ALERT · SELL", "dev_move": "DEV ALERT · MOVED TOKENS", "dev_split": "DEV ALERT · SPLIT WALLETS",
        "dev_lp": "DEV ALERT · PULLED FROM POOL", "dev": "DEV ALERT", "solw": "SOLANA WALLET", "buy": "BUY", "sell": "SELL", "wallet": "Wallet",
        "tx": "Transaction", "token": "Token", "maxlev": "Max leverage",
        "delist_note": "This perp is being delisted. Check your positions.", "sig": "PRE-LISTING SIGNAL", "spike": "ACTIVITY SPIKE", "meme": "NEW MEME RADAR", "listing": "HYPERLIQUID · NEW PERP",
        "delist": "HYPERLIQUID · DELISTING", "spot": "HYPERLIQUID · NEW SPOT TOKEN", "mm": "PRE-LISTING SIGNAL · MARKET MAKER", "devdeploy": "WATCHED DEV DEPLOYED A CONTRACT",
        "test": "Notification test succeeded. This is what your alerts look like.", "spot_user": "user-created (HIP-1)", "spot_canon": "canonical",
        "dup": "DUPLICATE TICKER", "dup_note": "same symbol appeared {m} min ago with a different contract: possible copycat. First contract:",
        "flagmap": {"very_new": "Very new", "thin_liq": "Thin liquidity", "fdv_high": "FDV far above liquidity", "no_sells": "No sellers (honeypot?)",
                    "fake_liq": "Suspicious liquidity", "dev_high": "High dev risk"},
    },
}
SRC_EMOJI = {"meme_new": "🆕", "meme_spike": "🔥", "hl_listing": "🚀", "hl_delist": "⛔", "hl_spot": "🪙", "github_pr": "🏦", "github_commit": "🏦", "mm_wallet": "🏦", "dev_deploy": "👨‍💻", "gmgn_cluster": "🧠"}
DEV_EMOJI = {"SNIPER_EXIT": "🎯", "DEV_SELL": "🚨", "DEV_MOVE": "⚠️", "DEV_SPLIT": "✂️", "DEV_LP": "💧"}


def tr(lang):
    return T.get(lang, T["id"])


def link(url, label):
    if not url or not str(url).startswith(("http://", "https://")):
        return ""
    return f'<a href="{E(str(url), quote=True)}">{E(label)}</a>'


def price(x):
    """Harga ala bursa: >= $1.000 tanpa desimal ($61,930), $1-$999 dua desimal ($37.51), di bawah $1 empat angka signifikan ($0.001235)."""
    if x is None or x == 0:
        return "—"
    a = abs(x)
    if a >= 1000:
        return f"${x:,.0f}"
    if a >= 1:
        return f"${x:,.2f}"
    n = min(12, max(4, 3 - int(math.floor(math.log10(a)))))
    return f"${x:.{n}f}"


def signed_usd(v):
    v = v or 0
    return ("+" if v >= 0 else "-") + fmt.usd(abs(v))


def chain_name(cid):
    try:
        return CHAINS.get(int(cid), (f"chain {cid}", None))[0]
    except (TypeError, ValueError):
        return str(cid or "")


def explorer(cid, kind, value):
    try:
        base = CHAINS.get(int(cid))
    except (TypeError, ValueError):
        base = None
    if not base or not value:
        return ""
    return f"{base[1]}/{'token' if kind == 'token' else 'tx'}/{value}"


def src_label(url):
    u = str(url or "")
    for key, name in (("dexscreener.com", "DexScreener"), ("github.com", "GitHub"), ("hyperliquid.xyz", "Hyperliquid")):
        if key in u:
            return name
    return "Source"


def hl_title(ev, lang="id"):
    return f"{tr(lang)['actions'].get(ev['type'], ev['type'])} {ev['side']} {ev['coin']}"


def history_line(ev, lang="id"):
    t = time.strftime("%H:%M", time.gmtime(ev["ts"]))
    return f"{t} UTC  {hl_title(ev, lang)}  {fmt.usd(ev['notional'])}"


def dir_icon(ev):
    """Warna judul = arah PAPARAN, bukan sekadar sisi: tambah/buka LONG hijau, SHORT merah, kurangi/tutup kuning, balik arah 🔄."""
    typ = ev.get("type")
    if typ == "FLIP":
        return "🔄"
    if typ in ("REDUCE", "CLOSE"):
        return "🟡⬇️"
    return "🟢" if ev.get("side") == "LONG" else "🔴"


def render(ev, label="", rate=0, history=None, quality=None, lang="id", extra=None):
    k = ev["kind"]
    if k == "SIGNAL":
        return _signal(ev, lang, extra or {})
    if k == "DEV":
        return _dev(ev, lang, extra or {})
    if k == "SOLW":
        return _solw(ev, lang, extra or {})
    if k == "EVMW":
        return _evmw(ev, lang)
    return _whale(ev, label, rate, history, quality, lang, extra or {})


def _contract_block(t, cid, contract):
    if not contract:
        return []
    return [f"📋 {t['contract']} ({E(chain_name(cid))}):" if cid else f"📋 {t['contract']}:", f"<code>{E(str(contract))}</code>"]


def _whale(ev, label, rate, history, quality, lang, extra=None):
    t = tr(lang)
    addr = ev["address"]
    head = f"{dir_icon(ev)} <b>{t['whale']} · {E(hl_title(ev, lang))}</b>" + (" ⭐" if (extra or {}).get("focus") else "")
    val = f"<b>{fmt.usd(ev['notional'])}</b> (≈ {fmt.idr(ev['notional'], rate)})"
    if quality and quality.get("score") is not None:
        val += f" · 🎯 {t['score']} <b>{quality['score']:.0f}/100 ({E(str(quality['grade']))})</b>"
    who = " · ".join(x for x in ((f"<b>{E(label)}</b>" if label else ""), link(f"https://hypurrscan.io/address/{addr}", "Hypurrscan")) if x)
    lines = [head, val, f"👛 {who}", f"<code>{E(addr)}</code>",
             f"📍 Entry <b>{price(ev.get('entry_px'))}</b> · {ev.get('leverage') or 0:.0f}x · Liq <b>{price(ev.get('liq_px'))}</b>",
             f"📊 uPnL <b>{signed_usd(ev.get('upnl'))}</b>"]
    if history and len(history) > 1:
        lines += ["", f"🕘 {t['history']}:"] + [f"• {E(h)}" for h in history[-8:]]
    return "\n".join(lines)


def _flags_line(t, flags):
    if not flags:
        return f"✅ {t['flags']}: {t['noflags']}"
    return f"⚠️ <b>{t['flags']}:</b> " + " · ".join(E(t["flagmap"].get(f, f)) for f in flags)


def _signal(ev, lang, extra):
    t = tr(lang)
    d = ev.get("detail", {}) or {}
    src, tick, cid = d.get("source") or "", d.get("ticker") or ev.get("coin") or "", d.get("chain")
    emoji = SRC_EMOJI.get(src, "📡")
    head = {"meme_new": t["meme"], "meme_spike": t["spike"], "hl_listing": t["listing"], "hl_delist": t["delist"], "hl_spot": t["spot"], "mm_wallet": t["mm"],
            "dev_deploy": t["devdeploy"], "gmgn_cluster": t["gmcl"]}.get(src) or (f"{t['sig']} · {'GITHUB PR' if src == 'github_pr' else 'GITHUB COMMIT'}" if src.startswith("github") else t["sig"])
    lines = [f"{emoji} <b>{E(head)}{' · ' + E(str(tick)) if tick else ''}</b>"]
    dup = extra.get("dup")
    if dup:
        lines += [f"⚠️ <b>{t['dup']}</b> · " + t["dup_note"].format(m=dup["minutes"]), f"<code>{E(dup['contract'])}</code>"]
    if src in ("meme_new", "meme_spike") and d.get("liquidity") is not None:
        lines += [f"📍 {E(chain_name(cid))} · 💧 {t['liq']} <b>{fmt.usd(d['liquidity'])}</b> · FDV {fmt.usd(d.get('fdv') or 0)}",
                  f"🟢 {d.get('buys', 0)} {t['buys']} / 🔴 {d.get('sells', 0)} {t['sells']} (1h)", _flags_line(t, d.get("flags") or [])]
        if src == "meme_spike" and d.get("spike"):
            sp = d["spike"]
            lines.insert(1, f"🔥 {sp['before']} → {sp['after']} ({sp['ratio']}×) · {sp['minutes']} min")
    elif src == "hl_listing" and (d.get("max_leverage") or d.get("dex")):
        lines.append(f"⚡ <b>{E(str(tick))}</b>" + (f" · {t['maxlev']} <b>{d['max_leverage']}x</b>" if d.get("max_leverage") else "") + (f" · HIP-3 dex <b>{E(str(d['dex']))}</b>" if d.get("dex") else ""))
    elif src == "gmgn_cluster":
        lines.append(f"🧠 {t['gm_note'].format(n=d.get('wallets', 0), m=d.get('minutes', 0), usd=fmt.usd(d.get('total_usd') or 0))}")
        if d.get("names"):
            lines.append("👛 " + " · ".join(E(str(x)) for x in d["names"][:3]))
        if d.get("kol"):
            lines.append(f"📣 +{d['kol']} KOL")
    elif src == "hl_delist":
        lines.append(f"🛑 {t['delist_note']}")
    elif src == "hl_spot":
        lines.append(f"🪙 <b>{E(str(tick))}</b> · " + (t["spot_canon"] if d.get("canonical") else t["spot_user"]))
    else:
        lines.append(E(ev.get("title") or ""))
    if d.get("confidence") and src != "hl_delist":
        lines.append(f"🎯 {t['conf']}: <b>{E(t['confs'].get(d['confidence'], str(d['confidence'])))}</b>")
    links = [x for x in (link(d.get("url"), src_label(d.get("url"))),
                         link(explorer(cid, "token", d.get("contract")), "Solscan" if str(cid) == "101" else "Explorer")) if x]
    block = _contract_block(t, cid, d.get("contract"))
    if block:
        lines += block
    if links:
        lines.append("🔗 " + " · ".join(links))
    lines.append(f"<i>⚠️ {t['nfa']}</i>")
    return "\n".join(lines)


DEX_SLUG = {1: "ethereum", 56: "bsc", 8453: "base", 42161: "arbitrum", 10: "optimism", 137: "polygon", 43114: "avalanche", 101: "solana"}


def _dev(ev, lang, extra=None):
    t = tr(lang)
    d = ev.get("detail", {}) or {}
    tok = (extra or {}).get("tok") or {}
    typ = ev.get("type") or "DEV_SELL"
    head = t.get({"SNIPER_EXIT": "sniper_exit", "DEV_SELL": "dev_sell", "DEV_MOVE": "dev_move", "DEV_SPLIT": "dev_split", "DEV_LP": "dev_lp"}.get(typ, "dev"), t["dev"])
    cid = d.get("chain")
    contract = d.get("contract") or d.get("mint")
    lines = [f"{DEV_EMOJI.get(typ, '🚨')} <b>{E(head)} · {E(str(ev.get('coin') or '?'))}</b> · {E(chain_name(cid))}"]
    if tok.get("name") or tok.get("age") is not None:  # identitas token: nama lengkap + umur sejak peluncuran
        nm = f"<b>{E(tok['name'])}</b>" if tok.get("name") else ""
        age = f"{t['tok_age']} {fmt.duration(tok['age'], lang)}" if tok.get("age") is not None else ""
        lines.append("🪙 " + " · ".join(x for x in (nm, age) if x))
    if ev.get("address"):
        owner = (extra or {}).get("owner")
        lines.append(f"👤 {t['devw']} <code>{E(ev['address'])}</code>" + (f" · <b>{E(owner)}</b>" if owner else ""))
    if d.get("pct") is not None:
        lines.append(f"📉 <b>{d['pct']:.2f}%</b> {t['supply']}" + (f" · {t['left']} <b>{d['left']:.2f}%</b>" if d.get("left") is not None else ""))
    if tok.get("level"):
        icon = {"high": "🔴", "medium": "🟠", "low": "🟢"}.get(tok["level"], "⚪")
        lines.append(f"🛡 {t['risk']}: {icon} <b>{t['lv'].get(tok['level'], '?')}</b>" + (f" ({tok['risk']:.0f}/100)" if tok.get("risk") is not None else ""))
    if (d.get("wallets") or 0) > 1:
        lines.append(f"👥 {d['wallets']} {t['wallets']}")
    if d.get("pct") is None and d.get("left") is None:
        lines.append(E(ev.get("title") or ""))
    lines += _contract_block(t, cid, contract)
    dex = f"https://dexscreener.com/{DEX_SLUG[cid]}/{contract}" if contract and cid in DEX_SLUG else ""
    links = [x for x in (link(explorer(cid, "token", contract), t["token"]), link(dex, "DexScreener"), link(explorer(cid, "tx", d.get("hash")), t["tx"])) if x]
    if links:
        lines.append("🔗 " + " · ".join(links))
    lines.append(f"<i>⚠️ {t['nfa']}</i>")
    return "\n".join(lines)


def _evmw(ev, lang):
    d = ev.get("detail", {}) or {}
    incoming = ev.get("type") == "IN"
    who = d.get("label") or ""
    cid = d.get("chain") or 1
    lines = [f"{'📥' if incoming else '📤'} <b>EVM · {'IN' if incoming else 'OUT'} {E(str(ev.get('coin') or '?'))}</b> · {E(chain_name(cid))}",
             "👛 " + (f"<b>{E(who)}</b> · " if who else "") + f"<code>{E(ev.get('address') or '')}</code>"]
    if ev.get("size"):
        lines.append(f"🔢 {ev['size']:,.2f} {E(str(ev.get('coin') or ''))}")
    if d.get("other"):
        lines.append(f"↔️ <code>{E(str(d['other']))}</code>")
    lines += _contract_block(tr(lang), cid, d.get("contract"))
    lines.append("⚠️ " + ("Large incoming transfers are often airdrops/spam, not buys." if lang == "en" else "Transfer masuk besar sering airdrop/spam, bukan pembelian."))
    return "\n".join(lines)


def _solw(ev, lang, extra=None):
    t = tr(lang)
    d = ev.get("detail", {}) or {}
    buy = ev.get("type") == "BUY"
    usd = f" · ≈ <b>{fmt.usd(ev['notional'])}</b>" if ev.get("notional") else ""
    who = d.get("label") or ""
    lines = [f"{'🟢' if buy else '🔴'} <b>{t['solw']} · {t['buy'] if buy else t['sell']} {E(str(ev.get('coin') or '?'))}</b>{usd}" + (" ⭐" if (extra or {}).get("focus") else "")]
    addr = ev.get("address") or ""
    lines.append("👛 " + (f"<b>{E(who)}</b> · " if who else "") + f"<code>{E(addr)}</code>")
    lines += _contract_block(t, 101, d.get("mint"))
    links = [x for x in (link(explorer(101, "token", d.get("mint")), t["token"]), link(explorer(101, "tx", d.get("sig")), t["tx"])) if x]
    if links:
        lines.append("🔗 " + " · ".join(links))
    return "\n".join(lines)


def sample(lang="id", rate=18254):
    """Contoh alert paus untuk tombol 'Tes Telegram' (data fiktif)."""
    ev = {"kind": "HL", "type": "INCREASE", "side": "LONG", "coin": "BTC", "address": "0x" + "ab" * 20, "notional": 660_020, "entry_px": 61930.0,
          "leverage": 20, "liq_px": 343200.0, "upnl": -29990.0, "ts": time.time()}
    return f"✅ {tr(lang)['test']}\n\n" + render(ev, "Sample", rate, None, {"score": 85, "grade": "A"}, lang)
