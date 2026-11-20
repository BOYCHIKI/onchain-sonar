"""Logika tingkat-aplikasi yang dipakai API: ringkasan, detail paus, token, bedah wallet."""
import json
import re
import time

from .analysis.dev import wallet_rows as dev_wallet_rows
from .analysis.wallet_story import build_story

ADDR_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")


def downsample(rows, n=120):
    if len(rows) <= n:
        return rows
    step = len(rows) / n
    return [rows[int(i * step)] for i in range(n - 1)] + [rows[-1]]


def overview(app):
    db = app.db
    now = time.time()
    w = db.one("""SELECT COUNT(*) AS n, COALESCE(SUM(is_bot),0) AS bots, COALESCE(SUM(account_value),0) AS av
                  FROM wallets WHERE watched=1""")
    pos = db.one("""SELECT COUNT(*) AS n, COALESCE(SUM(position_value),0) AS ntl FROM positions p
                    JOIN wallets w ON w.address=p.address WHERE w.watched=1""")
    ev24 = db.one("SELECT COUNT(*) AS n FROM events WHERE kind='HL' AND ts>?", (now - 86400,))["n"]
    sg24 = db.one("SELECT COUNT(*) AS n FROM signals WHERE ts>?", (now - 86400,))["n"]
    return {
        "stats": {"watched": w["n"], "bots": w["bots"], "account_value": w["av"], "open_positions": pos["n"],
                  "open_notional": pos["ntl"], "events_24h": ev24, "signals_24h": sg24},
        "events": db.recent_events(limit=40),
        "consensus": db.consensus(include_bots=False)[:12],
        "workers": [x.status for x in app.workers], "server_time": now,
    }


def whales(app, include_bots=True):
    rows = app.db.q("SELECT * FROM wallets WHERE watched=1 ORDER BY account_value DESC")
    pos = app.db.q("SELECT address, coin, szi, side, position_value FROM positions ORDER BY position_value DESC")
    by = {}
    for p in pos:
        by.setdefault(p["address"], []).append(p)
    out, qm = [], app.db.quality_map()
    from . import labels
    lm = labels.label_map(app.db)
    for r in rows:
        if not include_bots and r["is_bot"]:
            continue
        r["quality"] = qm.get(r["address"])
        r["owner"] = (lm.get(r["address"]) or {}).get("name", "")
        ps = by.get(r["address"], [])
        r["n_positions"] = len(ps)
        r["notional"] = sum(p["position_value"] for p in ps)
        r["top_positions"] = ps[:3]
        out.append(r)
    return out


def whale_detail(app, address):
    address = address.lower()
    w = app.db.one("SELECT * FROM wallets WHERE address=?", (address,))
    if not w:
        return None
    pos = app.db.q("SELECT * FROM positions WHERE address=? ORDER BY position_value DESC", (address,))
    snaps = app.db.q("SELECT ts, account_value FROM snapshots WHERE address=? ORDER BY ts", (address,))
    events = [e for e in app.db.recent_events(limit=200) if e["address"] == address][:30]
    from . import labels
    w["owner"] = labels.name_of(app.db, address)
    return {"wallet": w, "positions": pos, "series": downsample(snaps), "events": events,
            "quality": app.db.quality_map().get(address)}


def memes(app, chain_id=None, limit=100):
    """Radar meme: pool terbaru + tanda risiko + status pemindaian/risiko dev bila token sudah dipindai."""
    from .workers.memes import DEXS_SLUG, risk_flags
    now = time.time()
    rows = app.db.q("""SELECT m.*, t.id AS token_id, t.status AS token_status, d.level AS dev_level, d.risk AS dev_risk
                       FROM meme_pools m LEFT JOIN tokens t ON t.chain_id=m.chain_id AND t.contract=m.token
                       LEFT JOIN token_dev d ON d.token_id=t.id
                       WHERE (? IS NULL OR m.chain_id=?) ORDER BY m.first_seen DESC, m.liquidity DESC LIMIT ?""",
                    (chain_id, chain_id, limit))
    sol = {t["mint"]: t for t in app.db.q("SELECT mint, status, level, risk FROM sol_tokens")}
    for r in rows:
        if r["chain_id"] == 101 and r["token"] in sol:  # Solana: status & risiko dari pemindaian sol_tokens
            t = sol[r["token"]]
            r["token_status"], r["dev_level"], r["dev_risk"] = t["status"], t["level"], t["risk"]
        r["flags"] = risk_flags(r, now, r["dev_level"])
        r["dex_url"] = f"https://dexscreener.com/{DEXS_SLUG.get(r['network'], r['network'])}/{r['pool']}"
    return {"pools": rows, "networks": app.cfg.get("memes.networks")}


