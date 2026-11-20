#!/usr/bin/env python3
"""Fixture radar meme: respons GeckoTerminal new_pools (bentuk nyata, data FIKTIF) untuk jaringan bsc dan base.
Jalankan: python3 tools/make_meme_fixtures.py   (menulis tests/fixtures/gt_new_pools_{bsc,base}.json).
Pool: GOOD (likuid, ramai), HONEY (pembeli banyak, nol penjual = honeypot), TINY (likuiditas di bawah ambang), THIN, FDVHIGH,
dan duplikat pool GOOD berlikuiditas lebih kecil. Di base, RUGX memakai alamat token skenario dev (dev_meta.json)."""
import hashlib
import json
import os
import sys

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "fixtures")


def addr(seed):
    return "0x" + hashlib.sha1(("meme:" + seed).encode()).hexdigest()[:40]


def pool(net, token, sym, name, liq, fdv, buys, sells, created, dex, quote="WBNB", tag=None):
    pid = addr((tag or sym) + "-pool")
    tx = {"buys": buys, "sells": sells, "buyers": max(1, buys - 3), "sellers": sells and max(1, sells - 2)}
    return {"id": f"{net}_{pid}", "type": "pool", "attributes": {
        "base_token_price_usd": "0.00001", "address": pid, "name": f"{sym} / {quote}", "pool_created_at": created, "fdv_usd": str(fdv),
        "market_cap_usd": None, "price_change_percentage": {"h1": "42.5", "h24": "42.5"},
        "transactions": {"h1": tx, "h24": tx}, "volume_usd": {"h1": str(liq * 0.3), "h24": str(liq * 0.6)}, "reserve_in_usd": str(liq)},
        "relationships": {"base_token": {"data": {"id": f"{net}_{token}", "type": "token"}},
                          "quote_token": {"data": {"id": f"{net}_{addr('quote')}", "type": "token"}}, "dex": {"data": {"id": dex, "type": "dex"}}}}, \
        {"id": f"{net}_{token}", "type": "token", "attributes": {"address": token, "name": name, "symbol": sym, "decimals": 18}}


def build(net, specs, dexname):
    data, inc, seen = [], [], set()
    for s in specs:
        p, t = pool(net, *s[:1], *s[1:9], quote=s[9] if len(s) > 9 else "WBNB", tag=s[10] if len(s) > 10 else None)
        data.append(p)
        if t["id"] not in seen:
            inc.append(t)
            seen.add(t["id"])
    for d, n in dexname.items():
        inc.append({"id": d, "type": "dex", "attributes": {"name": n}})
    return {"data": data, "included": inc}


GOOD, HONEY, TINY, THIN, FDVH = (addr(x) for x in ("good", "honey", "tiny", "thin", "fdvh"))
bsc = build("bsc", [
    (GOOD, "CATZ", "Cat Zilla", 60000, 400000, 80, 55, "2026-11-19T10:00:00Z", "pancakeswap_v2"),
    (HONEY, "HONEY", "Honey Pot", 40000, 300000, 45, 0, "2026-11-19T10:05:00Z", "pancakeswap_v2"),
    (TINY, "TINY", "Tiny Coin", 1500, 9000, 5, 4, "2026-11-19T10:10:00Z", "pancakeswap_v2"),
    (THIN, "THIN", "Thin Coin", 5000, 50000, 12, 9, "2026-11-19T10:15:00Z", "pancakeswap_v3"),
    (FDVH, "FDVH", "Fdv High", 30000, 20000000, 60, 40, "2026-11-19T10:20:00Z", "pancakeswap_v2"),
    (GOOD, "CATZ", "Cat Zilla", 8000, 400000, 10, 8, "2026-11-19T10:30:00Z", "pancakeswap_v2", "WBNB", "catz2"),
], {"pancakeswap_v2": "Pancakeswap V2 (BSC)", "pancakeswap_v3": "Pancakeswap V3 (BSC)"})
rugx = json.load(open(os.path.join(OUT, "dev_meta.json")))["TOKEN"]
BM = addr("basememe")
base = build("base", [
    (rugx, "RUGX", "Rugx Token", 35000, 1000000, 70, 40, "2026-11-19T09:00:00Z", "uniswap_v2_base", "WETH"),
    (BM, "BMEME", "Base Meme", 18000, 250000, 33, 21, "2026-11-19T09:30:00Z", "aerodrome_base", "WETH"),
], {"uniswap_v2_base": "Uniswap V2 (Base)", "aerodrome_base": "Aerodrome (Base)"})
# Solana: mint SOLX/SAFE memakai alamat skenario sonar.fixtures (sol_state) supaya pemindaian token Solana bisa diuji
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sonar.fixtures import SOL_MINT, SOL_SAFE, b58  # noqa: E402
solana = build("solana", [
    (SOL_MINT, "SOLX", "Solx Token", 45000, 600000, 90, 60, "2026-11-19T11:00:00Z", "pumpswap", "SOL"),
    (SOL_SAFE, "SAFE", "Safe Token", 30000, 300000, 40, 30, "2026-11-19T11:10:00Z", "pumpswap", "SOL"),
    (b58("sol-bait"), "BAIT", "Bait Token", 20000, 200000, 30, 0, "2026-11-19T11:20:00Z", "pump-fun", "SOL"),
    (b58("sol-thin"), "THINSOL", "Thin Sol", 2500, 20000, 3, 2, "2026-11-19T11:30:00Z", "pump-fun", "SOL"),
], {"pumpswap": "PumpSwap", "pump-fun": "Pump.fun"})
for n, d in (("bsc", bsc), ("base", base), ("solana", solana)):
    with open(os.path.join(OUT, f"gt_new_pools_{n}.json"), "w") as f:
        json.dump(d, f, indent=1)
print("meme fixtures ->", OUT)
