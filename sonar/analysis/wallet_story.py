"""Bedah wallet: susun 'cerita' dana masuk -> beli -> pegang -> jual dari tx native + transfer token.
Teks berbasis template Bahasa Indonesia (tanpa LLM). Keterbatasan: penjualan yang menghasilkan ETH native lewat
router (internal tx) tidak terlihat di txlist, sehingga hasil jual bisa kosong ('—')."""
from .. import fmt
from .early_buyers import STABLES, WRAPPED, trace_funding


# Teks template per bahasa. Kunci "id" = bawaan.
TXT = {
    "id": {
        "empty": "Tidak ada pembelian token terdeteksi untuk dompet ini.",
        "funding": "Dana masuk", "funding_text": "Dompet menerima {amt} {sym} (≈{usd}) dari {src} pada {ts}.",
        "funding_none": "Sumber dana tidak terdeteksi dalam jendela waktu yang dicek.",
        "after_funding": "{d} setelah dana masuk, ", "bought": "dompet membeli {amt} {sym}", "pct": " ({p:.2f}% suplai)",
        "worth": " senilai ≈{usd}", "in_txs": " dalam {n} transaksi", "buy": "Beli {sym}",
        "hold": "Memegang", "hold_text": "Saat ini masih memegang {amt} {sym} ({p:.0f}% dari total pembelian).",
        "sell": "Jual {sym}", "sell_text": "Menjual {amt} {sym} pada {ts}", "recv": ", menerima ≈{usd}",
        "untracked": " (hasil jual tidak terlacak)", "left": "; sisa {amt} {sym}.",
        "head_delta": "{d} dari dana masuk menjadi {sym}", "head_plain": "Pembelian awal {sym}",
    },
    "en": {
        "empty": "No token purchases detected for this wallet.",
        "funding": "Funds in", "funding_text": "The wallet received {amt} {sym} (≈{usd}) from {src} on {ts}.",
        "funding_none": "Funding source not detected within the time window checked.",
        "after_funding": "{d} after the funds arrived, ", "bought": "the wallet bought {amt} {sym}", "pct": " ({p:.2f}% of supply)",
        "worth": " worth ≈{usd}", "in_txs": " in {n} transactions", "buy": "Buy {sym}",
        "hold": "Holding", "hold_text": "Currently still holding {amt} {sym} ({p:.0f}% of total purchases).",
        "sell": "Sell {sym}", "sell_text": "Sold {amt} {sym} on {ts}", "recv": ", receiving ≈{usd}",
        "untracked": " (sale proceeds not tracked)", "left": "; {amt} {sym} remaining.",
        "head_delta": "{d} from funds in to {sym}", "head_plain": "Early purchase of {sym}",
    },
}


def _dec(t):
    return int(t.get("tokenDecimal") or 18)


