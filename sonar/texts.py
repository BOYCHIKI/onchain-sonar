"""Teks untuk event & pesan Telegram. Pemformatan pesan ada di `tgformat.py` (dua bahasa, tata letak rapi)."""
from . import fmt, tgformat

TYPE_ID = {"OPEN": "BUKA", "INCREASE": "TAMBAH", "REDUCE": "KURANGI", "CLOSE": "TUTUP", "FLIP": "BALIK ARAH"}


def hl_title(ev):
    return f"{TYPE_ID.get(ev['type'], ev['type'])} {ev['side']} {ev['coin']}"


def history_line(ev, lang="id"):
    return tgformat.history_line(ev, lang)


def telegram_text(ev, label, rate, history=None, quality=None, lang="id", extra=None):
    return tgformat.render(ev, label, rate, history, quality, lang, extra)
