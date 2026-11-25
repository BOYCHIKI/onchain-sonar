"""Transport palsu berbasis fixture JSON (tests/fixtures) untuk tes offline dan mode --demo.
Mengembalikan bentuk respons API nyata; endpoint tak dikenal -> 404."""
import json
import os
import re
from urllib.parse import parse_qs, urlparse

FIX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "fixtures")


def load(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return json.load(f)


def synth_fills(address, now=None):
    """Riwayat fill sintetis deterministik per alamat (bentuk respons userFills); tingkat kemahiran berbeda tiap dompet."""
    import random
    import time
    now = time.time() if now is None else now
    r = random.Random(address)
    skill = r.random()  # 0 = buruk, 1 = bagus
    wr = 0.35 + 0.40 * skill
    coins = ["BTC", "ETH", "SOL", "HYPE", "XRP"]
    fills, oid, t = [], 1000, now - 20 * 86400
    for _ in range(90):
        t += r.uniform(3000, 18000)
        coin = r.choice(coins)
        win = r.random() < wr
        size = r.uniform(5e3, 4e5)
        pnl = size * (r.uniform(0.004, 0.03) if win else -r.uniform(0.004, 0.03 + 0.02 * (1 - skill)))
        fee = size * 0.00035
        oid += 1
        for d, p, ts in (("Open Long", 0.0, t - 600), ("Close Long", pnl, t)):
            fills.append({"coin": coin, "px": "100.0", "sz": "1.0", "side": "B" if d.startswith("Open") else "A",
                          "time": int(ts * 1000), "startPosition": "0.0", "dir": d, "closedPnl": f"{p:.4f}",
                          "hash": "0x" + "0" * 64, "oid": oid if d.startswith("Close") else oid - 100000, "crossed": True,
                          "fee": f"{fee:.4f}", "tid": oid})
    return list(reversed(fills))


def synth_portfolio(address, now=None):
    """Respons `portfolio` sintetis (jendela month & allTime) dari fill sintetis yang sama: PnL kumulatif + nilai akun."""
    import time
    now = time.time() if now is None else now
    fills = [f for f in synth_fills(address, now) if f["dir"].startswith("Close")]
    pts = sorted((f["time"] / 1000.0, float(f["closedPnl"])) for f in fills)

    def curve(start, n):
        step = (now - start) / n
        av, pnl, i, cum = [], [], 0, 0.0
        for k in range(n + 1):
            t = start + k * step
            while i < len(pts) and pts[i][0] <= t:
                cum += pts[i][1]
                i += 1
            av.append([int(t * 1000), f"{5e6 + cum:.2f}"])
            pnl.append([int(t * 1000), f"{cum:.2f}"])
        return {"accountValueHistory": av, "pnlHistory": pnl, "vlm": "1000000.0"}
    return [["month", curve(now - 30 * 86400, 45)], ["allTime", curve(now - 90 * 86400, 90)]]


def hl_listing_state(phase):
    """Keadaan listing Hyperliquid sintetis: fase 0 = baseline; fase 1 = perp baru, delisting, dex HIP-3 baru, token spot baru."""
    u = lambda n, lev=10, dl=False: {"name": n, "szDecimals": 3, "maxLeverage": lev, "marginTableId": 1, **({"isDelisted": True} if dl else {})}
    main = [u("BTC", 40), u("ETH", 25), u("SOL", 20), u("OLDPERP", 5), u("DELME", 3)]
    xyz = [u("xyz:AAPL", 10), u("xyz:TSLA", 10)]
    tok = lambda i, n, canon=False, evm=None: {"name": n, "szDecimals": 2, "weiDecimals": 8, "index": i, "tokenId": f"0x{i:032x}",
                                               "isCanonical": canon, "fullName": None, "evmContract": {"address": evm} if evm else None}
    spot = [tok(0, "USDC", True), tok(1, "PURR", True), tok(2, "HFUN")]
    if phase >= 1:
        main[4] = u("DELME", 3, dl=True)
        main.append(u("NEWPERP", 12))
        xyz.append(u("xyz:NVDA", 10))
        spot.append(tok(3, "MEMEX", False, "0x" + "ab" * 20))
    return {"main": {"universe": main}, "xyz": {"universe": xyz}, "spot": {"tokens": spot, "universe": []},
            "dexs": [None, {"name": "xyz", "fullName": "XYZ"}]}


_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58(seed, n=44):
    """Alamat/tanda tangan Solana FIKTIF berbentuk base58 (deterministik)."""
    import hashlib
    h = hashlib.sha512(seed.encode()).digest()
    return "".join(_B58[x % 58] for x in h[:n])


SOL_MINT, SOL_SAFE, SOL_CREATOR, SOL_POOLAUTH = b58("sol-mint-risky"), b58("sol-mint-safe"), b58("sol-creator"), b58("sol-pool-auth")
SOL_WALLET = b58("sol-smart-wallet")
SOL_KIDS = [b58(f"sol-kid{i}") for i in range(3)]
SOL_HOLDERS = [b58(f"sol-holder{i}") for i in range(3)]
SOL_SUPPLY_UI, SOL_DEC = 1_000_000_000, 6
SOL_BUNDLE = [b58(f"sol-bundle{i}") for i in range(4)]   # B1,B2 didanai FUNDER yang sama; B3 didanai pembuat; B4 pendana unik
SOL_SNIPER, SOL_FUNDER = b58("sol-sniper"), b58("sol-funder")


def sol_state():
    """Keadaan Solana sintetis: mint berisiko (otoritas mint aktif, pembuat 12%, pecah ke 3 wallet), mint aman, wallet pantauan."""
    raw = lambda pct: int(SOL_SUPPLY_UI * 10 ** SOL_DEC * pct / 100)
    acct = lambda tag: b58("acct-" + tag)
    accounts = {acct("pool"): (SOL_POOLAUTH, raw(55)), acct("creator"): (SOL_CREATOR, raw(12))}
    for i, k in enumerate(SOL_KIDS):
        accounts[acct(f"kid{i}")] = (k, raw(6))
    for i, h in enumerate(SOL_HOLDERS):
        accounts[acct(f"h{i}")] = (h, raw(3))
    safe_acc = {acct("spool"): (SOL_POOLAUTH, raw(40)), acct("s1"): (SOL_HOLDERS[0], raw(2)), acct("s2"): (SOL_HOLDERS[1], raw(2))}
    create_tx = {"blockTime": 1794900000, "meta": {"err": None, "fee": 5000, "preBalances": [10 ** 9], "postBalances": [10 ** 9 - 5000],
                                                   "preTokenBalances": [], "postTokenBalances": []},
                 "transaction": {"message": {"accountKeys": [{"pubkey": SOL_CREATOR, "signer": True, "writable": True}]}}}
    csig = b58("create-sig", 64)
    # skenario peluncuran ber-bundle: 4 wallet membeli 3% masing-masing pada slot 1000-1001, 1 sniper 2% di slot 1005, 1 pembeli organik di 1100
    buy = lambda who, pct, tag: (b58(tag, 64), {"blockTime": 1794900000, "meta": {"err": None, "fee": 5000, "preBalances": [10 ** 9], "postBalances": [10 ** 9 - 5000],
          "preTokenBalances": [], "postTokenBalances": [{"accountIndex": 0, "mint": SOL_MINT, "owner": who, "uiTokenAmount": {
              "amount": str(int(SOL_SUPPLY_UI * 10 ** SOL_DEC * pct / 100)), "decimals": SOL_DEC, "uiAmount": SOL_SUPPLY_UI * pct / 100,
              "uiAmountString": str(SOL_SUPPLY_UI * pct / 100)}}]},
          "transaction": {"message": {"accountKeys": [{"pubkey": who, "signer": True, "writable": True}]}}})
    plan = [(SOL_BUNDLE[0], 3, "bundle-b1", 1000), (SOL_BUNDLE[1], 3, "bundle-b2", 1000), (SOL_BUNDLE[2], 3, "bundle-b3", 1000),
            (SOL_BUNDLE[3], 3, "bundle-b4", 1001), (SOL_SNIPER, 2, "bundle-sniper", 1005), (b58("sol-organic"), 1, "bundle-organic", 1100)]
    sig_slot, order, txs = {csig: 1000}, [], {}
    for who, pct, tag, slot in plan:
        sg, tx = buy(who, pct, tag)
        txs[sg], sig_slot[sg] = tx, slot
        order.append(sg)
    sigs_mint = list(reversed(order)) + [csig]          # terbaru -> terlama
    fund = {}
    for who, funder in zip(SOL_BUNDLE, [SOL_FUNDER, SOL_FUNDER, SOL_CREATOR, b58("sol-other-funder")]):
        fsg = b58("fund-" + who[:8], 64)
        txs[fsg] = {"blockTime": 1794899000, "meta": {"err": None}, "transaction": {"message": {
            "accountKeys": [{"pubkey": funder, "signer": True}, {"pubkey": who}],
            "instructions": [{"program": "system", "parsed": {"type": "transfer", "info": {"source": funder, "destination": who, "lamports": 10 ** 9}}}]}}}
        fund[who] = [fsg]
    return {
        "mints": {SOL_MINT: {"decimals": SOL_DEC, "supply": SOL_SUPPLY_UI * 10 ** SOL_DEC, "mintAuthority": SOL_CREATOR, "freezeAuthority": None},
                  SOL_SAFE: {"decimals": SOL_DEC, "supply": SOL_SUPPLY_UI * 10 ** SOL_DEC, "mintAuthority": None, "freezeAuthority": None}},
        "largest": {SOL_MINT: list(accounts), SOL_SAFE: list(safe_acc)}, "accounts": {**accounts, **safe_acc},
        "sigs": {SOL_MINT: sigs_mint, SOL_SAFE: [b58("safe-create", 64)], SOL_WALLET: [], **fund},
        "txs": {csig: create_tx, **txs, b58("safe-create", 64): {**create_tx, "transaction": {"message": {"accountKeys": [
            {"pubkey": SOL_HOLDERS[2], "signer": True}]}}}},
        "sig_err": {}, "sig_time": {}, "sig_slot": sig_slot,
        "balances": {(SOL_CREATOR, SOL_MINT): SOL_SUPPLY_UI * 0.12, (SOL_HOLDERS[2], SOL_SAFE): 0.0,
                     **{(b, SOL_MINT): SOL_SUPPLY_UI * 0.03 for b in SOL_BUNDLE}},
        "limited": set(), "symbols": {SOL_MINT: "SOLX", SOL_SAFE: "SAFE"},
    }


def sol_swap_tx(wallet, mint, token_delta, sol_delta, fee=5000, err=None, usdc_delta=0.0, extra_mint=None, extra_delta=0.0):
    """Transaksi swap sintetis (jsonParsed) untuk `wallet`: selisih token `mint` dan SOL (+ opsional USDC / token kedua)."""
    pre_l = 20 * 10 ** 9
    post_l = pre_l + int(sol_delta * 10 ** 9) - fee
    ui = lambda v: {"amount": str(int(abs(v) * 10 ** 6)), "decimals": 6, "uiAmount": v, "uiAmountString": str(v)}
    pre_tok, post_tok = [], []
    for m, d in [(mint, token_delta)] + ([(extra_mint, extra_delta)] if extra_mint else []) + \
            ([("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", usdc_delta)] if usdc_delta else []):
        pre_tok.append({"accountIndex": 1, "mint": m, "owner": wallet, "uiTokenAmount": ui(100.0)})
        post_tok.append({"accountIndex": 1, "mint": m, "owner": wallet, "uiTokenAmount": ui(100.0 + d)})
    pre_tok.append({"accountIndex": 2, "mint": mint, "owner": b58("some-pool"), "uiTokenAmount": ui(1e6)})   # pihak lain: harus diabaikan
    post_tok.append({"accountIndex": 2, "mint": mint, "owner": b58("some-pool"), "uiTokenAmount": ui(1e6 - token_delta)})
    return {"blockTime": 1795000100, "meta": {"err": err, "fee": fee, "preBalances": [pre_l, 5], "postBalances": [post_l, 5],
                                               "preTokenBalances": pre_tok, "postTokenBalances": post_tok},
            "transaction": {"message": {"accountKeys": [{"pubkey": wallet, "signer": True, "writable": True},
                                                        {"pubkey": b58("some-pool"), "signer": False}]}}}


def sol_add_swap(state, wallet, sig, mint, token_delta, sol_delta, ts=1795000100, **kw):
    """Tambahkan transaksi swap terbaru untuk `wallet` pada keadaan Solana sintetis."""
    err = kw.get("err")
    state["txs"][sig] = sol_swap_tx(wallet, mint, token_delta, sol_delta, **kw)
    state["sigs"].setdefault(wallet, []).insert(0, sig)
    state["sig_time"][sig] = ts
    if err:
        state["sig_err"][sig] = err
    return sig


def sol_rpc(state, req):
    """Jawab satu permintaan JSON-RPC Solana dari keadaan sintetis."""
    m, p, rid = req["method"], req.get("params", []), req.get("id", 1)
    ok = lambda result: {"jsonrpc": "2.0", "id": rid, "result": result}
    if m in state["limited"]:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": 429, "message": "Too many requests for a specific RPC call"}}
    if m == "getAccountInfo":
        i = state["mints"].get(p[0])
        if not i:
            return ok({"context": {"slot": 1}, "value": None})
        return ok({"context": {"slot": 1}, "value": {"data": {"parsed": {"info": {"decimals": i["decimals"], "supply": str(i["supply"]),
                   "mintAuthority": i["mintAuthority"], "freezeAuthority": i["freezeAuthority"], "isInitialized": True}, "type": "mint"},
                   "program": "spl-token", "space": 82}, "owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"}})
    if m == "getTokenLargestAccounts":
        return ok({"context": {"slot": 1}, "value": [{"address": a, "amount": str(state["accounts"][a][1]), "decimals": 6,
                   "uiAmount": state["accounts"][a][1] / 1e6} for a in state["largest"].get(p[0], [])]})
    if m == "getMultipleAccounts":
        vals = []
        for a in p[0]:
            acc = state["accounts"].get(a)
            vals.append(None if not acc else {"data": {"parsed": {"info": {"owner": acc[0], "mint": "x", "state": "initialized",
                        "tokenAmount": {"amount": str(acc[1])}}, "type": "account"}, "program": "spl-token", "space": 165}})
        return ok({"context": {"slot": 1}, "value": vals})
    if m == "getSignaturesForAddress":
        lst, opt = state["sigs"].get(p[0], []), (p[1] if len(p) > 1 else {})
        if opt.get("before") in lst:
            lst = lst[lst.index(opt["before"]) + 1:]
        if opt.get("until") in lst:
            lst = lst[:lst.index(opt["until"])]
        return ok([{"signature": s, "slot": state.get("sig_slot", {}).get(s, 1), "err": state["sig_err"].get(s), "memo": None, "blockTime": state["sig_time"].get(s, 1794900000)}
                   for s in lst[: int(opt.get("limit", 1000))]])
    if m == "getTransaction":
        return ok(state["txs"].get(p[0]))
    if m == "getTokenAccountsByOwner":
        bal = state["balances"].get((p[0], p[1]["mint"]))
        return ok({"context": {"slot": 1}, "value": [] if bal is None else [{"pubkey": "x", "account": {"data": {"parsed": {"info": {
            "tokenAmount": {"uiAmount": bal, "uiAmountString": str(bal)}}}}}}]})
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "Method not found"}}