def build_story(address, chain_id, native_txs, token_txs, native_symbol="ETH", native_usd=3300.0, contract=None,
                total_supply=None, funding_window=86400, lang="id"):
    X = TXT.get(lang, TXT["id"])
    dur = lambda x: fmt.duration(x, lang)
    me = address.lower()
    by_hash_tok, by_hash_native = {}, {}
    for t in token_txs:
        by_hash_tok.setdefault(t["hash"], []).append(t)
    for t in native_txs:
        by_hash_native.setdefault(t["hash"], []).append(t)

    tokens = {}
    for t in token_txs:
        sym = (t.get("tokenSymbol") or "").upper()
        if sym in STABLES or sym in WRAPPED:
            continue
        c = t["contractAddress"].lower()
        d = tokens.setdefault(c, {"contract": c, "symbol": t.get("tokenSymbol", "?"), "name": t.get("tokenName", ""),
                                  "decimals": _dec(t), "buys": [], "sells": []})
        amt = int(t["value"]) / 10 ** _dec(t)
        rec = {"ts": int(t["timeStamp"]), "amount": amt, "hash": t["hash"], "peer": t["from"].lower() if t["to"].lower() == me else t["to"].lower()}
        if t["to"].lower() == me:
            rec["usd"] = _leg_usd(by_hash_tok.get(t["hash"], []), by_hash_native.get(t["hash"], []), me, "out", native_usd)
            d["buys"].append(rec)
        elif t["from"].lower() == me:
            rec["usd"] = _leg_usd(by_hash_tok.get(t["hash"], []), by_hash_native.get(t["hash"], []), me, "in", native_usd)
            d["sells"].append(rec)

    traded = [d for d in tokens.values() if d["buys"]]
    if contract:
        traded = [d for d in traded if d["contract"] == contract.lower()] or traded
    if not traded:
        return {"address": me, "chain_id": chain_id, "empty": True, "steps": [],
                "headline": X["empty"], "other_tokens": []}
    main = max(traded, key=lambda d: sum(b["usd"] or 0 for b in d["buys"]) or sum(b["amount"] for b in d["buys"]))
    for d in tokens.values():
        d["bought"] = sum(b["amount"] for b in d["buys"])
        d["sold"] = sum(s["amount"] for s in d["sells"])
        d["held"] = max(d["bought"] - d["sold"], 0.0)
    sym = main["symbol"]
    buys = sorted(main["buys"], key=lambda b: b["ts"])
    sells = sorted(main["sells"], key=lambda s: s["ts"])
    first_buy = buys[0]
    cost = sum(b["usd"] for b in buys if b["usd"] is not None) or None
    bought, sold, held = main["bought"], main["sold"], main["held"]
    pct_supply = bought / total_supply * 100 if total_supply else None

    funding = trace_funding(me, first_buy["ts"], native_txs, token_txs, funding_window)
    if funding and funding["kind"] == "native":
        funding["usd"] = funding["amount"] * native_usd
        funding["symbol"] = native_symbol
    elif funding:
        funding["usd"] = funding["amount"]

    steps = []
    if funding:
        steps.append({"kind": "funding", "ts": funding["ts"], "from": funding["source"], "to": me,
                      "amount_label": f"{fmt.num(funding['amount'])} {funding['symbol']}", "usd": funding["usd"],
                      "title": X["funding"],
                      "text": X["funding_text"].format(amt=fmt.num(funding["amount"]), sym=funding["symbol"], usd=fmt.usd(funding["usd"]),
                                                       src=fmt.short_addr(funding["source"]), ts=fmt.ts_id(funding["ts"]))})
    else:
        steps.append({"kind": "funding", "ts": None, "from": None, "to": me, "amount_label": "?", "usd": None,
                      "title": X["funding"], "text": X["funding_none"]})
    delta = first_buy["ts"] - funding["ts"] if funding else None
    buy_txt = (X["after_funding"].format(d=dur(delta)) if delta is not None else "") + \
              X["bought"].format(amt=fmt.num(bought), sym=sym) + (X["pct"].format(p=pct_supply) if pct_supply else "") + \
              (X["worth"].format(usd=fmt.usd(cost)) if cost else "") + (X["in_txs"].format(n=len(buys)) if len(buys) > 1 else "") + "."
    steps.append({"kind": "buy", "ts": first_buy["ts"], "from": me, "to": first_buy["peer"],
                  "amount_label": f"{fmt.num(bought)} {sym}", "usd": cost, "title": X["buy"].format(sym=sym), "text": buy_txt,
                  "delta_secs": delta})
    steps.append({"kind": "hold", "ts": buys[-1]["ts"], "from": me, "to": me,
                  "amount_label": f"{fmt.num(held)} {sym}", "usd": None, "title": X["hold"],
                  "text": X["hold_text"].format(amt=fmt.num(held), sym=sym, p=(held / bought * 100) if bought else 0)})
    remaining = bought
    for s in sells:
        remaining -= s["amount"]
        steps.append({"kind": "sell", "ts": s["ts"], "from": me, "to": s["peer"],
                      "amount_label": f"{fmt.num(s['amount'])} {sym}", "usd": s["usd"], "title": X["sell"].format(sym=sym),
                      "text": X["sell_text"].format(amt=fmt.num(s["amount"]), sym=sym, ts=fmt.ts_id(s["ts"]))
                              + (X["recv"].format(usd=fmt.usd(s["usd"])) if s["usd"] else X["untracked"])
                              + X["left"].format(amt=fmt.num(max(remaining, 0)), sym=sym)})
    steps.sort(key=lambda s: (s["ts"] is None, s["ts"] or 0))
    steps = [s for s in steps if s["kind"] != "hold"] + [s for s in steps if s["kind"] == "hold"]

    proceeds = sum(s["usd"] for s in sells if s["usd"] is not None) or None
    pnl = None
    if cost and proceeds and bought:
        realized = proceeds - cost * (sold / bought)
        pnl = {"realized_usd": realized, "proceeds_usd": proceeds, "cost_usd": cost, "sold_pct": sold / bought * 100}
    headline = (X["head_delta"].format(d=dur(delta), sym=sym) if delta is not None
                else X["head_plain"].format(sym=sym))
    return {"address": me, "chain_id": chain_id, "empty": False, "headline": headline,
            "big_ts": funding["ts"] if funding else first_buy["ts"], "big_ts_label": fmt.ts_id(funding["ts"] if funding else first_buy["ts"]),
            "token": {"contract": main["contract"], "symbol": sym, "name": main["name"], "bought": bought,
                      "sold": sold, "held": held, "pct_supply": pct_supply, "cost_usd": cost},
            "funding": funding, "steps": steps, "pnl": pnl,
            "other_tokens": [{"symbol": d["symbol"], "contract": d["contract"], "bought": d["bought"], "sold": d["sold"]}
                             for d in tokens.values() if d is not main and d["buys"]]}


def _leg_usd(tok_legs, native_legs, me, direction, native_usd):
    """Nilai USD sisi lawan transaksi: stablecoin/WETH pada hash yang sama, atau ETH native dari txlist.
    direction 'out' = dompet membayar (beli), 'in' = dompet menerima (jual)."""
    usd, found = 0.0, False
    for t in tok_legs:
        sym = (t.get("tokenSymbol") or "").upper()
        amt = int(t["value"]) / 10 ** _dec(t)
        mine = t["from"].lower() == me if direction == "out" else t["to"].lower() == me
        if not mine:
            continue
        if sym in STABLES:
            usd += amt
            found = True
        elif sym in WRAPPED:
            usd += amt * native_usd
            found = True
    if direction == "out":
        for n in native_legs:
            if n["from"].lower() == me and int(n.get("value", 0)) > 0:
                usd += int(n["value"]) / 1e18 * native_usd
                found = True
    return usd if found else None
