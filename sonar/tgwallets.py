"""Panel dompet di Telegram: /wallets membuka menu tombol (Dev, Bot, Smart money, Whale). Pilih kategori -> daftar dompet beserta alasan;
tombol "Kembali" menuju menu. Callback data: "W|menu" atau "W|<kategori>" (di bawah 64 byte). Hanya chat yang dikonfigurasi yang dilayani."""
import html

from .analysis import rank, walletcat

E = html.escape
EMOJI = {"rank": "🏆", "dev": "👨‍💻", "bot": "🤖", "smart": "🧠", "whale": "🐋"}
TX = {
    "en": {"title": "<b>Wallet categories</b>", "pick": "Pick a category to see its wallets.", "back": "⬅️ Back",
           "rank": "Ranking", "d_rank": "biggest 30-day profit across platforms", "dev": "Dev", "bot": "Bot", "smart": "Smart money", "whale": "Whale",
           "d_dev": "creators of tokens Sonar scanned", "d_bot": "bots/MM and launch snipers", "d_smart": "high-quality, profitable traders", "d_whale": "large tracked accounts",
           "empty": "No wallets in this category yet.", "more": "+{n} more in the dashboard",
           "note": "Heuristics from Sonar data, not facts. A wallet can be in several categories. NFA&amp;DYOR."},
    "id": {"title": "<b>Kategori dompet</b>", "pick": "Pilih kategori untuk melihat dompetnya.", "back": "⬅️ Kembali",
           "rank": "Peringkat", "d_rank": "profit 30 hari terbesar lintas platform", "dev": "Dev", "bot": "Bot", "smart": "Smart money", "whale": "Whale",
           "d_dev": "pembuat token yang dipindai Sonar", "d_bot": "bot/MM dan sniper peluncuran", "d_smart": "trader berkualitas dan profit", "d_whale": "akun besar yang dipantau",
           "empty": "Belum ada dompet di kategori ini.", "more": "+{n} lagi di dashboard",
           "note": "Heuristik dari data Sonar, bukan fakta. Satu dompet bisa masuk beberapa kategori. NFA&amp;DYOR."},
}


def _t(app):
    return TX.get(app.cfg.get("telegram.lang", "en"), TX["en"])


def _short(a):
    return a if len(a) <= 14 else a[:6] + "…" + a[-4:]


def _menu_markup(t, counts):
    btn = lambda c: {"text": f"{EMOJI[c]} {t[c]} · {counts.get(c, 0)}", "callback_data": f"W|{c}"}
    return {"inline_keyboard": [[btn("rank")], [btn("dev"), btn("bot")], [btn("smart"), btn("whale")]]}


def panel(app, cat="menu", per=8):
    """(teks HTML, reply_markup) untuk menu atau satu kategori."""
    t = _t(app)
    data = walletcat.groups(app.db, limit=per)
    counts = dict(data["counts"])
    rk = rank.leaderboard(app.db, "all", "30d", per)
    counts["rank"] = sum(rk["counts"].values())
    if cat == "rank":
        return _rank_view(t, rk, counts)
    if cat not in walletcat.CATS:
        lines = [t["title"], t["pick"], ""] + [f"{EMOJI[c]} <b>{t[c]}</b> · {counts[c]} — {t['d_' + c]}" for c in ("rank",) + walletcat.CATS] + ["", t["note"]]
        return "\n".join(lines), _menu_markup(t, counts)
    items = data["groups"][cat]
    lines = [f"{EMOJI[cat]} <b>{t[cat]}</b> · {counts[cat]}", f"<i>{t['d_' + cat]}</i>", ""]
    if not items:
        lines.append(t["empty"])
    for x in items:
        name = f"<b>{E(x['name'])}</b> · " if x["name"] else ""
        lines.append(f"• {name}<code>{E(_short(x['address']))}</code> · {E(x['chain'])}\n   {E(x['reason'])}")
    if counts[cat] > len(items):
        lines.append("\n" + t["more"].format(n=counts[cat] - len(items)))
    lines += ["", t["note"]]
    mk = _menu_markup(t, counts)
    mk["inline_keyboard"].append([{"text": t["back"], "callback_data": "W|menu"}])
    return "\n".join(lines), mk


def _usd(v):
    v = v or 0
    a = abs(v)
    return ("-" if v < 0 else "") + "$" + (f"{a / 1e6:.2f}M" if a >= 1e6 else f"{a / 1e3:.0f}K" if a >= 1e3 else f"{a:.0f}")


def _rank_view(t, rk, counts):
    lines = [f"{EMOJI['rank']} <b>{t['rank']}</b> · {counts['rank']}", f"<i>{t['d_rank']}</i>", ""]
    if not rk["rows"]:
        lines.append(t["empty"])
    for r in rk["rows"]:
        name = f"<b>{E(r['name'])}</b> · " if r["name"] else ""
        where = (" · " + ", ".join(r["coins"])) if r["coins"] else ""
        lines.append(f"{r['rank']}. {name}<code>{E(_short(r['address']))}</code>\n   {E(r['platform_name'])} · {_usd(r['pnl'])}{E(where)}")
    lines += ["", t["note"]]
    mk = _menu_markup(t, counts)
    mk["inline_keyboard"].append([{"text": t["back"], "callback_data": "W|menu"}])
    return "\n".join(lines), mk
