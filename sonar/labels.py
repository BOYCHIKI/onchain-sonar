"""Label pemilik wallet (ala Arkham, tapi hanya dari sumber yang jelas asalnya):
  user    (prio 4) label yang kamu ketik sendiri
  import  (prio 3) daftar CSV/teks yang kamu impor (mis. dari riset/riset berlangganan milikmu)
  ens     (prio 2) nama ENS terverifikasi (reverse + forward check) - hanya ASCII agar tak bisa dipalsukan dengan huruf mirip
  derived (prio 1) hasil analisis Sonar sendiri: deployer / klaster dev / bundle sebuah token
Sumber berprioritas rendah tidak pernah menimpa yang lebih tinggi."""
import re
import time

from .focus import B58, HEX
from .keccak import namehash

PRIO = {"user": 4, "import": 3, "gmgn": 2, "birdeye": 2, "ens": 2, "derived": 1}
KINDS = {"cex", "mm", "fund", "dev", "whale", "bot", "ens", "cluster", "smart", "kol", "other"}
REGISTRY = "0x00000000000C2E074eC69A0dFb2997BA6C7d2e1e"  # ENS registry (mainnet)
ENS_OK = re.compile(r"^[a-z0-9][a-z0-9.-]{1,78}$")


def norm(address):
    address = (address or "").strip()
    return address.lower() if HEX.match(address) else address if B58.match(address) else None


def clean_name(name):
    name = re.sub(r"\s+", " ", (name or "").strip())
    return name[:60]


def set_label(db, address, name, kind="other", source="user", overwrite_equal=True):
    """Simpan label bila prioritas sumber >= yang sudah ada. Mengembalikan True bila tersimpan."""
    a, name = norm(address), clean_name(name)
    if not a or not name or source not in PRIO:
        return False
    kind = kind if kind in KINDS else "other"
    cur = db.one("SELECT prio, source FROM labels WHERE address=?", (a,))
    if cur and (cur["prio"] > PRIO[source] or (cur["prio"] == PRIO[source] and not overwrite_equal and cur["source"] != source)):
        return False
    db.exec("INSERT OR REPLACE INTO labels(address,name,kind,source,prio,updated_at) VALUES(?,?,?,?,?,?)",
            (a, name, kind, source, PRIO[source], time.time()))
    return True


def label_of(db, address):
    a = norm(address)
    return db.one("SELECT name, kind, source FROM labels WHERE address=?", (a,)) if a else None


def name_of(db, address):
    r = label_of(db, address)
    return r["name"] if r else ""


def label_map(db):
    return {r["address"]: r for r in db.q("SELECT address, name, kind, source FROM labels")}


def remove(db, address):
    a = norm(address)
    if a:
        db.exec("DELETE FROM labels WHERE address=?", (a,))


def list_labels(db, q="", limit=200):
    q = (q or "").strip().lower()
    rows = db.q("SELECT address, name, kind, source, updated_at FROM labels ORDER BY prio DESC, updated_at DESC LIMIT 2000")
    if q:
        rows = [r for r in rows if q in r["name"].lower() or q in r["address"].lower()]
    return rows[:limit]


def import_text(db, text, source="import", max_rows=5000):
    """Baris "alamat, nama[, jenis]" (pemisah , ; atau tab). Baris judul/tak valid dilewati dan dilaporkan."""
    added = skipped = 0
    errors = []
    for n, line in enumerate((text or "").splitlines()[:max_rows], 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip().strip('"') for p in re.split(r"[,;\t]", line)]
        if len(parts) < 2 or not norm(parts[0]):
            if n > 1 and len(errors) < 10:
                errors.append(f"baris {n}: format tidak dikenali")
            skipped += 1
            continue
        if set_label(db, parts[0], parts[1], parts[2].lower() if len(parts) > 2 else "other", source):
            added += 1
        else:
            skipped += 1
    return {"added": added, "skipped": skipped, "errors": errors}


def derive_cluster(db, wallets, sym, deployer=None):
    """Label turunan untuk anggota klaster dev/bundle sebuah token. wallets: alamat; deployer/pembuat diberi label khusus."""
    sym = (sym or "TOKEN")[:20]
    for w in list(dict.fromkeys(wallets))[:20]:
        isdep = deployer and w.lower() == deployer.lower()
        set_label(db, w, f"{sym} deployer" if isdep else f"{sym} dev cluster", "dev" if isdep else "cluster", "derived")


# ---- ENS ----
def _word_addr(h):
    h = (h or "")[2:]
    return "0x" + h[-40:].lower() if len(h) >= 64 and int(h[-40:] or "0", 16) else None


def _call(es, to, selector, node):
    return es.eth_call(1, to, selector + node.hex())


def _decode_string(h):
    b = bytes.fromhex((h or "0x")[2:])
    if len(b) < 64:
        return ""
    off = int.from_bytes(b[:32], "big")
    n = int.from_bytes(b[off:off + 32], "big")
    return b[off + 32: off + 32 + n].decode("utf-8", "replace")


def ens_address(es, name):
    """Alamat yang ditunjuk sebuah nama .eth (ASCII saja), atau None."""
    name = (name or "").strip().lower()
    if not ENS_OK.match(name) or not name.endswith(".eth"):
        return None
    node = namehash(name)
    res = _word_addr(_call(es, REGISTRY, "0x0178b8bf", node))
    return _word_addr(_call(es, res, "0x3b3b57de", node)) if res else None


def ens_name(es, address):
    """Nama ENS utama sebuah alamat EVM, atau None. Diverifikasi dua arah (nama harus menunjuk balik ke alamat itu)."""
    a = address.lower()
    node = namehash(a[2:] + ".addr.reverse")
    res = _word_addr(_call(es, REGISTRY, "0x0178b8bf", node))
    if not res:
        return None
    name = _decode_string(_call(es, res, "0x691f3431", node)).strip().lower()
    if not ENS_OK.match(name) or not name.endswith(".eth"):
        return None
    fnode = namehash(name)
    fres = _word_addr(_call(es, REGISTRY, "0x0178b8bf", fnode))
    if not fres or _word_addr(_call(es, fres, "0x3b3b57de", fnode)) != a:
        return None
    return name