class FixtureTransport:
    def __init__(self):
        self.phase = 0          # fase keadaan Hyperliquid (hl_states_t{phase}.json)
        self.mm_full = True     # False: sembunyikan transfer NEWT (simulasi sebelum sinyal)
        self.calls = []
        self.gmgn_requests, self.gmgn_data, self.gmgn_fail = [], {}, 0
        self.gt_ohlcv_calls, self.gt_ohlcv_fail = [], 0
        self.helius_requests, self.helius_accounts, self.helius_fail, self.helius_total = [], [], 0, 0
        self.hl_term_calls, self.hl_term_fail = [], 0
        self.openai_requests, self.openai_fail, self.openai_reject = [], 0, []
        self.anthropic_requests, self.anthropic_fail = [], 0
        self.logo_calls, self.logo_files = [], {}
        self.openai_reply = json.dumps({"summary": "Funding positif dan OI naik.", "observations": ["a", "b"], "risks": ["r"], "watch": ["w"], "confidence": "medium", "data_gaps": ["g"]})
        self.telegram_updates, self.telegram_answers, self.telegram_markup_edits = [], [], []
        self.telegram_sent = []  # body JSON pesan Telegram yang 'terkirim'
        self.telegram_fail = False
        self.telegram_edited = []
        self.telegram_fail_edit = False
        self._mid = 4000
        self.fail_hl_for = set()  # alamat yang dibuat gagal (tes isolasi error)
        self.sol_hosts = {"api.mainnet-beta.solana.com"}  # host RPC Solana yang dikenali (tambah untuk uji failover)
        self.sol_fail = {}          # host -> ("http", 429) | ("json", -32007, "pesan") | ("body", "teks")
        self.sol_hits = []          # urutan host yang dipanggil
        self.es_limited = set()     # apikey Etherscan yang selalu kena rate limit
        self.es_invalid = set()     # apikey Etherscan yang tidak valid
        self.es_keys_seen = []      # urutan apikey yang dipakai
        self.sol = sol_state()      # keadaan RPC Solana sintetis (ubah di tes)
        self.hl_listing_phase = 0   # 0 = baseline listing HL, 1 = ada listing/delisting baru
        self.fail_hl_listing = set()  # tipe permintaan yang dibuat gagal: {"meta","spotMeta","perpDexs"}
        self.gt_override = {}       # jaringan -> respons GeckoTerminal pengganti (uji ambang/sinyal)
        self.no_by_time = False    # True: userFillsByTime gagal (uji cadangan userFills)
        self.no_portfolio = False  # True: portfolio gagal (uji cadangan kurva fill)
        self.extra_transfers = {}  # contract -> list transfer tambahan (tes pemantauan dev)
        self.extra_txs = {}        # alamat -> list tx native tambahan (tes deteksi deploy)

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append((method, url))
        u = urlparse(url)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        ok = lambda obj, st=200: (st, {"content-type": "application/json"}, json.dumps(obj).encode())
        try:
            if u.netloc == "api.hyperliquid.xyz":
                req = json.loads(body)
                if req["type"] in ("candleSnapshot", "l2Book", "fundingHistory", "metaAndAssetCtxs"):
                    self.hl_term_calls.append(req)
                    if self.hl_term_fail:
                        return ok({"error": "boom"}, self.hl_term_fail)
                    if req["type"] == "candleSnapshot":
                        t0 = req["req"]["endTime"] - 300_000 * 5
                        return ok([{"t": t0 + 300_000 * i, "T": t0 + 300_000 * (i + 1) - 1, "s": req["req"]["coin"], "i": req["req"]["interval"],
                                    "o": str(100 + i), "c": str(101 + i), "h": str(102 + i), "l": str(99 + i), "v": "10.5", "n": 7} for i in range(5)][::-1])
                    if req["type"] == "l2Book":
                        mid = 100.0
                        return ok({"coin": req["coin"], "time": 1_700_000_000_000, "levels": [
                            [{"px": str(mid - 0.5 - i), "sz": str(1 + i), "n": 2} for i in range(20)],
                            [{"px": str(mid + 0.5 + i), "sz": str(2 + i), "n": 3} for i in range(20)]]})
                    if req["type"] == "fundingHistory":
                        return ok([{"coin": req["coin"], "fundingRate": "0.0000125", "premium": "-0.0003", "time": 1_700_000_000_000 + 3_600_000 * i} for i in range(3)])
                    return ok([{"universe": [{"name": "BTC"}, {"name": "ETH"}, {"name": "xyz:AAPL"}]}, [
                        {"funding": "0.0000125", "openInterest": "1000", "prevDayPx": "98", "dayNtlVlm": "5000000", "premium": "-0.0003", "oraclePx": "100.1", "markPx": "100", "midPx": "100"},
                        {"funding": "-0.00002", "openInterest": "5000", "prevDayPx": "50", "dayNtlVlm": "2000000", "premium": "0.0001", "oraclePx": "49.9", "markPx": "50", "midPx": "50"},
                        {"funding": "0", "openInterest": "10", "prevDayPx": "1", "dayNtlVlm": "100", "premium": "0", "oraclePx": "1", "markPx": "1", "midPx": "1"}]])
                if req["type"] == "allMids":
                    return ok(load("hl_allmids.json"))
                if req["type"] in ("meta", "spotMeta", "perpDexs"):
                    if req["type"] in self.fail_hl_listing or (req["type"] == "meta" and req.get("dex") in self.fail_hl_listing):
                        return ok({"error": "boom"}, 500)
                    st = hl_listing_state(self.hl_listing_phase)
                    if req["type"] == "perpDexs":
                        return ok(st["dexs"])
                    if req["type"] == "spotMeta":
                        return ok(st["spot"])
                    return ok(st[req.get("dex") or "main"])
                if req["type"] == "userFillsByTime":
                    if self.no_by_time or req["user"].lower() in self.fail_hl_for:
                        return ok({"error": "boom"}, 500)
                    rows = [f for f in reversed(synth_fills(req["user"].lower())) if f["time"] >= req["startTime"]]
                    return ok(rows[:2000])
                if req["type"] == "portfolio":
                    if self.no_portfolio or req["user"].lower() in self.fail_hl_for:
                        return ok({"error": "boom"}, 500)
                    return ok(synth_portfolio(req["user"].lower()))
                if req["type"] == "userFills":
                    if req["user"].lower() in self.fail_hl_for:
                        return ok({"error": "boom"}, 500)
                    return ok(synth_fills(req["user"].lower()))
                if req["type"] == "clearinghouseState":
                    if req["user"].lower() in self.fail_hl_for:
                        return ok({"error": "boom"}, 500)
                    st = load(f"hl_states_t{self.phase}.json").get(req["user"].lower())
                    return ok(st or {"marginSummary": {"accountValue": "0.0", "totalMarginUsed": "0.0",
                                                       "totalNtlPos": "0.0", "totalRawUsd": "0.0"},
                                     "assetPositions": [], "withdrawable": "0.0", "time": 1795000000000})
            if u.netloc in self.sol_hosts:
                self.sol_hits.append(u.netloc)
                f = self.sol_fail.get(u.netloc)
                if f and f[0] == "http":
                    return f[1], {"content-type": "application/json"}, b"{}"
                if f and f[0] == "json":
                    return ok({"jsonrpc": "2.0", "id": 1, "error": {"code": f[1], "message": f[2] if len(f) > 2 else "limit"}})
                if f and f[0] == "body":
                    return 200, {"content-type": "text/plain"}, f[1].encode()
                return ok(sol_rpc(self.sol, json.loads(body)))
            if u.netloc == "api.geckoterminal.com":
                om = re.search(r"/networks/([a-z_]+)/pools/([A-Za-z0-9]+)/ohlcv/(minute|hour|day)$", u.path)
                if om and self.gt_ohlcv_fail:
                    return ok({"errors": [{"status": str(self.gt_ohlcv_fail)}]}, self.gt_ohlcv_fail)
                if om:
                    self.gt_ohlcv_calls.append({"network": om.group(1), "pool": om.group(2), "tf": om.group(3), "query": q})
                    base = 1_700_000_000
                    return ok({"data": {"attributes": {"ohlcv_list": [[base - 300 * i, 1.0 + i * 0.01, 1.05 + i * 0.01, 0.95 + i * 0.01, 1.02 + i * 0.01, 1000.0 + i] for i in range(5)]}}})
                tm = re.search(r"/networks/([a-z_]+)/tokens/([A-Za-z0-9]+)$", u.path)
                if tm:
                    sym = self.sol["symbols"].get(tm.group(2), "FIX")
                    return ok({"data": {"id": f"{tm.group(1)}_{tm.group(2)}", "type": "token", "attributes": {
                        "address": tm.group(2), "name": f"{sym} Token", "symbol": sym, "price_usd": "0.0001"}}})
                m = re.search(r"/networks/([a-z_]+)/new_pools$", u.path)
                if m and m.group(1) in self.gt_override:
                    return ok(self.gt_override[m.group(1)])
                if m:
                    return ok(load(f"gt_new_pools_{m.group(1)}.json"))
            if u.netloc == "mainnet.helius-rpc.com":                    # Helius DAS getTokenAccounts (peta pemegang)
                try:
                    rb = json.loads(body) if body else {}
                except ValueError:
                    rb = {}
                self.helius_requests.append({"query": q, "body": rb})
                if self.helius_fail:
                    return ok({"jsonrpc": "2.0", "error": {"code": -32000, "message": "nope"}, "id": "sonar"})
                pr = rb.get("params") or {}
                pg, lim = int(pr.get("page") or 1), int(pr.get("limit") or 1000)
                rows = self.helius_accounts[(pg - 1) * lim: pg * lim]
                return ok({"jsonrpc": "2.0", "id": "sonar", "result": {"total": self.helius_total or len(self.helius_accounts), "limit": lim, "page": pg, "token_accounts": rows}})
            if u.netloc == "stats-data.hyperliquid.xyz":
                return ok(load("hl_leaderboard.json"))
            if u.netloc == "api.github.com":
                p = u.path
                if re.search(r"/commits$", p):
                    return ok(load("gh_commits.json"))
                m = re.search(r"/commits/([0-9a-f]{7})", p)
                if m:
                    return ok(load(f"gh_commit_{m.group(1)}.json"))
                if re.search(r"/pulls$", p):
                    return ok(load("gh_pulls.json"))
                m = re.search(r"/pulls/(\d+)/files$", p)
                if m:
                    return ok(load(f"gh_pull_{m.group(1)}_files.json"))
            if u.netloc == "api.etherscan.io":
                self.es_keys_seen.append(q.get("apikey"))
                if q.get("apikey") in self.es_limited:
                    return ok({"status": "0", "message": "NOTOK", "result": "Max rate limit reached"})
                if q.get("apikey") in self.es_invalid:
                    return ok({"status": "0", "message": "NOTOK", "result": "Invalid API Key"})
                return ok(self._etherscan(q))
            if u.netloc in ("assets.geckoterminal.com", "app.hyperliquid.xyz"):
                self.logo_calls.append(url)
                raw, ct = self.logo_files.get(url, (b"<html>spa fallback</html>", "text/html")) if u.netloc == "app.hyperliquid.xyz" else self.logo_files.get(url, (None, None))
                if raw is None:
                    return 404, {"content-type": "text/plain"}, b"nope"
                return 200, {"content-type": ct}, raw
            if u.netloc == "api.openai.com":
                try:
                    ob = json.loads(body) if body else None
                except ValueError:
                    ob = None
                self.openai_requests.append({"path": u.path, "headers": dict(headers or {}), "body": ob})
                if self.openai_fail:
                    return ok({"error": {"message": "nope sk-should-never-leak"}}, self.openai_fail)
                if u.path.endswith("/models"):
                    return ok({"data": [{"id": "gpt-4o-mini", "created": 1721172741}, {"id": "gpt-4o", "created": 1715367049}, {"id": "gpt-4o-mini-2024-07-18", "created": 1721172717},
                                       {"id": "gpt-6.2-sol", "created": 1795000000}, {"id": "gpt-6.2-astra", "created": 1794000000}, {"id": "gpt-5-mini", "created": 1754425867}, {"id": "gpt-5", "created": 1754425777}, {"id": "gpt-5-mini-2025-08-07", "created": 1754425867},
                                       {"id": "gpt-4o-audio-preview", "created": 1727460443}, {"id": "gpt-live-1", "created": 1760000000}, {"id": "gpt-image-1", "created": 1745517030}, {"id": "text-embedding-3-small", "created": 1705948997}]})
                for prm in self.openai_reject:
                    if prm in (ob or {}):
                        return ok({"error": {"message": f"Unsupported parameter: '{prm}' is not supported with this model."}}, 400)
                return ok({"model": ob["model"], "choices": [{"message": {"content": self.openai_reply}}], "usage": {"prompt_tokens": 120, "completion_tokens": 80}})
            if u.netloc == "api.anthropic.com":
                try:
                    ab = json.loads(body) if body else None
                except ValueError:
                    ab = None
                self.anthropic_requests.append({"path": u.path, "headers": dict(headers or {}), "body": ab})
                if self.anthropic_fail:
                    return ok({"type": "error", "error": {"type": "authentication_error", "message": "nope sk-ant-should-never-leak"}}, self.anthropic_fail)
                if u.path.endswith("/models"):
                    return ok({"data": [{"id": "claude-haiku-5-5"}, {"id": "claude-sonnet-5-5"}, {"id": "claude-opus-5-5"}, {"id": "claude-fable-5-2"}]})
                return ok({"model": ab["model"], "content": [{"type": "text", "text": self.openai_reply}], "usage": {"input_tokens": 130, "output_tokens": 90}})
            if u.netloc == "openapi.gmgn.ai":
                self.gmgn_requests.append({"path": u.path, "query": q, "headers": dict(headers or {})})
                if self.gmgn_fail:
                    return ok({"code": 40100, "error": "RATE_LIMIT_EXCEEDED", "message": "slow down"}, 429) if self.gmgn_fail == 429 else ok({}, self.gmgn_fail)
                kind = u.path.rsplit("/", 1)[-1]
                return ok({"code": 0, "data": {"list": list(self.gmgn_data.get((kind, q.get("chain")), []))}})
            if u.netloc == "api.telegram.org":
                if self.telegram_fail:
                    return ok({"ok": False, "error_code": 400, "description": "Bad Request: chat not found"}, 400)
                b = json.loads(body)
                if u.path.endswith("/getUpdates"):
                    ups, self.telegram_updates = list(self.telegram_updates), []
                    return ok({"ok": True, "result": ups})
                if u.path.endswith("/answerCallbackQuery"):
                    self.telegram_answers.append(b)
                    return ok({"ok": True, "result": True})
                if u.path.endswith("/editMessageReplyMarkup"):
                    self.telegram_markup_edits.append(b)
                    return ok({"ok": True, "result": {}})
                if u.path.endswith("/editMessageText"):
                    if self.telegram_fail_edit:
                        return ok({"ok": False, "error_code": 400, "description": "Bad Request: message to edit not found"}, 400)
                    self.telegram_edited.append(b)
                    return ok({"ok": True, "result": {"message_id": b["message_id"], "text": b["text"]}})
                self.telegram_sent.append(b)
                self._mid += 1
                return ok({"ok": True, "result": {"message_id": self._mid, "text": b["text"]}})
        except FileNotFoundError:
            pass
        return ok({"error": "fixture tidak ada", "url": url}, 404)

    def _etherscan(self, q):
        empty = {"status": "0", "message": "No transactions found", "result": []}
        act = q.get("action")
        try:
            if act == "getcontractcreation":
                return load(f"es_creation_{q['contractaddresses'][2:10]}.json")
            if act == "eth_getCode":
                code = set(load("es_code.json")["contracts"])
                return {"jsonrpc": "2.0", "id": 1, "result": "0x6080604052" if q["address"].lower() in code else "0x"}
            if act == "tokensupply":
                return load(f"es_tokensupply_{q['contractaddress'][2:10]}.json")
            if act == "tokentx" and q.get("contractaddress"):
                d = load(f"es_tokentx_contract_{q['contractaddress'][2:10]}.json")
                allrows = sorted(d["result"] + self.extra_transfers.get(q["contractaddress"].lower(), []),
                                 key=lambda t: (int(t["timeStamp"]), t["hash"]))
                if q.get("sort") == "desc":
                    allrows = list(reversed(allrows))
                # paginasi seperti Etherscan: page & offset
                page, off = int(q.get("page", 1)), int(q.get("offset", 1000))
                rows = allrows[(page - 1) * off: page * off]
                return {**d, "result": rows} if rows else empty
            if act == "tokentx":
                d = load(f"es_tokentx_addr_{q['address'][2:10]}.json")
                if not self.mm_full:
                    d = {**d, "result": [r for r in d["result"] if r["tokenSymbol"] != "NEWT"]}
                if q.get("sort") == "desc":
                    d = {**d, "result": list(reversed(d["result"]))}
                return d
            if act == "txlist":
                extra = self.extra_txs.get(q["address"].lower(), [])
                try:
                    d = load(f"es_txlist_{q['address'][2:10]}.json")
                except FileNotFoundError:
                    d = empty
                rows = sorted(list(d.get("result") or []) + extra, key=lambda t: int(t["timeStamp"]))
                if q.get("sort") == "desc":
                    rows.reverse()
                return {"status": "1", "message": "OK", "result": rows} if rows else empty
        except FileNotFoundError:
            return empty
        return empty
