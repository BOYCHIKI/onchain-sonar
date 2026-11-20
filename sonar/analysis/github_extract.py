"""Ekstrak definisi koin/token dari patch GitHub (modul statics BitGoJS).

Path nyata (terverifikasi dari PR https://github.com/BitGo/BitGoJS/pull/6566): modules/statics/src/ (mis. ofc.ts);
definisi token ERC20 berada di modules/statics/src/coins/*.ts dan memakai fungsi pabrik dengan argumen
(uuid, name, fullName, decimals, contractAddress, asset, ...). Nama fungsi per jaringan (mis. erc20, polygonErc20,
arbethErc20) berasal dari ingatan dan BELUM diverifikasi - parser sengaja longgar dan menurunkan 'confidence'
bila hanya judul PR/commit yang cocok.
"""
import re

EVM_ADDR = r"0x[0-9a-fA-F]{40}"
CALL_RE = re.compile(
    r"(?P<fn>[A-Za-z0-9_]+)\(\s*['\"](?P<uuid>[0-9a-fA-F-]{36})['\"]\s*,\s*['\"](?P<name>[^'\"]+)['\"]\s*,"
    r"\s*['\"](?P<full>[^'\"]+)['\"]\s*,\s*(?P<dec>\d+)\s*,\s*['\"](?P<addr>" + EVM_ADDR + r"|[1-9A-HJ-NP-Za-km-z]{32,44})['\"]",
    re.S)
TITLE_RE = re.compile(r"\b(?:add|adds|added|list|support|enable)\b[^.\n]{0,40}?\b\$?([A-Z][A-Z0-9]{1,9})\b", re.I)

CHAIN_HINTS = [("polygon", 137), ("matic", 137), ("arbeth", 42161), ("arbitrum", 42161), ("opeth", 10),
               ("optimism", 10), ("bsc", 56), ("avaxc", 43114), ("base", 8453), ("world", 480), ("erc20", 1),
               ("eth", 1)]


def chain_from_fn(fn):
    f = fn.lower()
    if f.startswith("sol"):
        return "solana"
    for hint, cid in CHAIN_HINTS:
        if hint in f:
            return cid
    return None


def added_text(patch):
    return "\n".join(l[1:] for l in (patch or "").splitlines() if l.startswith("+") and not l.startswith("+++"))


def extract_from_patch(patch):
    out = []
    for m in CALL_RE.finditer(added_text(patch)):
        fn = m.group("fn")
        if fn.lower().startswith(("t", "ofc")) and fn.lower().startswith(("terc", "tofc", "tbsc", "tpolygon", "ofc")):
            continue  # testnet / ofc internal
        name = m.group("name")
        out.append({"ticker": name.upper(), "name": m.group("full"), "contract": m.group("addr").lower(),
                    "chain": chain_from_fn(fn), "decimals": int(m.group("dec")), "confidence": "tinggi"})
    return out


def extract_from_files(files, path_prefixes):
    found = []
    for f in files or []:
        fn = f.get("filename", "")
        if path_prefixes and not any(fn.startswith(p) for p in path_prefixes):
            continue
        if f.get("status") not in ("added", "modified", None):
            continue
        for t in extract_from_patch(f.get("patch", "")):
            t["file"] = fn
            found.append(t)
    return found


def extract_from_title(title):
    m = TITLE_RE.search(title or "")
    if not m:
        return None
    t = m.group(1).upper()
    if t in {"TOKEN", "TOKENS", "COIN", "COINS", "SUPPORT", "THE", "NEW", "FOR", "ERC20", "ERC", "ON", "AND", "STATICS"}:
        return None
    return {"ticker": t, "name": "", "contract": None, "chain": None, "confidence": "rendah"}
