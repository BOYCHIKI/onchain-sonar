#!/usr/bin/env python3
"""Hasilkan fixture JSON deterministik dengan BENTUK respons API nyata (lihat docstring tiap klien).
Alamat/angka FIKTIF. Jalankan: python3 tools/make_fixtures.py  (menimpa tests/fixtures/*)."""
import hashlib
import json
import os
import random

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "fixtures")
os.makedirs(OUT, exist_ok=True)
rnd = random.Random(7)


def addr(seed):
    return "0x" + hashlib.sha1(seed.encode()).hexdigest()[:40]


def txh(seed):
    return "0x" + hashlib.sha256(seed.encode()).hexdigest()


def save(name, obj):
    with open(os.path.join(OUT, name), "w") as f:
        json.dump(obj, f, indent=1)


# ---------------------------------------------------------------- Hyperliquid
MARK = {"BTC": 94500, "ETH": 3250, "SOL": 178, "HYPE": 37.5, "XRP": 2.35, "DOGE": 0.175, "SUI": 3.9, "AVAX": 36,
        "LINK": 15.2, "ARB": 0.62, "OP": 1.1, "ENA": 0.48, "TIA": 3.4, "ADA": 0.71, "INJ": 14.8}
DRIFT = [1.0, 1.006, 0.995, 1.012, 1.02]

# (alamat, nama, accountValue, week, month, allTime, vlm_month)
LB = [
    ("btc-whale", "Si Paus BTC", 18.4e6, 4.2e6, 9.8e6, 31e6, 220e6),
    ("eth-shorter", "", 12.9e6, 2.1e6, 5.4e6, 17e6, 160e6),
    ("hype-bull", "hype maxi", 7.8e6, 3.3e6, 6.1e6, 12e6, 95e6),
    ("macro-trader", "", 9.1e6, 1.6e6, 3.2e6, 21e6, 130e6),
    ("sol-rotator", "", 5.6e6, 1.2e6, 2.4e6, 8e6, 80e6),
    ("degen-eth", "rektproof", 4.3e6, 1.9e6, 4.8e6, 9e6, 210e6),
    ("pair-trader", "", 3.9e6, 1.1e6, 1.9e6, 5e6, 70e6),
    ("mm-bot", "", 3.1e6, 1.4e6, 2.9e6, 14e6, 4.2e9),
    # tidak lolos filter
    ("small-fish", "", 4.0e5, 2.5e6, 3e6, 4e6, 20e6),            # akun < $1M
    ("bad-month", "", 8.0e6, 1.5e6, -2.0e6, 6e6, 90e6),          # PnL bulan negatif
    ("slow-week", "", 12e6, 2.0e5, 1.0e6, 9e6, 40e6),            # PnL minggu kecil
    ("rekt", "", 2.2e6, -3.0e5, -1.0e6, -2e6, 30e6),
    ("tiny", "", 1.2e5, 4.0e4, 1.0e5, 3e5, 1e6),
    ("old-whale", "", 30e6, 9.0e5, 2.0e6, 55e6, 300e6),          # week < 1M
]
A = {k[0]: addr(k[0]) for k in LB}


def row(k, name, av, wk, mo, al, vm):
    return {"ethAddress": A[k], "accountValue": f"{av:.6f}", "displayName": name or None, "prize": 0,
            "windowPerformances": [
                ["day", {"pnl": f"{wk * 0.2:.6f}", "roi": "0.0121", "vlm": f"{vm / 30:.6f}"}],
                ["week", {"pnl": f"{wk:.6f}", "roi": "0.0832", "vlm": f"{vm / 4:.6f}"}],
                ["month", {"pnl": f"{mo:.6f}", "roi": "0.2301", "vlm": f"{vm:.6f}"}],
                ["allTime", {"pnl": f"{al:.6f}", "roi": "1.9204", "vlm": f"{vm * 6:.6f}"}]]}


save("hl_leaderboard.json", {"leaderboardRows": [row(*r) for r in LB]})