SOL_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


def sol_token_detail(app, mint):
    r = app.db.one("SELECT * FROM sol_tokens WHERE mint=?", (mint,))
    if not r:
        return None
    for k, d in (("holders", "[]"), ("flags", "[]"), ("cluster", "[]"), ("bundle", "{}"), ("links", "{}")):
        r[k] = json.loads(r[k] or d)
    r["pool"] = app.db.one("SELECT pool, dex, liquidity, fdv, vol24, buys_h1, sells_h1, created_ts FROM meme_pools WHERE token=?", (mint,))
    return r


def token_detail(app, token_id):
    t = app.db.one("SELECT * FROM tokens WHERE id=?", (token_id,))
    if not t:
        return None
    buyers = app.db.q("SELECT * FROM early_buyers WHERE token_id=? ORDER BY rank", (token_id,))
    dev, state = None, app.db.kv_get(f"devstate:{token_id}")
    row = app.db.one("SELECT * FROM token_dev WHERE token_id=?", (token_id,))
    if row and state:
        dev = {"deployer": row["deployer"], "deploy_tx": row["deploy_tx"], "summary": json.loads(row["summary"] or "{}"),
               "risk": row["risk"], "level": row["level"], "updated_at": row["updated_at"],
               "wallets": dev_wallet_rows(state)[:30], "exits": list(reversed(state["exits"][-30:]))}
    for b in buyers:
        b["funding"] = json.loads(b["funding"]) if b["funding"] else None
        b["dev_rel"] = (state["wallets"].get(b["wallet"]) or {}).get("rel") if state else None
    return {"token": t, "buyers": buyers, "clusters": app.db.kv_get(f"clusters:{token_id}", []), "dev": dev}


def chart(app, network, pool, tf="minute", agg=5, limit=120, now=None):
    """Candle untuk grafik harga (cache 60 dtk agar hemat batas 30 req/menit GeckoTerminal)."""
    from .analysis.intel import CHART_OK, POOL_RE
    from .clients.geckoterminal import NETWORKS
    if network not in NETWORKS or not POOL_RE.match(pool or "") or tf not in CHART_OK or int(agg) not in CHART_OK[tf]:
        raise ValueError("parameter grafik tidak valid")
    limit = max(20, min(int(limit), 300))
    now = now or time.time()
    key = f"ohlcv:{network}:{pool}:{tf}:{int(agg)}:{limit}"
    hit = app.db.kv_get(key)
    if hit and now - hit["ts"] < 60:
        return {"candles": hit["c"], "cached": True}
    from .net import HttpError
    try:
        candles = app.geckoterminal().ohlcv(network, pool, tf, int(agg), limit)
    except HttpError as e:
        if e.status == 429:                           # batas 30 req/menit GeckoTerminal dipakai bersama radar meme
            if hit:
                return {"candles": hit["c"], "cached": True, "stale": True}
            raise RuntimeError("rate_limited") from None
        raise RuntimeError(f"chart_http_{e.status}") from None
    app.db.kv_set(key, {"ts": now, "c": candles})
    return {"candles": candles, "cached": False}


def _cached(app, key, ttl, fn, now=None):
    now = now or time.time()
    c = getattr(app, "_tcache", None)
    if c is None:
        c = app._tcache = {}
    hit = c.get(key)
    if hit and now - hit[0] < ttl:
        return hit[1]
    v = fn()
    c[key] = (now, v)
    return v


def terminal_markets(app):
    from .analysis import terminal as T
    ctxs = _cached(app, "ctxs", 15, app.hyperliquid().asset_ctxs)
    return {"markets": T.overview(app.db, ctxs)}


