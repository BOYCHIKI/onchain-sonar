"""Tombol inline untuk alert Telegram: aksi (callback) + tautan (url https saja; localhost ditolak Telegram)."""
from . import focus as F
from .tgformat import DEX_SLUG, explorer

LBL = {
    "en": {"focus": "⭐ Focus", "unfocus": "✓ Focused · remove", "mute": "🔕 Mute", "unmute": "🔔 Unmute", "watch": "👁 Watch token",
           "dev": "👤 Track dev", "wallet": "⭐ Track wallet", "done_watch": "✓ Watching", "done_dev": "✓ Tracking"},
    "id": {"focus": "⭐ Fokus", "unfocus": "✓ Fokus · cabut", "mute": "🔕 Bisukan", "unmute": "🔔 Aktifkan", "watch": "👁 Pantau token",
           "dev": "👤 Lacak dev", "wallet": "⭐ Lacak wallet", "done_watch": "✓ Dipantau", "done_dev": "✓ Dilacak"},
}


def _labels(lang):
    return LBL.get(lang, LBL["en"])


def _cb(text, data):
    return {"text": text, "callback_data": data} if len(data.encode()) <= 64 else None


def _url(text, u):
    return {"text": text, "url": u} if u and u.startswith("https://") else None


def _clean(rows):
    rows = [[b for b in r if b] for r in rows]
    return [r for r in rows if r]


def markup(app, ev, lang="en"):
    L, db = _labels(lang), app.db
    d, addr, kind = ev.get("detail") or {}, ev.get("address") or "", ev.get("kind")
    rows = []
    if kind == "HL" and F.HEX.match(addr):
        a = addr.lower()
        foc = F.is_focus(db, a)
        row = [_cb(L["unfocus"], "U|h|" + a) if foc else _cb(L["focus"], "F|h|" + a)]
        if not foc:
            row.append(_cb(L["unmute"], "N|h|" + a) if F.is_muted(db, a) else _cb(L["mute"], "M|h|" + a))
        rows += [row, [_url("Hypurrscan", "https://hypurrscan.io/address/" + a)]]
    elif kind == "SOLW":
        mint = d.get("mint")
        foc = F.is_focus(db, addr)
        rows.append([_cb(L["unfocus"], "U|s|" + addr) if foc else _cb(L["wallet"], "F|s|" + addr),
                     _cb(L["watch"], "T|s|" + mint) if mint else None])
        if mint:
            rows.append([_url("DexScreener", f"https://dexscreener.com/solana/{mint}"), _url("Solscan", explorer(101, "token", mint))])
    elif kind in ("DEV", "SIGNAL"):
        if kind == "SIGNAL" and d.get("source") not in ("meme_new", "meme_spike", "gmgn_cluster"):
            return None
        cid = str(d.get("chain") or "")
        contract = d.get("mint") or d.get("contract")
        sol = cid == "101" or bool(d.get("mint"))
        row = []
        if kind == "DEV" and F.kind_of(addr):
            row.append(_cb(L["dev"], f"D|{'s' if sol else 'e'}|{addr}"))
        if contract and (sol or cid.isdigit()):
            row.append(_cb(L["watch"], f"T|s|{contract}" if sol else f"T|e|{cid}|{contract}"))
        slug = DEX_SLUG.get(101 if sol else int(cid)) if (sol or cid.isdigit()) else None
        rows += [row, [_url("DexScreener", f"https://dexscreener.com/{slug}/{contract}" if slug and contract else d.get("url"))]]
    else:
        return None
    rows = _clean(rows)
    return {"inline_keyboard": rows} if rows else None


def toggled(markup_in, clicked, lang="en"):
    """Salin keyboard pesan, ganti hanya tombol yang diklik ke keadaan berikutnya (tanpa perlu mengingat event aslinya)."""
    L, out = _labels(lang), []
    for row in (markup_in or {}).get("inline_keyboard", []):
        new = []
        for b in row:
            if b.get("callback_data") == clicked:
                act, _, rest = clicked.partition("|")
                nxt = {"F": (L["unfocus"], "U|" + rest), "U": (L["focus"], "F|" + rest), "M": (L["unmute"], "N|" + rest),
                       "N": (L["mute"], "M|" + rest), "T": (L["done_watch"], "X|-"), "D": (L["done_dev"], "X|-")}.get(act)
                if nxt:
                    b = {"text": nxt[0], "callback_data": nxt[1]}
            new.append(b)
        out.append(new)
    return {"inline_keyboard": out}
