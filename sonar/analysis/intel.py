"""Intel: indeks panas pasar + "case file" token (bukti, graf relasi, linimasa) bergaya threat intelligence.

Semua berasal dari data yang SUDAH dikumpulkan Sonar (pool meme GeckoTerminal, pemindaian token, bundle/klaster dev, event). Tidak ada
data baru dan tidak ada kesimpulan di luar bukti: setiap indikator menyebut angka dan wallet yang mendasarinya.
Batasan jujur: ini heuristik. Skor tinggi = pola yang sering muncul pada peluncuran bermasalah, bukan bukti niat jahat dan bukan
saran finansial. Wallet "terhubung" hanya bila ada bukti on-chain (slot yang sama, pendana yang sama, pembuat yang sama)."""
import html
import json
import re
import time

from . import devrep, snipers

SEV_ORDER = {"crit": 0, "warn": 1, "info": 2, "ok": 3}
HEAT_LABELS = [(30, "cold"), (50, "cool"), (70, "warm"), (101, "hot")]


def _clip(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


# ---------------------------------------------------------------- indeks panas
def heat_index(db, now=None):
    """0-100 dari aktivitas peluncuran, tekanan beli, kualitas likuiditas, dan porsi token berisiko tinggi. Dihitung dari meme_pools."""
    now = now or time.time()
    n1 = db.one("SELECT COUNT(*) AS n FROM meme_pools WHERE first_seen>?", (now - 3600,))["n"]
    n24 = db.one("SELECT COUNT(*) AS n FROM meme_pools WHERE first_seen>?", (now - 86400,))["n"]
    avg_h = n24 / 24.0
    activity = _clip(n1 / (2 * avg_h)) if avg_h > 0 else 0.0                 # 2x rata-rata per jam = penuh
    act = db.q("SELECT buys_h1, sells_h1, liquidity FROM meme_pools WHERE last_seen>?", (now - 3600,))
    buys, sells = sum(r["buys_h1"] or 0 for r in act), sum(r["sells_h1"] or 0 for r in act)
    ratio = buys / (buys + sells) if buys + sells else 0.5
    pressure = _clip((ratio - 0.40) / 0.25)                                    # 40% beli = 0, 65% beli = penuh
    deep = sum(1 for r in act if (r["liquidity"] or 0) >= 25000)
    quality = _clip((deep / len(act)) * 3) if act else 0.0                    # 1/3 pool berlikuiditas >= $25K = penuh
    scanned = db.q("SELECT risk FROM sol_tokens WHERE status='done' AND last_scan>?", (now - 6 * 3600,))
    danger = (sum(1 for r in scanned if (r["risk"] or 0) >= 50) / len(scanned)) if scanned else 0.0
    score = round(100 * (0.35 * activity + 0.30 * pressure + 0.20 * quality + 0.15 * (1 - danger)))
    label = next(name for lim, name in HEAT_LABELS if score < lim)
    return {"score": score, "label": label, "ts": now,
            "components": {"activity": round(activity, 2), "pressure": round(pressure, 2), "quality": round(quality, 2), "danger": round(danger, 2)},
            "raw": {"new_1h": n1, "avg_new_per_h": round(avg_h, 1), "buys": buys, "sells": sells, "active_pools": len(act),
                    "deep_pools": deep, "scanned_6h": len(scanned)}}


def record_heat(db, now=None, min_gap=3000):
    """Simpan satu titik riwayat per ~jam (maks 7 hari). Mengembalikan riwayat [[ts, skor], ...]."""
    now = now or time.time()
    hist = db.kv_get("heat_hist", [])
    if not hist or now - hist[-1][0] >= min_gap:
        hist.append([int(now), heat_index(db, now)["score"]])
        hist = hist[-168:]
        db.kv_set("heat_hist", hist)
    return hist


# ---------------------------------------------------------------- case file
def _ind(out, id_, sev, label, detail, evidence=None):
    out.append({"id": id_, "severity": sev, "label": label, "detail": detail, "evidence": evidence or []})


def _short(a):
    return a if len(a or "") <= 12 else a[:5] + "…" + a[-4:]


def _timeline(db, contract, limit=30):
    rows = db.q("SELECT ts, kind, type, coin, title, detail FROM events WHERE detail LIKE ? ORDER BY ts DESC LIMIT ?", (f"%{contract}%", limit))
    out = []
    for r in rows:
        try:
            d = json.loads(r["detail"] or "{}")
        except ValueError:
            d = {}
        out.append({"ts": r["ts"], "kind": r["kind"], "type": r["type"], "coin": r["coin"], "title": r["title"], "detail": d})
    return out


def _graph_add(nodes, edges, nid, **kw):
    if nid not in nodes and len(nodes) < 48:
        nodes[nid] = {"id": nid, **kw}
    return nid in nodes


def case_solana(db, mint, now=None):
    r = db.one("SELECT * FROM sol_tokens WHERE mint=?", (mint,))
    if not r:
        return None
    now = now or time.time()
    for k, d in (("holders", "[]"), ("flags", "[]"), ("cluster", "[]"), ("bundle", "{}"), ("links", "{}")):
        r[k] = json.loads(r[k] or d)
    pool = db.one("SELECT pool, dex, price, fdv, liquidity, vol24, buys_h1, sells_h1, buyers_h1, sellers_h1, chg_h1, created_ts, network "
                  "FROM meme_pools WHERE token=?", (mint,))
    b, links, ind = r["bundle"] or {}, r["links"] or {}, []
    if r["status"] != "done":
        _ind(ind, "scan", "info", "Belum selesai dipindai", f"Status pemindaian: {r['status']}. Bukti di bawah belum lengkap.")
    if r["mint_auth"]:
        _ind(ind, "mint_auth", "crit", "Mint authority masih aktif", "Penerbit masih bisa mencetak token baru dan mengencerkan pemegang.", [r["mint_auth"]])
    elif r["status"] == "done":
        _ind(ind, "mint_auth", "ok", "Mint authority sudah dicabut", "Suplai tidak bisa ditambah oleh penerbit.")
    if r["freeze_auth"]:
        _ind(ind, "freeze_auth", "warn", "Freeze authority aktif", "Penerbit bisa membekukan akun token tertentu.", [r["freeze_auth"]])
    if not r["creator"] and r["status"] == "done":
        _ind(ind, "creator", "info", "Pembuat tidak terdeteksi", "Token terlalu tua atau transaksi pembuatannya di luar jangkauan pemindaian; analisis bundle tidak tersedia.")
    elif r["creator"]:
        held, peak = r["creator_held_pct"], r["creator_peak_pct"] or 0
        if held is not None and peak - held >= 20:
            _ind(ind, "creator_sold", "crit", "Pembuat sudah melepas sebagian besar", f"Memegang {held:.1f}% sekarang vs puncak {peak:.1f}% (turun {peak - held:.1f} poin).", [r["creator"]])
        elif held is not None:
            _ind(ind, "creator_hold", "info", "Kepemilikan pembuat", f"Memegang {held:.1f}% suplai (puncak {peak:.1f}%).", [r["creator"]])
    t10 = r["top10_ex_pool_pct"]
    if t10 is not None:
        sev = "crit" if t10 >= 50 else "warn" if t10 >= 30 else "ok"
        _ind(ind, "concentration", sev, "Konsentrasi pemegang", f"10 pemegang terbesar (di luar pool/kurva yang terdeteksi) memegang {t10:.1f}% suplai.",
             [h["owner"] for h in r["holders"][:5]] if sev != "ok" else [])
    if b.get("n_bundle"):
        bp = b.get("bundle_pct") or 0
        sev = "crit" if bp >= 50 else "warn" if bp >= 20 else "info"
        wal = sorted([w for w in b.get("wallets", []) if w["kind"] == "bundle"], key=lambda w: -w["pct"])
        _ind(ind, "bundle", sev, "Pembelian terbundel saat peluncuran",
             f"{b['n_bundle']} wallet membeli di slot yang sama/berdekatan dengan peluncuran dan memegang {bp:.1f}% suplai"
             + (" (data parsial)" if b.get("partial") else "") + ".", [w["owner"] for w in wal[:8]])
    if b.get("same_slot_n", 0) >= 3:
        _ind(ind, "same_slot", "warn", "Banyak pembeli di slot yang sama", f"{b['same_slot_n']} wallet membeli tepat di slot peluncuran (pola paket transaksi).")
    if b.get("n_snipers"):
        _ind(ind, "snipers", "info", "Sniper", f"{b['n_snipers']} wallet membeli beberapa slot setelah peluncuran, memegang {b.get('sniper_pct', 0):.2f}%.")
    if links.get("linked_to_creator"):
        _ind(ind, "linked_creator", "crit", "Wallet bundle didanai pembuat", "Setidaknya satu wallet bundle menerima dana dari wallet pembuat: kemungkinan satu pelaku.", [r["creator"]])
    elif links.get("linked_groups"):
        fs = list((links.get("funders") or {}).keys())
        _ind(ind, "linked_groups", "warn", "Wallet bundle berbagi pendana", f"{links['linked_groups']} kelompok wallet bundle didanai sumber yang sama (kemungkinan satu pelaku).", fs[:6])
    rep = devrep.reputation(db, r["creator"], mint) if r["creator"] else None
    if rep:
        sev = "crit" if rep["verdict"] == "serial" else "warn" if rep["verdict"] == "warn" else "info"
        _ind(ind, "dev_history", sev, "Riwayat developer",
             f"Pembuat ini membuat {rep['n']} token lain yang dipindai Sonar; {rep['bad']} bermasalah.", [t["mint"] for t in rep["tokens"] if t["bad"]][:6])
    cp, cpk = r["cluster_held_pct"], r["cluster_peak_pct"] or 0
    if cp is not None and cpk - cp >= 20:
        _ind(ind, "cluster_sold", "crit", "Klaster dev sudah menjual", f"Klaster (pembuat + wallet terhubung) memegang {cp:.1f}% vs puncak {cpk:.1f}%.", [w["owner"] for w in r["cluster"][:6]])
    sn = db.kv_get(f"snip:{mint}")
    if sn and not sn.get("none"):
        out, _drop = snipers.exit_decision(sn, sn["cur"])
        _ind(ind, "sniper_state", "crit" if out else "info", "Sniper/bundle",
             f"Wallet sniper/bundle memegang {sn['cur']:.2f}% suplai (puncak {max(sn['peak'], sn['cur']):.2f}%)" + (": mulai keluar." if out else "."),
             [w["owner"] for w in sn["wallets"][:6]])
    if pool:
        liq, fdv = pool["liquidity"] or 0, pool["fdv"] or 0
        if pool["sells_h1"] == 0 and (pool["buys_h1"] or 0) >= 30:
            _ind(ind, "no_sells", "crit", "Tidak ada penjual", f"{pool['buys_h1']} pembelian dan 0 penjualan dalam 1 jam: pola khas honeypot.")
        if liq < 5000:
            _ind(ind, "low_liq", "warn", "Likuiditas tipis", f"Likuiditas pool ${liq:,.0f}: harga mudah bergeser dan sulit keluar.")
        if liq and fdv / liq > 30:
            _ind(ind, "fdv_liq", "warn", "FDV jauh di atas likuiditas", f"FDV ${fdv:,.0f} = {fdv / liq:.0f}x likuiditas: kapitalisasi sulit direalisasikan.")
    held = r["creator_held_pct"] or 0
    pl = pool or {}
    pm = {"scan": [r["status"]], "creator_sold": [round(held, 1), round(r["creator_peak_pct"] or 0, 1), round((r["creator_peak_pct"] or 0) - held, 1)],
          "creator_hold": [round(held, 1), round(r["creator_peak_pct"] or 0, 1)], "concentration": [round(r["top10_ex_pool_pct"] or 0, 1)],
          "bundle": [b.get("n_bundle", 0), round(b.get("bundle_pct") or 0, 1), 1 if b.get("partial") else 0], "same_slot": [b.get("same_slot_n", 0)],
          "snipers": [b.get("n_snipers", 0), round(b.get("sniper_pct") or 0, 2)], "linked_groups": [links.get("linked_groups", 0)],
          "cluster_sold": [round(r["cluster_held_pct"] or 0, 1), round(r["cluster_peak_pct"] or 0, 1)], "dev_history": [rep["n"], rep["bad"]] if rep else [], "sniper_state": [round(sn["cur"], 2), round(max(sn["peak"], sn["cur"]), 2)] if sn and not sn.get("none") else [], "no_sells": [pl.get("buys_h1") or 0],
          "low_liq": [round(pl.get("liquidity") or 0)], "fdv_liq": [round(pl.get("fdv") or 0), round((pl.get("fdv") or 0) / (pl.get("liquidity") or 1))]}
    for i in ind:  # parameter angka agar klien bisa menyusun kalimat dalam bahasa mana pun
        i["p"] = pm.get(i["id"], [])
    ind.sort(key=lambda x: SEV_ORDER[x["severity"]])

    nodes, edges = {}, []
    _graph_add(nodes, edges, "token", type="token", label=r["symbol"] or _short(mint), pct=None)
    creator = r["creator"]
    if creator:
        _graph_add(nodes, edges, creator, type="creator", label="Creator", pct=r["creator_held_pct"])
        edges.append({"source": creator, "target": "token", "kind": "created"})
    for w in sorted(b.get("wallets", []), key=lambda w: -w["pct"])[:16]:
        if _graph_add(nodes, edges, w["owner"], type="sniper" if w["kind"] == "sniper" else "bundle", label=_short(w["owner"]), pct=w["pct"], slot_gap=w.get("gap")):
            edges.append({"source": w["owner"], "target": "token", "kind": "holds"})
            f = w.get("funder")
            if f and (f == creator or _graph_add(nodes, edges, f, type="funder", label=_short(f), pct=None)):
                edges.append({"source": f, "target": w["owner"], "kind": "funded"})
    for i, h in enumerate(r["holders"][:10]):
        if h["owner"] in nodes:
            continue
        probable_pool = i == 0 and h["pct"] >= 30
        if _graph_add(nodes, edges, h["owner"], type="pool" if probable_pool else "holder", label="Pool/kurva (dugaan)" if probable_pool else _short(h["owner"]), pct=h["pct"]):
            edges.append({"source": h["owner"], "target": "token", "kind": "holds"})
    return {"chain": "solana", "contract": mint, "symbol": html.unescape(r["symbol"] or ""), "name": html.unescape(r["name"] or ""), "status": r["status"], "scanned_at": r["last_scan"],
            "verdict": {"score": r["risk"], "level": r["level"] or "unknown"}, "indicators": ind,
            "market": pool, "graph": {"nodes": list(nodes.values()), "edges": edges}, "timeline": _timeline(db, mint),
            "provenance": ["sol_rpc", "geckoterminal", "events"]}


def case_evm(db, chain_id, contract, now=None):
    t = db.one("SELECT * FROM tokens WHERE chain_id=? AND lower(contract)=lower(?)", (int(chain_id), contract))
    if not t:
        return None
    tid = t["id"]
    state = db.kv_get(f"devstate:{tid}")
    row = db.one("SELECT * FROM token_dev WHERE token_id=?", (tid,))
    buyers = db.q("SELECT * FROM early_buyers WHERE token_id=? ORDER BY rank", (tid,))
    clusters = db.kv_get(f"clusters:{tid}", [])
    pool = db.one("SELECT pool, dex, price, fdv, liquidity, vol24, buys_h1, sells_h1, buyers_h1, sellers_h1, chg_h1, created_ts, network "
                  "FROM meme_pools WHERE chain_id=? AND lower(token)=lower(?)", (int(chain_id), contract))
    ind, summ = [], (json.loads(row["summary"] or "{}") if row else {})
    if t["status"] != "done":
        _ind(ind, "scan", "info", "Belum selesai dipindai", f"Status pemindaian: {t['status']}.")
    if summ:
        if summ.get("alloc_pct", 0) >= 15:
            _ind(ind, "dev_alloc", "warn" if summ["alloc_pct"] < 30 else "crit", "Alokasi besar pada klaster dev",
                 f"Deployer + wallet terhubung pernah menguasai {summ['alloc_pct']:.1f}% suplai ({summ.get('n_linked', 0)} wallet terhubung).", [row["deployer"]])
        out = summ.get("sold_pct", 0) + summ.get("moved_pct", 0)
        if out >= 5:
            _ind(ind, "dev_out", "crit" if out >= 20 else "warn", "Klaster dev melepas token",
                 f"{summ.get('sold_pct', 0):.1f}% dijual di DEX dan {summ.get('moved_pct', 0):.1f}% dipindahkan keluar.", [row["deployer"]])
        if summ.get("pulled_pct", 0) > 0:
            _ind(ind, "dev_pool", "crit", "Token dimasukkan ke pool oleh klaster dev", f"{summ['pulled_pct']:.1f}% suplai masuk pool dari klaster dev (indikasi penarikan likuiditas).")
        if summ.get("insiders", 0):
            _ind(ind, "insiders", "warn", "Wallet didanai deployer", f"{summ['insiders']} wallet didanai langsung oleh deployer (kemungkinan satu pelaku).")
        if summ.get("approx") or summ.get("gap"):
            _ind(ind, "approx", "info", "Data dev parsial", "Daftar transfer terpotong atau ada celah: angka klaster dev perkiraan.")
    for c in clusters:
        if len(c.get("wallets", [])) >= 2:
            _ind(ind, "cluster", "warn", f"Pembeli awal satu pendana (klaster {c.get('id')})",
                 f"{len(c['wallets'])} pembeli awal didanai sumber yang sama.", ([c["funder"]] if c.get("funder") else []) + c["wallets"][:5])
            ind[-1]["p"] = [str(c.get("id")), len(c["wallets"])]
    if pool:
        liq = pool["liquidity"] or 0
        if pool["sells_h1"] == 0 and (pool["buys_h1"] or 0) >= 30:
            _ind(ind, "no_sells", "crit", "Tidak ada penjual", f"{pool['buys_h1']} pembelian dan 0 penjualan dalam 1 jam: pola khas honeypot.")
        if liq < 5000:
            _ind(ind, "low_liq", "warn", "Likuiditas tipis", f"Likuiditas pool ${liq:,.0f}.")
    pl = pool or {}
    pm = {"scan": [t["status"]], "dev_alloc": [round(summ.get("alloc_pct", 0), 1), summ.get("n_linked", 0)],
          "dev_out": [round(summ.get("sold_pct", 0), 1), round(summ.get("moved_pct", 0), 1)], "dev_pool": [round(summ.get("pulled_pct", 0), 1)],
          "insiders": [summ.get("insiders", 0)], "no_sells": [pl.get("buys_h1") or 0], "low_liq": [round(pl.get("liquidity") or 0)]}
    for i in ind:
        i["p"] = i.get("p") or pm.get(i["id"], [])
    ind.sort(key=lambda x: SEV_ORDER[x["severity"]])
    nodes, edges = {}, []
    _graph_add(nodes, edges, "token", type="token", label=t["symbol"] or _short(contract), pct=None)
    dep = row["deployer"] if row else None
    if dep:
        _graph_add(nodes, edges, dep, type="creator", label="Deployer", pct=None)
        edges.append({"source": dep, "target": "token", "kind": "created"})
    if state:
        supply = state.get("supply") or 1.0
        for a, w in sorted(state["wallets"].items(), key=lambda kv: -kv[1]["held"])[:14]:
            if a == dep:
                continue
            if _graph_add(nodes, edges, a, type="bundle", label=_short(a), pct=max(w["held"], 0) / supply * 100):
                edges.append({"source": dep or "token", "target": a, "kind": "funded" if w["rel"] == "funded" else "linked"})
    for bu in buyers[:20]:
        a = bu["wallet"]
        if a in nodes:
            continue
        if _graph_add(nodes, edges, a, type="buyer", label=_short(a), pct=bu["pct_supply"]):
            edges.append({"source": a, "target": "token", "kind": "holds"})
            f = (json.loads(bu["funding"]) if bu["funding"] else None) or {}
            src = f.get("source")
            if src and _graph_add(nodes, edges, src, type="funder", label=_short(src), pct=None):
                edges.append({"source": src, "target": a, "kind": "funded"})
    return {"chain": int(chain_id), "contract": contract, "symbol": html.unescape(t["symbol"] or ""), "name": html.unescape(t["name"] or ""), "status": t["status"], "scanned_at": t["last_scan"],
            "verdict": {"score": row["risk"] if row else None, "level": (row["level"] if row else None) or "unknown"}, "indicators": ind,
            "market": pool, "graph": {"nodes": list(nodes.values()), "edges": edges}, "timeline": _timeline(db, contract),
            "provenance": ["etherscan", "geckoterminal", "events"]}


def case(db, chain, contract, now=None):
    chain = str(chain or "").lower()
    if chain in ("solana", "sol", "101"):
        return case_solana(db, contract, now)
    return case_evm(db, int(chain), contract, now) if chain.isdigit() else None


def search(db, q, limit=15):
    """Cari token yang sudah dikenal Sonar (simbol/nama/alamat) untuk kotak pencarian Intel."""
    q = (q or "").strip().lower()
    out = []
    for r in db.q("SELECT mint, symbol, name, risk, level FROM sol_tokens WHERE status='done' ORDER BY last_scan DESC LIMIT 1500"):
        if not q or q in (r["symbol"] or "").lower() or q in (r["name"] or "").lower() or q in r["mint"].lower():
            out.append({"chain": "solana", "contract": r["mint"], "symbol": r["symbol"], "name": r["name"], "risk": r["risk"], "level": r["level"]})
    for r in db.q("SELECT t.chain_id, t.contract, t.symbol, t.name, d.risk, d.level FROM tokens t LEFT JOIN token_dev d ON d.token_id=t.id ORDER BY t.added_at DESC LIMIT 500"):
        if not q or q in (r["symbol"] or "").lower() or q in (r["name"] or "").lower() or q in r["contract"].lower():
            out.append({"chain": str(r["chain_id"]), "contract": r["contract"], "symbol": r["symbol"], "name": r["name"], "risk": r["risk"], "level": r["level"]})
    if not q:  # tanpa kata kunci: tampilkan yang paling berisiko dulu
        out.sort(key=lambda x: -(x["risk"] or 0))
    return out[:limit]


GROUP_CREATOR, GROUP_BUNDLE, GROUP_SNIPER, GROUP_POOL = "creator", "bundle", "sniper", "pool"
MAP_TTL = 6 * 3600


def _groups(row):
    """owner -> kelompok. Prioritas: pembuat > klaster pendana yang sama > bundle > sniper."""
    b, links, g = json.loads(row["bundle"] or "{}"), json.loads(row["links"] or "{}"), {}
    for w in b.get("wallets", []):
        g[w["owner"]] = GROUP_SNIPER if w["kind"] == "sniper" else GROUP_BUNDLE
    for funder, ws in (links.get("funders") or {}).items():
        g[funder] = "f:" + funder
        for o in ws:
            g[o] = "f:" + funder
    if row["creator"]:
        g[row["creator"]] = GROUP_CREATOR
    return g


def full_map(app, mint, refresh=False, now=None):
    """Peta pemegang token Solana. Dasar: graf case file (RPC, ~30 wallet). Bila Birdeye (tier gratis) aktif: ditambah hingga
    map_pages x 100 pemegang per DOMPET (30 CU/halaman, cache 6 jam, tunduk pada anggaran CU bulanan yang sama dengan leaderboard)."""
    from .. import labels
    from ..clients.birdeye import CU_HOLDERS, BirdeyeError
    from ..workers import birdeye as bw
    now = now or time.time()
    db = app.db
    base = case_solana(db, mint, now)
    if base is None:
        return None
    row = db.one("SELECT supply, creator FROM sol_tokens WHERE mint=?", (mint,))
    full = db.one("SELECT bundle, links, creator FROM sol_tokens WHERE mint=?", (mint,))
    groups = _groups(full)
    cfg = app.cfg.get("birdeye")
    ready = bool(cfg.get("enabled") and cfg.get("api_key"))
    out = {"source": "rpc", "ready": ready, "total": None, "cu": 0, "cached_at": None, "budget_hit": False, "error": None}
    key = f"holders_full:{mint}"
    hit = db.kv_get(key)
    rows, total = None, None
    if hit and not refresh and now - hit["ts"] < MAP_TTL:
        rows, total = hit["rows"], hit["total"]
        out.update(source="birdeye", cached_at=hit["ts"])
    elif ready:
        pages, got = max(1, min(int(cfg.get("map_pages", 3)), 5)), []
        for i in range(pages):
            if not bw.can_spend(db, cfg, CU_HOLDERS, now):
                out["budget_hit"] = True
                break
            try:
                r = app.birdeye().holders(mint, 100, i * 100)
            except BirdeyeError as e:
                out["error"] = str(e)
                break
            bw.spend(db, CU_HOLDERS, now)
            out["cu"] += CU_HOLDERS
            got += r["items"]
            total = r["holder"]
            if len(r["items"]) < 100:
                break
        if got:
            rows = got
            db.kv_set(key, {"ts": now, "rows": got, "total": total})
            out.update(source="birdeye", cached_at=now)
    nodes = {n["id"]: dict(n) for n in base["graph"]["nodes"] if n["type"] != "token"}
    edges = [e for e in base["graph"]["edges"] if e["kind"] != "holds" and e["target"] != "token"]
    if rows:
        supply = (row["supply"] or 0) or sum(x["ui_amount"] for x in rows)
        for i, x in enumerate(rows):
            pct = x["ui_amount"] / supply * 100 if supply else None
            n = nodes.get(x["owner"])
            if n:
                n["pct"] = pct
            else:
                nodes[x["owner"]] = {"id": x["owner"], "type": GROUP_POOL if i == 0 and (pct or 0) >= 30 else "holder", "label": _short(x["owner"]), "pct": pct}
            nodes[x["owner"]]["usd"] = x["usd"]
    lm = labels.label_map(db)
    for n in nodes.values():
        n["group"] = groups.get(n["id"]) or (GROUP_POOL if n["type"] == "pool" else None)
        lab = lm.get(n["id"])
        if lab:
            n["label_name"], n["label_kind"] = lab["name"], lab["kind"]
    ids = set(nodes)
    edges = [e for e in edges if e["source"] in ids and e["target"] in ids]
    out.update(total=total, shown=len(nodes), nodes=list(nodes.values()), edges=edges, symbol=base["symbol"])
    return out


CHART_OK = {"minute": {1, 5, 15}, "hour": {1, 4, 12}, "day": {1}}
POOL_RE = re.compile(r"^[A-Za-z0-9]{20,70}$")