BASE = {  # wallet -> {coin: szi}
    "btc-whale": {"BTC": 120, "ETH": 1500},
    "eth-shorter": {"ETH": -4000, "SOL": -30000},
    "hype-bull": {"HYPE": 400000, "SUI": 900000},
    "macro-trader": {"BTC": -90, "XRP": 3000000},
    "sol-rotator": {"SOL": 50000, "LINK": 120000},
    "degen-eth": {"ETH": 3500, "DOGE": 8000000},
    "pair-trader": {"HYPE": -250000, "BTC": 60},
    "mm-bot": {c: (1 if i % 2 else -1) * (40000 / MARK[c]) for i, c in enumerate(MARK)},
}
CASH = {"btc-whale": 9e6, "eth-shorter": 8e6, "hype-bull": 3e6, "macro-trader": 6e6, "sol-rotator": 2.5e6,
        "degen-eth": 1.8e6, "pair-trader": 2.2e6, "mm-bot": 3.0e6}
OPS = [  # per fase: (dompet, koin, szi baru)
    [("btc-whale", "BTC", 180), ("hype-bull", "SUI", 0), ("sol-rotator", "LINK", 60000)],
    [("eth-shorter", "ETH", 1000), ("macro-trader", "XRP", 0), ("degen-eth", "DOGE", 12000000)],
    [("pair-trader", "HYPE", -600000), ("btc-whale", "ETH", 0), ("hype-bull", "AVAX", 90000)],
    [("macro-trader", "BTC", -40), ("sol-rotator", "SOL", 0), ("eth-shorter", "SOL", -60000)],
]
LEV = {"btc-whale": 8, "eth-shorter": 12, "hype-bull": 5, "macro-trader": 6, "sol-rotator": 10, "degen-eth": 20,
       "pair-trader": 4, "mm-bot": 3}


def state(k, pos, phase):
    aps, tot, upnl_sum = [], 0.0, 0.0
    for coin, szi in pos.items():
        if szi == 0:
            continue
        # entry price tetap per (wallet, koin) -> uPnL berubah mengikuti mark
        entry = MARK[coin] * (0.93 + (int(hashlib.md5((k + coin).encode()).hexdigest(), 16) % 100) / 700)
        mark = MARK[coin] * DRIFT[phase]
        val = abs(szi) * mark
        upnl = szi * (mark - entry)
        lev = LEV[k]
        liq = mark * (1 - 0.9 / lev) if szi > 0 else mark * (1 + 0.9 / lev)
        tot += val
        upnl_sum += upnl
        aps.append({"type": "oneWay", "position": {
            "coin": coin, "szi": f"{szi:.6g}", "entryPx": f"{entry:.6g}",
            "leverage": {"type": "cross", "value": lev}, "liquidationPx": None if k == "btc-whale" else f"{liq:.6g}",
            "marginUsed": f"{val / lev:.6f}", "maxLeverage": 40, "positionValue": f"{val:.6f}",
            "returnOnEquity": f"{upnl / (val / lev):.7f}", "unrealizedPnl": f"{upnl:.6f}",
            "cumFunding": {"allTime": "1021.4", "sinceChange": "12.1", "sinceOpen": "12.1"}}})
    av = CASH[k] + upnl_sum
    ms = {"accountValue": f"{av:.6f}", "totalMarginUsed": f"{tot / LEV[k]:.6f}", "totalNtlPos": f"{tot:.6f}",
          "totalRawUsd": f"{av - upnl_sum:.6f}"}
    return {"marginSummary": ms, "crossMarginSummary": ms, "crossMaintenanceMarginUsed": f"{tot * 0.02:.6f}",
            "withdrawable": f"{max(av - tot / LEV[k], 0):.6f}", "assetPositions": aps, "time": 1795000000000 + phase * 60000}


