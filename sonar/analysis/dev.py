"""Pelacakan dev token dan KLASTER wallet terkait dev (solusi untuk dev yang memecah dana ke banyak wallet).

Ide: jangan hanya memantau satu alamat deployer. Telusuri grafik transfer token dari deployer secara bertahap:
  - penerima token dari anggota klaster (>= min_link_pct suplai) ikut menjadi anggota klaster (hop +1, +2, ...);
  - penerima mint selain deployer ikut menjadi akar klaster;
  - wallet pembeli awal yang DIDANAI anggota klaster ikut masuk (rel "funded" = kemungkinan orang dalam);
  - penerima yang berupa kontrak (pool/router, lewat eth_getCode) atau yang terlihat seperti hub (menerima dari >=3 pengirim
    berbeda) dianggap pool, bukan wallet dev: transfer ke sana dihitung sebagai JUAL di DEX.
Klaster ikut tumbuh saat dev memecah lagi, karena keadaan disimpan dan diperbarui tiap putaran pemantauan.

Keterbatasan (jujur): hanya EVM/Etherscan; transfer yang melewati kontrak perantara (mixer, bridge, factory) memutus jejak;
saldo awal dihitung dari transfer yang terambil (maks. beberapa ribu), jadi bisa kurang akurat untuk token yang sangat ramai;
CEX tak bisa dibedakan dari wallet baru tanpa label. Skor risiko adalah heuristik, bukan jaminan atau saran finansial.
"""
from .early_buyers import DEAD, ZERO

SELL_KINDS = ("sell_dex",)
OUT_KINDS = ("sell_dex", "moved_out")


