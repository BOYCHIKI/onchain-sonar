"""Analisis token & wallet Solana dari data RPC publik: keamanan mint, konsentrasi pemegang, pembuat (creator), dan swap wallet.

Deteksi bundle/sniper: pembeli pada slot peluncuran (<= `bundle_window` slot) dan sesudahnya (<= `sniper_window`), lalu pendana
wallet-wallet itu ditelusuri; pendana sama atau pendana = pembuat berarti kemungkinan satu pelaku (pecah wallet). Klaster (pembuat +
wallet bundle terhubung, maks. beberapa wallet) dipantau saldonya untuk alert "klaster menjual".
Batasan jujur:
- Pembuat token = penanda tangan/fee payer transaksi PEMBUATAN mint (tanda tangan tertua untuk mint itu). Untuk token tua yang
  transaksinya lebih dari `creator_max_pages` x 1000, pembuat dianggap tidak diketahui.
- Akun terbesar (getTokenLargestAccounts) hanya 20 teratas dan biasanya termasuk vault pool/bonding curve; pemegang terbesar
  dianggap kemungkinan pool bila memegang >= 30%, dan dikecualikan dari ukuran konsentrasi "tanpa pool".
- Bundle hanya dideteksi dari transaksi AWAL token (<= `bundle_max_txs` transaksi pertama); wallet yang didanai lewat CEX/mixer atau
  pendana yang berbeda-beda tidak terhubung; wallet lama (> 1000 tx) tidak bisa dilacak pendananya.
- Swap wallet diturunkan dari selisih saldo token/SOL pada transaksi (bukan dari parsing instruksi DEX), jadi transaksi kompleks
  (multi-token) tidak diberi nilai USD. Heuristik, bukan jaminan atau saran finansial.
"""
WSOL = "So11111111111111111111111111111111111111112"
STABLES = {"EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "Es9vMFrzaCERmJfrF4H2FYD4KCoNyFsNtzZ7MKJ8d2eG"}  # USDC, USDT
LAMPORTS = 1e9


def _clip(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def holders_by_owner(largest, owners, supply_raw):
    """Gabungkan akun token per pemilik (satu pemilik bisa punya beberapa akun). Mengembalikan list urut turun."""
    agg = {}
    for a in largest:
        o = (owners.get(a["address"]) or {}).get("owner") or a["address"]  # owner tak diketahui -> pakai alamat akunnya
        agg[o] = agg.get(o, 0) + a["amount"]
    sup = supply_raw or 1
    return sorted(({"owner": o, "amount": v, "pct": v / sup * 100} for o, v in agg.items()), key=lambda h: -h["pct"])


def concentration(holders):
    top = [h["pct"] for h in holders]
    pool_like = bool(top) and top[0] >= 30.0
    ex = top[1:] if pool_like else top
    return {"top1": top[0] if top else 0.0, "top5": sum(top[:5]), "top10": sum(top[:10]), "top10_ex_pool": sum(ex[:10]),
            "pool_like": pool_like}


def score_token(info, conc, creator, creator_pct, holders_known=True, bundle=None, links=None):
    """Skor risiko 0-100 + kode tanda. Bukan jaminan."""
    flags, pts = [], 0
    if info.get("mint_authority"):
        flags.append("mint_auth")
        pts += 30
    if info.get("freeze_authority"):
        flags.append("freeze_auth")
        pts += 20
    if holders_known and conc:
        t = conc["top10_ex_pool"]
        if t >= 60:
            pts += 25
        elif t >= 40:
            pts += 15
        elif t >= 25:
            pts += 8
        if t >= 40:
            flags.append("concentrated")
    elif not holders_known:
        flags.append("no_holder_data")
    if creator is None:
        flags.append("creator_unknown")
        pts += 5
    elif creator_pct is not None:
        if creator_pct >= 20:
            pts += 20
        elif creator_pct >= 10:
            pts += 12
        elif creator_pct >= 5:
            pts += 6
        if creator_pct >= 10:
            flags.append("creator_holds")
    if bundle:
        if bundle["n_bundle"] >= 3 and bundle["bundle_pct"] >= 5:
            flags.append("bundled_launch")
            pts += 10
            if bundle["bundle_pct"] >= 20:
                flags.append("bundle_heavy")
                pts += 15
            elif bundle["bundle_pct"] >= 10:
                pts += 8
        if bundle["sniper_pct"] >= 10:
            flags.append("sniper_heavy")
            pts += 8
        if bundle.get("partial") or not bundle.get("complete", True):
            flags.append("bundle_partial")
    if links and (links["linked_groups"] or links["linked_to_creator"]) and bundle and bundle["n_bundle"] >= 2:
        flags.append("bundle_linked")  # pendana sama / pendana = pembuat: kemungkinan satu pelaku
        pts += 12 if links["linked_to_creator"] else 8
    risk = int(round(_clip(pts / 100.0) * 100))
    level = "high" if risk >= 50 else "medium" if risk >= 25 else "low"
    if not holders_known and level == "low":
        level = "unknown"  # tanpa data pemegang kita tidak boleh menyimpulkan "rendah" (data penting hilang)
    return risk, level, flags


def _keys(tx):
    return [(k.get("pubkey") if isinstance(k, dict) else k) for k in ((tx or {}).get("transaction") or {}).get("message", {}).get("accountKeys", [])]


def _signers(tx):
    return {k.get("pubkey") for k in ((tx or {}).get("transaction") or {}).get("message", {}).get("accountKeys", [])
            if isinstance(k, dict) and k.get("signer")}


def owner_deltas(tx, mint):
    """{pemilik: selisih saldo token `mint` (unit UI)} pada satu transaksi, dari pre/postTokenBalances."""
    meta = (tx or {}).get("meta") or {}
    out = {}
    for side, sign in (("preTokenBalances", -1), ("postTokenBalances", 1)):
        for b in meta.get(side) or []:
            if b.get("mint") == mint and b.get("owner"):
                ui = b.get("uiTokenAmount") or {}
                out[b["owner"]] = out.get(b["owner"], 0.0) + sign * float(ui.get("uiAmountString") or ui.get("uiAmount") or 0)
    return out


def launch_info(client, mint, max_pages=3, max_txs=25):
    """Transaksi PALING AWAL token: pembuat (penanda tangan transaksi pertama), slot peluncuran, dan hingga `max_txs` transaksi pertama
    (urut lama -> baru) lengkap dengan isinya untuk analisis bundle. Bila riwayat terlalu panjang (> max_pages x 1000) -> complete False.
    Tahan 429: transaksi yang gagal diambil dilewati dan `partial` True."""
    before, page = None, []
    for _ in range(max(1, max_pages)):
        sigs = client.signatures(mint, limit=1000, before=before)
        if not sigs:
            break
        page = sigs
        if len(sigs) < 1000:
            break
        before = sigs[-1]["signature"]
    else:
        return {"creator": None, "created_ts": None, "slot0": None, "txs": [], "complete": False, "partial": False}
    if not page:
        return {"creator": None, "created_ts": None, "slot0": None, "txs": [], "complete": True, "partial": False}
    oldest_first = [x for x in reversed(page) if x.get("err") is None][:max_txs]
    txs, partial = [], False
    for sg in oldest_first:
        try:
            tx = client.transaction(sg["signature"])
        except Exception:  # noqa: BLE001 - RPC membatasi laju / gagal: analisis sebagian
            partial = True
            continue
        if tx:
            txs.append({"sig": sg["signature"], "slot": sg.get("slot") or tx.get("slot"), "block_time": sg.get("block_time"), "tx": tx})
    creator, slot0, ts = None, None, None
    if txs:
        keys = _keys(txs[0]["tx"])
        creator, slot0, ts = (keys[0] if keys else None), txs[0]["slot"], txs[0]["block_time"]
    return {"creator": creator, "created_ts": ts, "slot0": slot0, "txs": txs, "complete": True, "partial": partial}


def find_creator(client, mint, max_pages=3):
    """Penanda tangan transaksi pembuatan mint = tanda tangan tertua. (creator, block_time) atau (None, None)."""
    li = launch_info(client, mint, max_pages, max_txs=1)
    return li["creator"], li["created_ts"]


def analyze_bundle(launch, mint, supply_ui, bundle_window=2, sniper_window=10):
    """Bundle = banyak wallet berbeda yang membeli dalam slot yang sama dengan peluncuran (<= bundle_window slot), biasanya satu pelaku
    (mis. paket Jito). Sniper = pembeli dalam beberapa slot berikutnya (<= sniper_window). Pembeli = pemilik yang menandatangani
    transaksi dan saldo tokennya naik. Mengembalikan None bila data transaksi awal tidak ada."""
    txs, creator, slot0 = launch.get("txs") or [], launch.get("creator"), launch.get("slot0")
    if not txs or slot0 is None or not supply_ui:
        return None
    buyers = {}
    for t in txs:
        signers = _signers(t["tx"])
        for owner, d in owner_deltas(t["tx"], mint).items():
            if d > 0 and owner in signers:
                b = buyers.setdefault(owner, {"amount": 0.0, "slot": t["slot"]})
                b["amount"] += d
                b["slot"] = min(b["slot"], t["slot"])
    dev_buy = buyers.pop(creator, {}).get("amount", 0.0) if creator else 0.0
    rows = []
    for o, b in buyers.items():
        gap = (b["slot"] or slot0) - slot0
        kind = "bundle" if gap <= bundle_window else "sniper" if gap <= sniper_window else None
        if kind:
            rows.append({"owner": o, "pct": b["amount"] / supply_ui * 100, "slot": b["slot"], "gap": gap, "kind": kind})
    rows.sort(key=lambda r: -r["pct"])
    bun = [r for r in rows if r["kind"] == "bundle"]
    sn = [r for r in rows if r["kind"] == "sniper"]
    return {"slot0": slot0, "n_bundle": len(bun), "bundle_pct": sum(r["pct"] for r in bun), "same_slot_n": sum(1 for r in bun if r["gap"] == 0),
            "n_snipers": len(sn), "sniper_pct": sum(r["pct"] for r in sn), "dev_buy_pct": dev_buy / supply_ui * 100,
            "wallets": rows[:20], "partial": bool(launch.get("partial")), "complete": bool(launch.get("complete", True))}


def funding_source(client, wallet):
    """Pengirim SOL pertama ke wallet baru (pendana). None bila wallet lama/aktif (> 1000 tx) atau tak ditemukan."""
    sigs = client.signatures(wallet, limit=1000)
    if not sigs or len(sigs) >= 1000:
        return None
    tx = client.transaction(sigs[-1]["signature"])
    for ix in (((tx or {}).get("transaction") or {}).get("message") or {}).get("instructions") or []:
        p = ix.get("parsed") if isinstance(ix, dict) else None
        if isinstance(p, dict) and p.get("type") in ("transfer", "transferWithSeed"):
            info = p.get("info") or {}
            if info.get("destination") == wallet and info.get("source") and info["source"] != wallet:
                return info["source"]
    return None


def link_funders(client, bundle, creator, max_checks=6):
    """Telusuri pendana dari wallet bundle/sniper terbesar. Pendana yang sama untuk >= 2 wallet, atau pendana = pembuat, = satu pelaku.
    Mengembalikan {funders: {pendana: [wallet]}, linked_to_creator, linked_groups, checked, partial}."""
    funders, checked, partial = {}, 0, False
    for r in (bundle or {}).get("wallets", [])[:max_checks]:
        try:
            f = funding_source(client, r["owner"])
        except Exception:  # noqa: BLE001
            partial = True
            continue
        checked += 1
        r["funder"] = f
        if f:
            funders.setdefault(f, []).append(r["owner"])
    groups = {f: w for f, w in funders.items() if len(w) >= 2 or f == creator}
    return {"funders": groups, "linked_to_creator": bool(creator and creator in funders), "linked_groups": len(groups),
            "checked": checked, "partial": partial}


def cluster_wallets(creator, bundle, links, max_wallets=6):
    """Wallet yang dipantau saldonya sebagai 'klaster dev': pembuat + wallet bundle yang terhubung pendanaan, lalu bundle terbesar."""
    out = [{"owner": creator, "role": "creator"}] if creator else []
    linked = {w for ws in (links or {}).get("funders", {}).values() for w in ws}
    rest = [r for r in (bundle or {}).get("wallets", []) if r["kind"] == "bundle"]
    for r in sorted(rest, key=lambda r: (r["owner"] not in linked, -r["pct"])):
        if len(out) >= max_wallets:
            break
        out.append({"owner": r["owner"], "role": "bundle_linked" if r["owner"] in linked else "bundle"})
    return out


def parse_wallet_trades(tx, wallet, sol_usd):
    """Swap wallet dari selisih saldo pada satu transaksi. List {mint, side BUY|SELL, token, sol, usd}; kosong bila gagal/bukan swap.
    Satu token dominan -> nilai USD dari kaki SOL/WSOL/stablecoin; lebih dari satu token berubah -> usd None."""
    if not tx or not isinstance(tx, dict):
        return []
    meta = tx.get("meta") or {}
    if meta.get("err") is not None:
        return []
    keys = [(k.get("pubkey") if isinstance(k, dict) else k) for k in ((tx.get("transaction") or {}).get("message") or {}).get("accountKeys", [])]
    if wallet not in keys:
        return []
    idx = keys.index(wallet)
    pre_l, post_l = meta.get("preBalances") or [], meta.get("postBalances") or []
    if idx >= len(pre_l) or idx >= len(post_l):
        return []
    sol = (post_l[idx] - pre_l[idx]) / LAMPORTS
    if idx == 0:
        sol += (meta.get("fee") or 0) / LAMPORTS  # fee payer: jangan hitung biaya jaringan sebagai modal swap
    delta = {}
    for side, sign in (("preTokenBalances", -1), ("postTokenBalances", 1)):
        for b in meta.get(side) or []:
            if b.get("owner") == wallet:
                amt = float((b.get("uiTokenAmount") or {}).get("uiAmountString") or (b.get("uiTokenAmount") or {}).get("uiAmount") or 0)
                delta[b["mint"]] = delta.get(b["mint"], 0.0) + sign * amt
    stable = sum(v for m, v in delta.items() if m in STABLES)
    sol += delta.get(WSOL, 0.0)
    moved = {m: v for m, v in delta.items() if m not in STABLES and m != WSOL and abs(v) > 0}
    quote_usd = sol * sol_usd + stable  # + = wallet menerima kuota (jual), - = wallet membayar (beli)
    out = []
    for m, v in moved.items():
        side = "BUY" if v > 0 else "SELL"
        if (side == "BUY" and quote_usd >= 0) or (side == "SELL" and quote_usd <= 0):
            continue  # arah token dan kuota tidak konsisten (mis. transfer biasa/airdrop): bukan swap
        out.append({"mint": m, "side": side, "token": abs(v), "sol": abs(sol), "usd": abs(quote_usd) if len(moved) == 1 else None})
    return out
