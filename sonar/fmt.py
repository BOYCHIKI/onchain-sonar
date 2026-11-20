"""Format angka/waktu dalam gaya Indonesia (USD + IDR)."""
import time


def short_addr(a, n=4):
    return a if not a or len(a) < 12 else f"{a[:n + 2]}…{a[-n:]}"


def _compact(v):
    a = abs(v)
    for lim, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= lim:
            return f"{v / lim:.2f}{suf}"
    return f"{v:,.0f}" if a >= 100 else f"{v:,.2f}"


def usd(v):
    if v is None:
        return "—"
    return ("-" if v < 0 else "") + "$" + _compact(abs(v))


def idr(v, rate):
    if v is None:
        return "—"
    x = abs(v) * rate
    for lim, suf in ((1e12, " T"), (1e9, " M"), (1e6, " jt"), (1e3, " rb")):
        if x >= lim:
            s = f"{x / lim:,.1f}".replace(",", "_").replace(".", ",").replace("_", ".")
            return ("-" if v < 0 else "") + "Rp " + s + suf
    return ("-" if v < 0 else "") + "Rp " + f"{x:,.0f}".replace(",", ".")


def both(v, rate):
    return f"{usd(v)} (≈ {idr(v, rate)})"


def duration_id(secs):
    s = int(abs(secs))
    if s < 60:
        return f"{s} dtk"
    if s < 3600:
        m, r = divmod(s, 60)
        return f"{m} mnt" + (f" {r} dtk" if r else "")
    if s < 86400:
        h, r = divmod(s, 3600)
        return f"{h} jam" + (f" {r // 60} mnt" if r // 60 else "")
    d, r = divmod(s, 86400)
    return f"{d} hari" + (f" {r // 3600} jam" if r // 3600 else "")


def duration(secs, lang="id"):
    if lang != "en":
        return duration_id(secs)
    s = int(abs(secs))
    if s < 60:
        return f"{s} s"
    if s < 3600:
        m, r = divmod(s, 60)
        return f"{m} min" + (f" {r} s" if r else "")
    if s < 86400:
        h, r = divmod(s, 3600)
        return f"{h} h" + (f" {r // 60} min" if r // 60 else "")
    d, r = divmod(s, 86400)
    return f"{d} d" + (f" {r // 3600} h" if r // 3600 else "")


def ts_id(ts):
    return time.strftime("%d %b %Y %H:%M:%S", time.gmtime(ts)) + " UTC"


def num(v, digits=4):
    if v is None:
        return "—"
    a = abs(v)
    if a >= 1e9:
        return f"{v / 1e9:.2f}B"
    if a >= 1e6:
        return f"{v / 1e6:.2f}M"
    if a >= 1e3:
        return f"{v:,.2f}"
    return f"{v:.{digits}g}"