def _clip(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def new_state(deployer, contract, supply, decimals):
    return {"deployer": deployer.lower(), "contract": contract.lower(), "supply": float(supply or 0), "decimals": int(decimals),
            "wallets": {deployer.lower(): {"hop": 0, "rel": "deployer", "held": 0.0, "recv": 0.0, "out": 0.0, "first_ts": None}},
            "pools": {}, "exits": [], "ccache": {}, "last_ts": 0, "last_keys": [], "approx": False, "gap": False}


def _key(t):
    return f"{t.get('hash')}:{t['from'].lower()}:{t['to'].lower()}:{t['value']}"


def _sorted(rows):
    return sorted(rows, key=lambda t: (int(t["timeStamp"]), int(t.get("blockNumber", 0) or 0), int(t.get("transactionIndex", 0) or 0)))


def balances(rows, decimals):
    scale = 10 ** int(decimals)
    bal = {}
    for t in rows:
        v = int(t["value"]) / scale
        f, r = t["from"].lower(), t["to"].lower()
        if f != ZERO:
            bal[f] = bal.get(f, 0.0) - v
        bal[r] = bal.get(r, 0.0) + v
    return bal


def _is_contract(state, addr, fn, limit, budget):
    c = state["ccache"]
    if addr in c:
        return c[addr]
    if fn is None or budget["n"] >= limit:
        return None
    budget["n"] += 1
    try:
        v = bool(fn(addr))
    except Exception:  # noqa: BLE001 - gagal cek kode: anggap tidak diketahui
        return None
    c[addr] = v
    return v


def process(state, transfers, cfg, is_contract=None):
    """Terapkan transfer (urutan waktu) ke `state`. Mengembalikan daftar kejadian penting BARU:
    {ts, kind: lp_add|sell_dex|moved_out|split|pool_in, from, to, amount, pct, hash}."""
    scale = 10 ** state["decimals"]
    supply = state["supply"] or 1.0
    W, pools, contract = state["wallets"], state["pools"], state["contract"]
    min_link = float(cfg.get("min_link_pct", 0.05))
    max_w = int(cfg.get("max_wallets", 40))
    limit = int(cfg.get("max_contract_checks", 30))
    budget = {"n": 0}  # batas panggilan eth_getCode per putaran (hemat kuota API)
    seen = set(state["last_keys"])
    rows = _sorted(transfers)
    recv_from = {}
    for t in rows:  # petunjuk hub: penerima dari >= 3 pengirim berbeda (pool menerima dari banyak penjual)
        recv_from.setdefault(t["to"].lower(), set()).add(t["from"].lower())
    new = []
    for t in rows:
        ts = int(t["timeStamp"])
        k = _key(t)
        if ts < state["last_ts"] or (ts == state["last_ts"] and k in seen):
            continue
        if ts > state["last_ts"]:
            state["last_ts"], state["last_keys"], seen = ts, [], set()
        state["last_keys"].append(k)
        seen.add(k)
        f, r, amt = t["from"].lower(), t["to"].lower(), int(t["value"]) / scale
        if r == contract or amt <= 0:
            continue
        pct = amt / supply * 100
        if f in W:
            w = W[f]
            if r in W:  # pindah internal antar wallet dev
                w["held"] -= amt
                W[r]["held"] += amt
                W[r]["recv"] += amt
                continue
            w["held"] -= amt
            if r in (ZERO, DEAD):
                continue  # burn: bukan jual
            kind = "sell_dex" if r in pools else None
            if kind is None:
                c = _is_contract(state, r, is_contract, limit, budget)
                hub = len(recv_from.get(r, ())) >= 3
                if c is True or (c is None and hub):
                    pools[r] = {"first_ts": ts}
                    # pool baru yang dituju akar klaster (deployer) = penambahan likuiditas awal, bukan jual
                    kind = "lp_add" if w["hop"] == 0 else "sell_dex"
                elif pct >= min_link and len(W) < max_w:
                    W[r] = {"hop": w["hop"] + 1, "rel": "token_recv", "held": amt, "recv": amt, "out": 0.0, "first_ts": ts}
                    kind = "split"
                else:
                    kind = "moved_out"
            if kind in OUT_KINDS:
                w["out"] += amt
            ev = {"ts": ts, "kind": kind, "from": f, "to": r, "amount": amt, "pct": pct, "hash": t.get("hash")}
            state["exits"].append(ev)
            new.append(ev)
        elif r in W:  # masuk dari luar klaster (mint, atau dev membeli kembali)
            W[r]["held"] += amt
            W[r]["recv"] += amt
            if f in pools and pct >= float(cfg.get("min_exit_pct", 0.5)):  # dev menarik token dari pool
                ev = {"ts": ts, "kind": "pool_in", "from": f, "to": r, "amount": amt, "pct": pct, "hash": t.get("hash")}
                state["exits"].append(ev)
                new.append(ev)
        elif f == ZERO and pct >= min_link and len(W) < max_w:
            # mint ke alamat selain deployer: ikut jadi akar klaster bila bukan kontrak (peluncur/pool)
            if _is_contract(state, r, is_contract, limit, budget) is not True:
                W[r] = {"hop": 0, "rel": "mint_recv", "held": amt, "recv": amt, "out": 0.0, "first_ts": ts}
    state["exits"] = state["exits"][-200:]
    return new


def add_funded(state, funded, bal, cfg):
    """Wallet (mis. pembeli awal) yang didanai anggota klaster ikut masuk sebagai 'funded'. Mengembalikan jumlah yang ditambah."""
    W, max_w, n = state["wallets"], int(cfg.get("max_wallets", 40)), 0
    for w, src in funded.items():
        w, src = w.lower(), (src or "").lower()
        if src in W and w not in W and w not in state["pools"] and len(W) < max_w:
            h = max(bal.get(w, 0.0), 0.0)
            W[w] = {"hop": W[src]["hop"] + 1, "rel": "funded", "held": h, "recv": h, "out": 0.0, "first_ts": None}
            n += 1
    return n


def summarize(state):
    supply = state["supply"] or 1.0
    W = state["wallets"]
    held = sum(max(w["held"], 0.0) for w in W.values())
    sold = sum(e["amount"] for e in state["exits"] if e["kind"] == "sell_dex")
    moved = sum(e["amount"] for e in state["exits"] if e["kind"] == "moved_out")
    lp = sum(e["amount"] for e in state["exits"] if e["kind"] == "lp_add")
    pulled = sum(e["amount"] for e in state["exits"] if e["kind"] == "pool_in")
    total = held + sold + moved
    n_linked = len(W) - 1
    alloc = total / supply * 100
    out_ratio = (sold + moved) / total if total else 0.0
    insiders = sum(1 for w in W.values() if w["rel"] == "funded")
    risk = round(100 * (0.40 * _clip(alloc / 30) + 0.30 * _clip(out_ratio) + 0.15 * _clip(n_linked / 10) + 0.15 * _clip(insiders / 3)))
    outs = [e["ts"] for e in state["exits"] if e["kind"] in OUT_KINDS]
    return {"deployer": state["deployer"], "n_wallets": len(W), "n_linked": n_linked, "n_pools": len(state["pools"]),
            "held_pct": held / supply * 100, "sold_pct": sold / supply * 100, "moved_pct": moved / supply * 100,
            "alloc_pct": alloc, "lp_pct": lp / supply * 100, "pulled_pct": pulled / supply * 100, "out_ratio": out_ratio, "insiders": insiders, "first_exit_ts": min(outs) if outs else None,
            "last_exit_ts": max(outs) if outs else None, "risk": risk, "level": "high" if risk >= 50 else "medium" if risk >= 25 else "low",
            "approx": state["approx"], "gap": state["gap"]}


def wallet_rows(state):
    supply = state["supply"] or 1.0
    rows = [{"address": a, "hop": w["hop"], "rel": w["rel"], "held": max(w["held"], 0.0), "held_pct": max(w["held"], 0.0) / supply * 100,
             "out": w["out"], "out_pct": w["out"] / supply * 100} for a, w in state["wallets"].items()]
    rows.sort(key=lambda r: (-r["held_pct"], r["hop"]))
    return rows