def terminal_market(app, coin):
    from .analysis import terminal as T
    if not T.valid_coin(coin):
        raise ValueError("koin tidak valid")
    ctxs = _cached(app, "ctxs", 15, app.hyperliquid().asset_ctxs)
    c = ctxs.get(coin)
    if not c:
        raise LookupError("koin tidak ditemukan")
    fh = _cached(app, f"fund:{coin}", 300, lambda: app.hyperliquid().funding_history(coin, int((time.time() - 3 * 86400) * 1000)))
    side = T.whale_sides(app.db).get(coin, {"long_usd": 0.0, "short_usd": 0.0, "n_long": 0, "n_short": 0})
    chg = (c["mark"] / c["prev"] - 1) * 100 if c["prev"] else 0.0
    return {"coin": coin, "mark": c["mark"], "oracle": c["oracle"], "chg24": round(chg, 2), "funding": c["funding"], "apr": round(c["funding"] * 24 * 365 * 100, 1),
            "premium": c["premium"], "oi": c["oi"], "oi_usd": c["oi"] * c["mark"], "vol24": c["vol24"], "funding_history": fh, "oi_history": T.oi_series(app.db, coin),
            "liq": T.liq_map(app.db, coin, c["mark"]), "whales": side}


def terminal_candles(app, coin, interval="15m", limit=300):
    from .analysis import terminal as T
    if not T.valid_coin(coin):
        raise ValueError("koin tidak valid")
    return {"candles": _cached(app, f"cd:{coin}:{interval}:{limit}", 10, lambda: app.hyperliquid().candles(coin, interval, limit))}


def add_token(app, chain_id, contract):
    if not ADDR_RE.match(contract or ""):
        raise ValueError("Alamat kontrak tidak valid (harus 0x + 40 heksadesimal)")
    chain_id = int(chain_id)
    t = app.db.add_token(chain_id, contract)
    if t["status"] in ("error", "done"):
        app.db.exec("UPDATE tokens SET status='pending' WHERE id=?", (t["id"],))
    return app.db.one("SELECT * FROM tokens WHERE id=?", (t["id"],))


def wallet_activity(app, address, chain_id, max_age=600):
    """Ambil (dengan cache SQLite) txlist + tokentx sebuah wallet."""
    now = time.time()
    got = {}
    for kind in ("txlist", "tokentx"):
        c = app.db.one("SELECT payload, fetched_at FROM wallet_cache WHERE address=? AND chain_id=? AND kind=?",
                       (address, chain_id, kind))
        if c and now - c["fetched_at"] < max_age:
            got[kind] = json.loads(c["payload"])
    if len(got) < 2:
        es = app.etherscan()
        got = {"txlist": es.tx_list(chain_id, address, offset=200, sort="asc"),
               "tokentx": es.token_transfers(chain_id, address=address, offset=500, sort="asc")}
        for kind, rows in got.items():
            app.db.exec("INSERT OR REPLACE INTO wallet_cache VALUES(?,?,?,?,?)",
                        (address, chain_id, kind, json.dumps(rows), now))
    return got["txlist"], got["tokentx"]


def bedah(app, address, chain_id, contract=None, lang="id"):
    if not ADDR_RE.match(address or ""):
        raise ValueError("Alamat wallet tidak valid")
    address = address.lower()
    chain_id = int(chain_id)
    native, toks = wallet_activity(app, address, chain_id)
    price, sym = app.native_price(chain_id)
    supply = None
    if contract:
        t = app.db.one("SELECT total_supply FROM tokens WHERE chain_id=? AND contract=?", (chain_id, contract.lower()))
        supply = float(t["total_supply"]) if t and t["total_supply"] else None
    story = build_story(address, chain_id, native, toks, sym, price, contract, supply,
                        app.cfg.get("early_buyers.funding_window_seconds"), lang)
    if not story.get("empty") and not supply:
        t = app.db.one("SELECT total_supply FROM tokens WHERE chain_id=? AND contract=?",
                       (chain_id, story["token"]["contract"]))
        if t and t["total_supply"]:
            story = build_story(address, chain_id, native, toks, sym, price, story["token"]["contract"],
                                float(t["total_supply"]), app.cfg.get("early_buyers.funding_window_seconds"), lang)
    story["native_symbol"], story["native_usd"] = sym, price
    story["hl"] = whale_detail(app, address)
    return story
