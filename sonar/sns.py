"""Solana Name Service (.sol): nama domain UTAMA ("favourite") sebuah dompet Solana, dibaca langsung dari rantai lewat RPC.

Alur: PDA favourite_domain(owner) -> akun nama domain -> akun reverse lookup (nama teks). Dua getAccountInfo per dompet.
Diturunkan dari spesifikasi publik SNS (program Name Service + program Favourite Domain); tanpa layanan pihak ketiga.
Hanya domain yang memang dipasang pemilik sebagai nama utama; ASCII saja agar tidak bisa dipalsukan dengan huruf mirip.
"""
from __future__ import annotations

import base64
import hashlib
import re

B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
NAME_PROGRAM = "namesLPneVptA9Z5rqUDD9tMTWEJwofgaYwp8cawRkX"
ROOT_DOMAIN = "58PwtjSDuFHuUkYjH9BYnnQKHfwo9reZhC2zMJv9JPkx"
REVERSE_CLASS = "33m47vH6Eav6jr5Ry86XjhRft2jRBLDnDgPSHoquXi2Z"
FAVOURITE_PROGRAM = "85iDfUvr3HJyLM2zcq5BXSiDvUWfw6cSE1FfNBo8Ap29"
HASH_PREFIX = "SPL Name Service"
SOL_OK = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
P = 2 ** 255 - 19
D = (-121665 * pow(121666, P - 2, P)) % P


def b58decode(s):
    n = 0
    for ch in s:
        n = n * 58 + B58_ALPHABET.index(ch)
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    pad = len(s) - len(s.lstrip("1"))
    return b"\x00" * pad + raw


def b58encode(b):
    n = int.from_bytes(b, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = B58_ALPHABET[r] + out
    return "1" * (len(b) - len(b.lstrip(b"\x00"))) + out


def on_curve(b):
    """Apakah 32 byte ini titik valid di kurva ed25519 (PDA harus BUKAN titik kurva)."""
    y = int.from_bytes(b, "little") & ((1 << 255) - 1)
    if y >= P:
        return False
    u, v = (y * y - 1) % P, (D * y * y + 1) % P
    x2 = u * pow(v, P - 2, P) % P
    return x2 == 0 or pow(x2, (P - 1) // 2, P) == 1


def find_pda(seeds, program):
    pid = b58decode(program)
    for bump in range(255, -1, -1):
        h = hashlib.sha256(b"".join(seeds) + bytes([bump]) + pid + b"ProgramDerivedAddress").digest()
        if not on_curve(h):
            return b58encode(h)
    raise ValueError("PDA tidak ditemukan")


def hashed_name(name):
    return hashlib.sha256((HASH_PREFIX + name).encode()).digest()


def name_account(hashed, name_class=None, parent=None):
    return find_pda([hashed, b58decode(name_class) if name_class else b"\x00" * 32, b58decode(parent) if parent else b"\x00" * 32], NAME_PROGRAM)


def domain_key(label):
    """Alamat akun untuk label.sol (tanpa ".sol")."""
    return name_account(hashed_name(label), None, ROOT_DOMAIN)


def favourite_key(owner):
    return find_pda([b"favourite_domain", b58decode(owner)], FAVOURITE_PROGRAM)


def reverse_key(domain):
    return name_account(hashed_name(domain), REVERSE_CLASS, None)


def _account(sc, address):
    r = sc._rpc("getAccountInfo", [address, {"encoding": "base64"}])
    v = (r or {}).get("value") if isinstance(r, dict) else None
    if not v:
        return None
    return base64.b64decode((v.get("data") or ["", ""])[0] or "")


def parse_favourite(data):
    """Alamat akun nama dari data FavouriteDomain: 1 byte tag lalu 32 byte kunci akun nama."""
    if not data or len(data) < 33:
        return None
    return b58encode(data[1:33])


def parse_reverse(data):
    """Nama teks dari akun reverse lookup: header 96 byte, lalu panjang u32 (little-endian) dan teksnya."""
    if not data or len(data) < 100:
        return None
    n = int.from_bytes(data[96:100], "little")
    if n <= 0 or n > 63 or len(data) < 100 + n:
        return None
    try:
        return data[100:100 + n].decode("utf-8")
    except UnicodeDecodeError:
        return None


def primary_domain(sc, owner):
    """Nama .sol utama dari `owner` (mis. "bonfida.sol") atau None. Memeriksa bahwa domain itu memang dimiliki `owner`."""
    fav = _account(sc, favourite_key(owner))
    key = parse_favourite(fav)
    if not key:
        return None
    dom = _account(sc, key)
    if not dom or len(dom) < 64 or b58encode(dom[32:64]) != owner:        # pemilik domain harus dompet ini (cegah label palsu)
        return None
    label = parse_reverse(_account(sc, reverse_key(key)))
    if not label or not SOL_OK.match(label):
        return None
    return label + ".sol"
