"""Fokus wallet + aksi dari tombol Telegram.

Wallet fokus: selalu dialert (melewati ambang nilai/skor/senyap) dan ditandai ⭐. kind "h" = paus Hyperliquid (0x...), "s" = wallet Solana.
Aksi tombol (callback_data, maks 64 byte): F|kind|addr fokus, U|kind|addr cabut, M|h|addr bisukan, N|h|addr aktifkan lagi,
T|s|mint pantau token Solana, T|e|chain|0x.. pantau token EVM, D|e|0x.. / D|s|addr lacak wallet dev.
"""
import re
import time

HEX = re.compile(r"^0x[0-9a-fA-F]{40}$")
B58 = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


def norm(kind, address):
    return address.lower() if kind == "h" else address


def kind_of(address):
    return "h" if HEX.match(address or "") else "s" if B58.match(address or "") else None


def is_focus(db, address):
    return bool(address) and bool(db.one("SELECT 1 AS x FROM focus WHERE address=?", (norm(kind_of(address) or "s", address),)))


def is_muted(db, address):
    return bool(address) and bool(db.one("SELECT 1 AS x FROM tg_muted WHERE address=?", (address.lower(),)))


def list_focus(db):
    return db.q("SELECT address, kind, label, added_at FROM focus ORDER BY added_at DESC")


def set_focus(app, address, label="", kind=None):
    kind = kind or kind_of(address)
    if kind not in ("h", "s") or not (HEX if kind == "h" else B58).match(address or ""):
        raise ValueError("Alamat tidak valid (0x + 40 heksadesimal untuk paus Hyperliquid, atau base58 untuk Solana)")
    address = norm(kind, address)
    db, now = app.db, time.time()
    if kind == "h":
        db.add_manual_wallet(address, label)                      # pastikan dompet dipantau
        db.exec("DELETE FROM tg_muted WHERE address=?", (address,))
    else:
        db.exec("""INSERT INTO sol_watch(address,label,added_at) VALUES(?,?,?) ON CONFLICT(address) DO UPDATE SET
                   label=CASE WHEN excluded.label<>'' THEN excluded.label ELSE label END""", (address, label, now))
    db.exec("""INSERT INTO focus(address,kind,label,added_at) VALUES(?,?,?,?) ON CONFLICT(address) DO UPDATE SET
               label=CASE WHEN excluded.label<>'' THEN excluded.label ELSE label END""", (address, kind, label, now))
    return {"address": address, "kind": kind}


def unset_focus(app, address, kind=None):
    app.db.exec("DELETE FROM focus WHERE address=?", (norm(kind or kind_of(address) or "s", address),))


def mute(app, address, on=True):
    if on:
        app.db.exec("INSERT OR REPLACE INTO tg_muted VALUES(?,?)", (address.lower(), time.time()))
    else:
        app.db.exec("DELETE FROM tg_muted WHERE address=?", (address.lower(),))


def watch_token(app, chain, contract):
    """Masukkan token ke pemindaian + pemantauan dev. chain "s"/101 = Solana, selain itu id chain EVM."""
    if str(chain) in ("s", "101"):
        if not B58.match(contract or ""):
            raise ValueError("Mint Solana tidak valid")
        from .workers.solana import add_sol_token
        add_sol_token(app, contract)
    else:
        from . import services
        services.add_token(app, int(chain), contract)


def track_dev(app, kind, address):
    if kind == "s":
        return set_focus(app, address, "dev", "s")
    if not HEX.match(address or ""):
        raise ValueError("Alamat dev tidak valid")
    app.db.exec("""INSERT INTO dev_watch(address,label,added_at) VALUES(?,?,?) ON CONFLICT(address) DO NOTHING""",
                (address.lower(), "dev", time.time()))
    return {"address": address.lower(), "kind": "e"}


def handle_callback(app, data):
    """Jalankan satu aksi tombol. Mengembalikan (teks toast, kode keadaan baru atau None)."""
    p = (data or "").split("|")
    act = p[0] if p else ""
    try:
        if act == "F" and len(p) == 3:
            set_focus(app, p[2], kind=p[1]); return "⭐ Focus: alerts always on", "focused"
        if act == "U" and len(p) == 3:
            unset_focus(app, p[2], p[1]); return "Focus removed", "unfocused"
        if act == "M" and len(p) == 3:
            mute(app, p[2]); return "🔕 Muted", "muted"
        if act == "N" and len(p) == 3:
            mute(app, p[2], False); return "🔔 Unmuted", "unmuted"
        if act == "T" and len(p) >= 3:
            watch_token(app, p[1] if p[1] != "e" else p[2], p[-1]); return "👁 Watching token", "watching"
        if act == "D" and len(p) == 3:
            track_dev(app, p[1], p[2]); return "👤 Tracking dev wallet", "tracked"
    except ValueError as e:
        return str(e)[:150], None
    return "Unknown action", None