cur = {k: dict(v) for k, v in BASE.items()}
for phase in range(5):
    if phase > 0:
        for w, coin, szi in OPS[phase - 1]:
            cur[w][coin] = szi
    save(f"hl_states_t{phase}.json", {A[k]: state(k, cur[k], phase) for k in BASE})
save("hl_allmids.json", {c: f"{p}" for c, p in {**MARK, "BTC": 94500.5, "ETH": 3251.2, "BNB": 655.1}.items()})
json.dump(A, open(os.path.join(OUT, "hl_addresses.json"), "w"), indent=1)

# ---------------------------------------------------------------- GitHub (BitGoJS)
KCNG = addr("kcng-token")
POLY = "0x" + "ab" * 20
PATCH_COMMIT = """@@ -5120,6 +5120,26 @@ export const erc20Coins = [
   erc20('e7a2b6c8-1f4d-4d36-9a3b-1c6f8e2d5a10', 'usdt', 'Tether USD', 6, '0xdac17f958d2ee523a2206206994597c13d831ec7', UnderlyingAsset.USDT),
+  baseEthErc20(
+    '5c0d6a1e-3b7f-4c52-8e91-7a4f2d9b0c33',
+    'kcng',
+    'Kucing Radar Token',
+    18,
+    '%s',
+    UnderlyingAsset['baseeth:kcng'],
+  ),
+  polygonErc20(
+    '9d1f4b2a-6c8e-4a07-b5d3-2e7c1a9f4b68',
+    'zmoon',
+    'ZeroMoon',
+    6,
+    '%s',
+    UnderlyingAsset['polygon:zmoon'],
+  ),
""" % (KCNG, POLY)
PATCH_PR = """@@ -88,3 +88,12 @@
+  erc20(
+    '2b6e9c4d-7a1f-4e08-93c5-d8f1a0b7e425',
+    'newt',
+    'Newtopia',
+    18,
+    '%s',
+    UnderlyingAsset.NEWT,
+  ),
""" % addr("newt-token")
save("gh_commits.json", [
    {"sha": "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678", "html_url": "https://github.com/BitGo/BitGoJS/commit/a1b2c3d",
     "commit": {"message": "feat(statics): add KCNG and ZMOON tokens\n\nTicket: WIN-1234",
                "committer": {"date": "2026-11-18T09:14:22Z"}}},
    {"sha": "b2c3d4e5f60718293a4b5c6d7e8f901234567890", "html_url": "https://github.com/BitGo/BitGoJS/commit/b2c3d4e",
     "commit": {"message": "refactor(statics): tidy network definitions", "committer": {"date": "2026-11-17T16:02:10Z"}}},
])
save("gh_commit_a1b2c3d.json", {"sha": "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678", "files": [
    {"filename": "modules/statics/src/coins/erc20Coins.ts", "status": "modified", "additions": 20, "deletions": 0,
     "patch": PATCH_COMMIT},
    {"filename": "modules/statics/test/unit/coins.ts", "status": "modified", "patch": "@@ -1 +1 @@\n+// test"}]})
save("gh_commit_b2c3d4e.json", {"sha": "b2c3d4e5f60718293a4b5c6d7e8f901234567890", "files": [
    {"filename": "modules/statics/src/networks.ts", "status": "modified", "patch": "@@ -1 +1 @@\n+export const x = 1;"}]})
save("gh_pulls.json", [
    {"number": 7001, "title": "feat(statics): add NEWT token", "state": "open", "created_at": "2026-11-19T01:30:00Z",
     "html_url": "https://github.com/BitGo/BitGoJS/pull/7001"},
    {"number": 6999, "title": "chore: bump deps", "state": "open", "created_at": "2026-11-18T11:00:00Z",
     "html_url": "https://github.com/BitGo/BitGoJS/pull/6999"}])
save("gh_pull_7001_files.json", [{"filename": "modules/statics/src/coins/erc20Coins.ts", "status": "modified",
                                  "patch": PATCH_PR}])
save("gh_pull_6999_files.json", [{"filename": "package.json", "status": "modified", "patch": "@@ -1 +1 @@\n+x"}])

