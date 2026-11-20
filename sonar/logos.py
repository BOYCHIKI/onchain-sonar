"""Logo token yang SESUAI aslinya dan aman.

- Kunci = jenis + identitas, BUKAN simbol: token tiruan sering memakai simbol yang sama dengan yang asli, jadi logo token diambil per
  (chain, alamat kontrak) dari URL yang diberikan GeckoTerminal untuk kontrak itu. Perp Hyperliquid memakai ikon resmi koin HL.
- Hanya dua host yang boleh diunduh (assets.geckoterminal.com, app.hyperliquid.xyz), tanpa redirect; ukuran <= 300 KB; isi file diperiksa
  (magic bytes), bukan hanya header Content-Type (mis. Hyperliquid mengembalikan HTML untuk koin tanpa ikon); SVG ditolak bila memuat
  skrip/handler. Hasil disimpan di SQLite dan disajikan dari server Sonar, sehingga browser-mu tidak menghubungi host acak (IP tidak bocor).
- Tidak ada logo -> 404 dan UI menampilkan avatar huruf (jelas bukan logo palsu)."""
import re
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

from .clients.geckoterminal import NETWORKS

ALLOWED_HOSTS = {"assets.geckoterminal.com", "app.hyperliquid.xyz"}
MAX_BYTES = 300_000
POS_TTL, NEG_TTL = 30 * 86400, 86400
HL_COIN = re.compile(r"^[A-Za-z0-9]{1,16}$")
EVM = re.compile(r"^0x[0-9a-fA-F]{40}$")
SOL = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
BAD_SVG = re.compile(rb"<script|\son\w+\s*=|javascript:|<foreignObject|<iframe|<!ENTITY", re.I)
NET_OF = {v: k for k, v in NETWORKS.items()}
LAZY_PER_MIN = 8


def sniff(data):
    """Jenis gambar dari isi file; None bila bukan gambar yang diizinkan."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"GIF8":
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    head = data[:512].lstrip().lower()
    if (head.startswith(b"<svg") or head.startswith(b"<?xml")) and b"<svg" in data[:2048].lower() and not BAD_SVG.search(data):
        return "image/svg+xml"
    return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def host_ok(url):
    u = urlparse(url or "")
    return u.scheme == "https" and u.hostname in ALLOWED_HOSTS and not u.username and u.port in (None, 443)


def fetch_image(app, url):
    """(ctype, bytes) atau None. Semua pemeriksaan keamanan ada di sini."""
    if not host_ok(url):
        return None
    hdrs = {"User-Agent": "onchain-sonar/0.1 (personal tool)", "Accept": "image/*"}
    try:
        if app.transport is not None:                             # tes/demo: transport tiruan
            status, _, raw = app.transport("GET", url, hdrs, None, 8)
        else:
            with urllib.request.build_opener(_NoRedirect).open(urllib.request.Request(url, headers=hdrs), timeout=8) as r:
                status, raw = r.status, r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError:
        return None
    except (urllib.error.URLError, TimeoutError, OSError):
        return None
    if status != 200 or not raw or len(raw) > MAX_BYTES:
        return None
    ct = sniff(raw)
    return (ct, raw) if ct else None


def key_for(kind, coin="", chain="", contract=""):
    if kind == "hl":
        return ("hl:" + coin, None) if HL_COIN.match(coin or "") else (None, None)
    if kind == "tok":
        if chain == "solana" and SOL.match(contract or ""):
            return f"tok:solana:{contract}", 101
        if str(chain).isdigit() and EVM.match(contract or ""):
            return f"tok:{int(chain)}:{contract.lower()}", int(chain)
    return None, None


def _lazy_ok(app, now):
    hist = [t for t in getattr(app, "_logo_lazy", []) if now - t < 60]
    app._logo_lazy = hist
    if len(hist) >= LAZY_PER_MIN:
        return False
    hist.append(now)
    return True


def resolve_url(app, kind, key, chain_id, coin, contract, now):
    if kind == "hl":
        return f"https://app.hyperliquid.xyz/coins/{coin}.svg"
    row = app.db.one("SELECT image FROM meme_pools WHERE chain_id=? AND lower(token)=lower(?)", (chain_id, contract))
    if row and row["image"]:
        return row["image"]
    net = NET_OF.get(chain_id)
    if not net or not _lazy_ok(app, now):
        return None
    try:
        return app.geckoterminal().token_info(net, contract).get("image") or None
    except Exception:  # noqa: BLE001 - logo hanya pelengkap
        return None


def get_logo(app, kind, coin="", chain="", contract="", now=None):
    now = now or time.time()
    key, chain_id = key_for(kind, coin, chain, contract)
    if not key:
        return None
    db = app.db
    row = db.one("SELECT ctype, data, ts, ok FROM logos WHERE key=?", (key,))
    if row and now - row["ts"] < (POS_TTL if row["ok"] else NEG_TTL):
        return (row["ctype"], row["data"]) if row["ok"] else None
    url = resolve_url(app, kind, key, chain_id, coin, contract, now)
    got = fetch_image(app, url) if url else None
    db.exec("INSERT OR REPLACE INTO logos(key, ctype, data, ts, ok, url) VALUES(?,?,?,?,?,?)",
            (key, got[0] if got else "", got[1] if got else b"", now, 1 if got else 0, url or ""))
    return got
