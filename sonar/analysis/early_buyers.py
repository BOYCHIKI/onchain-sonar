"""Analisis pembeli awal token EVM dari daftar transfer Etherscan (tokentx).

Heuristik (tertulis di README): penerima = pembeli; pengirim terbesar/penerima mint = deployer/pool (dikecualikan).
Skor = %suplai / (1 + detik_sejak_peluncuran/600): makin besar & makin awal makin tinggi.
"""
ZERO = "0x0000000000000000000000000000000000000000"
DEAD = "0x000000000000000000000000000000000000dead"
STABLES = {"USDT", "USDC", "DAI", "USDC.E", "USDBC", "FDUSD", "USDE", "BUSD"}
WRAPPED = {"WETH", "WBNB", "WMATIC", "WAVAX", "WPOL"}
MIN_NATIVE_WEI = 10 ** 15  # 0.001 ETH


def analyze_transfers(transfers, decimals, total_supply_raw=None, top_n=15, min_pct=0.01, contract=None):
    rows = sorted(transfers, key=lambda t: (int(t["timeStamp"]), int(t.get("blockNumber", 0)),
                                            int(t.get("transactionIndex", 0) or 0)))
    if not rows:
        return {"launch_ts": None, "candidates": [], "excluded": {}, "total_supply": 0}
    contract = (contract or rows[0].get("contractAddress", "")).lower()
    scale = 10 ** decimals
    minted = sum(int(t["value"]) for t in rows if t["from"].lower() == ZERO)
    non_mint = [t for t in rows if t["from"].lower() != ZERO]
    supply = total_supply_raw or minted or sum(int(t["value"]) for t in rows)
    market_start = int(non_mint[0]["timeStamp"]) if non_mint else int(rows[0]["timeStamp"])
    # hub = alamat yang mengirim token ke >=3 penerima berbeda (pool/router/distributor), bukan pembeli
    recipients = {}
    for t in non_mint:
        recipients.setdefault(t["from"].lower(), set()).add(t["to"].lower())
    excluded = {a: "pool/router/distributor (mengirim ke >=3 alamat)" for a, r in recipients.items() if len(r) >= 3}
    bought, first_in, n_in, first_blk = {}, {}, {}, {}
    for t in non_mint:
        w = t["to"].lower()
        bought[w] = bought.get(w, 0) + int(t["value"])
        n_in[w] = n_in.get(w, 0) + 1
        first_in.setdefault(w, int(t["timeStamp"]))
        first_blk.setdefault(w, int(t.get("blockNumber", 0)))
    cands = []
    for w, amt in bought.items():
        if w in (ZERO, DEAD, contract) or w in excluded or amt <= 0:
            continue
        pct = amt / supply * 100
        if pct < min_pct:
            continue
        secs = max(0, first_in[w] - market_start)
        cands.append({"wallet": w, "amount": amt / scale, "pct_supply": pct, "first_buy_ts": first_in[w], "first_buy_block": first_blk[w],
                      "secs_after_launch": secs, "n_buys": n_in[w], "score": pct / (1 + secs / 600.0)})
    cands.sort(key=lambda c: -c["score"])
    return {"launch_ts": market_start, "candidates": cands[:top_n], "excluded": excluded,
            "total_supply": supply / scale}


def trace_funding(buyer, buy_ts, native_txs, token_txs, window=86400):
    """Satu lompatan ke belakang: transfer native/stablecoin masuk TERAKHIR sebelum pembelian pertama."""
    buyer = buyer.lower()
    best = None
    for t in native_txs or []:
        if t.get("to", "").lower() != buyer or t.get("from", "").lower() == buyer:
            continue
        ts, v = int(t["timeStamp"]), int(t.get("value", 0))
        if t.get("isError") == "1" or v < MIN_NATIVE_WEI or not (buy_ts - window <= ts <= buy_ts):
            continue
        if not best or ts > best["ts"]:
            best = {"source": t["from"].lower(), "ts": ts, "amount": v / 1e18, "symbol": "NATIVE", "kind": "native",
                    "hash": t.get("hash")}
    for t in token_txs or []:
        if t.get("to", "").lower() != buyer or t.get("tokenSymbol", "").upper() not in STABLES:
            continue
        ts = int(t["timeStamp"])
        if not (buy_ts - window <= ts <= buy_ts):
            continue
        if not best or ts > best["ts"]:
            amt = int(t["value"]) / 10 ** int(t.get("tokenDecimal", 6))
            best = {"source": t["from"].lower(), "ts": ts, "amount": amt, "symbol": t["tokenSymbol"],
                    "kind": "stable", "hash": t.get("hash")}
    if best:
        best["delta_secs"] = buy_ts - best["ts"]
    return best


def cluster_by_funder(candidates):
    """Kelompokkan pembeli yang didanai sumber yang sama. Isi field 'cluster' (A, B, ...) & kembalikan ringkasan."""
    groups = {}
    for c in candidates:
        f = c.get("funding")
        if f:
            groups.setdefault(f["source"], []).append(c)
    clusters, label = [], ord("A")
    for src, members in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        if len(members) < 2:
            continue
        name = chr(label)
        label += 1
        for m in members:
            m["cluster"] = name
        clusters.append({"id": name, "funder": src, "wallets": [m["wallet"] for m in members],
                         "total_pct": sum(m["pct_supply"] for m in members),
                         "hub": len(members) >= 8})
    return clusters