# ---------------------------------------------------------------- Etherscan v2: token KCNG di Base (8453)
L0 = 1794500000  # waktu peluncuran (fiktif, ~sepekan lalu)
D, P, ROUTER = addr("kcng-deployer"), addr("kcng-pool"), addr("kcng-router")
USDC, WETH = addr("usdc-base"), addr("weth-base")
ZERO = "0x" + "0" * 40
SUPPLY = 10 ** 9 * 10 ** 18
blk = lambda ts: 30_000_000 + (ts - L0) // 2


def tok_tx(ts, frm, to, value, contract=KCNG, sym="KCNG", name="Kucing Radar Token", dec=18, h=None, n=0):
    return {"blockNumber": str(blk(ts)), "timeStamp": str(ts), "hash": h or txh(f"{ts}{frm}{to}{value}{n}"),
            "nonce": str(n), "blockHash": txh(f"bh{ts}"), "from": frm, "contractAddress": contract, "to": to,
            "value": str(value), "tokenName": name, "tokenSymbol": sym, "tokenDecimal": str(dec),
            "transactionIndex": "12", "gas": "210000", "gasPrice": "1000000", "gasUsed": "98000",
            "cumulativeGasUsed": "1500000", "input": "deprecated", "confirmations": "250000"}


def native_tx(ts, frm, to, wei, h=None, fn="", n=0):
    return {"blockNumber": str(blk(ts)), "timeStamp": str(ts), "hash": h or txh(f"n{ts}{frm}{to}{wei}{n}"),
            "nonce": str(n), "blockHash": txh(f"bh{ts}"), "transactionIndex": "5", "from": frm, "to": to,
            "value": str(wei), "gas": "21000", "gasPrice": "1000000", "isError": "0", "txreceipt_status": "1",
            "input": "0x", "contractAddress": "", "cumulativeGasUsed": "900000", "gasUsed": "21000",
            "confirmations": "250000", "methodId": "0x", "functionName": fn}


F1, F2, F3, F4, F5, F6, F7, F8 = (addr(f"funder{i}") for i in range(1, 9))
# (offset dtk, %suplai, pendanaan: (sumber, jenis, selisih dtk sebelum beli))
BUYERS = [
    (4, 2.10, (F8, "native", 35)), (9, 1.40, (F1, "native", 95)), (12, 1.10, (F1, "native", 80)),
    (31, 0.90, (F2, "stable", 120)), (47, 0.70, (F1, "native", 140)), (60, 0.60, (F3, "native", 600)),
    (95, 0.50, (F4, "stable", 300)), (180, 0.35, (F5, "native", 900)), (300, 0.30, (F6, "native", 2000)),
    (620, 0.20, (F7, "stable", 3000)), (1500, 0.15, (F6, "native", 7200)), (3600, 0.10, (None, None, 0))]
BUY = [addr(f"kcng-buyer{i}") for i in range(len(BUYERS))]
ETH_PER_PCT = 1.2

contract_tx = [tok_tx(L0 - 900, ZERO, D, SUPPLY, n=1), tok_tx(L0, D, P, SUPPLY * 90 // 100, n=2)]
per_txlist = {b: [] for b in BUY}
per_tokentx = {b: [] for b in BUY}
for i, (off, pct, fund) in enumerate(BUYERS):
    b, ts = BUY[i], L0 + off
    amt = int(SUPPLY * pct / 100)
    cost_eth = pct * ETH_PER_PCT
    h = txh(f"buy{i}")
    src, kind, dsec = fund
    if kind == "native":
        per_txlist[b].append(native_tx(ts - dsec, src, b, int((cost_eth + 0.05) * 1e18), n=i))
        per_txlist[b].append(native_tx(ts, b, ROUTER, int(cost_eth * 1e18), h=h, fn="swapExactETHForTokens(uint256,address[],address,uint256)"))
    elif kind == "stable":
        usd = int(cost_eth * 3250 * 1.02)
        per_tokentx[b].append(tok_tx(ts - dsec, src, b, usd * 10 ** 6, USDC, "USDC", "USD Coin", 6, n=i))
        per_tokentx[b].append(tok_tx(ts, b, P, int(cost_eth * 3250) * 10 ** 6, USDC, "USDC", "USD Coin", 6, h=h, n=i))
        per_txlist[b].append(native_tx(ts, b, ROUTER, 0, h=h, fn="swapExactTokensForTokens(uint256,uint256,address[],address,uint256)"))
    else:  # pembeli tanpa pendanaan terdeteksi
        per_txlist[b].append(native_tx(ts, b, ROUTER, int(cost_eth * 1e18), h=h))
    t = tok_tx(ts, P, b, amt, h=h, n=i)
    per_tokentx[b].append(t)
    contract_tx.append(t)
# pembeli #0: jual bertahap (bahan Bedah)
b0 = BUY[0]
a0 = int(SUPPLY * 2.10 / 100)
for k, (dt, frac, mult) in enumerate([(7200, 0.40, 2.6), (32400, 0.20, 3.8)]):
    ts, h = L0 + 4 + dt, txh(f"sell0-{k}")
    sold = int(a0 * frac)
    proceeds_eth = 2.10 * ETH_PER_PCT * frac * mult
    t = tok_tx(ts, b0, P, sold, h=h, n=50 + k)
    per_tokentx[b0] += [t, tok_tx(ts, P, b0, int(proceeds_eth * 1e18), WETH, "WETH", "Wrapped Ether", 18, h=h, n=50 + k)]
    contract_tx.append(t)
    per_txlist[b0].append(native_tx(ts, b0, ROUTER, 0, h=h, fn="swapExactTokensForETH(uint256,uint256,address[],address,uint256)"))
# noise: transfer kecil & antar-pembeli
for j in range(6):
    contract_tx.append(tok_tx(L0 + 200 + j * 50, P, addr(f"dust{j}"), int(SUPPLY * 0.00002), n=90 + j))
contract_tx.append(tok_tx(L0 + 5000, BUY[3], addr("friend"), int(SUPPLY * 0.001), n=99))
contract_tx.sort(key=lambda t: (int(t["timeStamp"]), t["hash"]))
c8 = KCNG[2:10]
save(f"es_tokentx_contract_{c8}.json", {"status": "1", "message": "OK", "result": contract_tx})
save(f"es_tokensupply_{c8}.json", {"status": "1", "message": "OK", "result": str(SUPPLY)})
for b in BUY:
    for kind, d in (("txlist", per_txlist), ("tokentx_addr", per_tokentx)):
        rows = sorted(d[b], key=lambda t: int(t["timeStamp"]))
        name = f"es_txlist_{b[2:10]}.json" if kind == "txlist" else f"es_tokentx_addr_{b[2:10]}.json"
        save(name, {"status": "1" if rows else "0", "message": "OK" if rows else "No transactions found", "result": rows})

# Wallet market maker: interaksi token baru NEWT
MM = addr("mm-wallet-1")
mm_rows = []
for i, (sym, c) in enumerate([("OLD1", addr("old1")), ("OLD2", addr("old2")), ("USDT", addr("usdt")), ("NEWT", addr("newt-token"))]):
    mm_rows.append(tok_tx(1795000000 - i * 4000, addr("someone"), MM, 10 ** 21, c, sym, sym + " Token", 18, n=i))
save(f"es_tokentx_addr_{MM[2:10]}.json", {"status": "1", "message": "OK", "result": mm_rows})
json.dump({"KCNG": KCNG, "MM": MM, "BUY": BUY, "F1": F1, "L0": L0, "POOL": P}, open(os.path.join(OUT, "meta.json"), "w"), indent=1)

save("tg_sendmessage.json", {"ok": True, "result": {"message_id": 4211, "date": 1795000000, "text": "..."}})
print("fixtures ->", OUT, len(os.listdir(OUT)), "file")
