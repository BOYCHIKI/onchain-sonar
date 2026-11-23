"""Radar meme EVM: pantau pool baru (GeckoTerminal) di BNB/Base/dll, simpan metrik + tanda risiko, keluarkan sinyal untuk yang
likuid dan ramai, dan otomatis memindai (pembeli awal + klaster dev) token terbaik. Semua data publik; sebagian besar meme coin
berakhir rug, jadi tanda risiko adalah filter, BUKAN sinyal beli, dan bukan saran finansial."""
import logging
import time

from ..analysis import outcomes, spikes
from ..clients.geckoterminal import NETWORKS
from .base import Worker
from .dev import retry_autotokens
from .github import emit_signal
from .solana import add_sol_token

log = logging.getLogger("sonar.memes")
DEXS_SLUG = {"solana": "solana", "eth": "ethereum", "bsc": "bsc", "base": "base", "arbitrum": "arbitrum", "optimism": "optimism",
             "polygon_pos": "polygon", "avax": "avalanche"}


def risk_flags(r, now=None, dev_level=None):
    """Kode tanda risiko dari data pool (tanpa panggilan API tambahan)."""
    now = now or time.time()
    f = []
    if r["liquidity"] < 10000:
        f.append("thin_liq")
    if r["liquidity"] > 0 and r["fdv"] / r["liquidity"] > 200:
        f.append("fdv_high")
    if r["liquidity"] >= 500000 and r["buys_h1"] + r["sells_h1"] < 30 and r.get("vol24", 0) < 0.01 * r["liquidity"]:
        f.append("fake_liq")  # likuiditas jutaan dolar tapi nyaris tanpa aktivitas: biasanya reserve palsu / token spam
    if r["buys_h1"] >= 10 and r["sells_h1"] == 0:
        f.append("no_sells")  # banyak pembeli, nol penjual: petunjuk kuat honeypot (tak bisa dijual)
    if r.get("created_ts") and now - r["created_ts"] < 600:
        f.append("very_new")
    if dev_level == "high":
        f.append("dev_high")
    return f


def process_memes(app, now=None):
    now = now or time.time()
    cfg, db, gt = app.cfg.get("memes"), app.db, app.geckoterminal()
    nets = [n for n in cfg.get("networks", []) if n in NETWORKS]
    min_liq = float(cfg.get("min_liquidity_usd", 3000))
    new = fails = 0
    touched = []
    for net in nets:
        try:
            pools = gt.new_pools(net)
        except Exception as e:  # satu jaringan gagal tidak menghentikan yang lain
            fails += 1
            log.info("new_pools %s gagal: %s", net, e)
            continue
        best = {}
        for p in pools:
            if p["chain_id"] and (p["token"] not in best or p["liquidity"] > best[p["token"]]["liquidity"]):
                best[p["token"]] = p
        for p in best.values():
            if p["liquidity"] < min_liq:
                continue
            if not db.one("SELECT 1 AS x FROM meme_pools WHERE chain_id=? AND token=?", (p["chain_id"], p["token"])):
                new += 1
            db.exec("""INSERT INTO meme_pools(chain_id,token,network,pool,symbol,name,quote,dex,created_ts,first_seen,last_seen,price,fdv,
                       liquidity,vol24,buys_h1,sells_h1,buyers_h1,sellers_h1,chg_h1,image) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(chain_id,token) DO UPDATE SET pool=excluded.pool, last_seen=excluded.last_seen, price=excluded.price,
                       fdv=excluded.fdv, liquidity=excluded.liquidity, vol24=excluded.vol24, buys_h1=excluded.buys_h1,
                       sells_h1=excluded.sells_h1, buyers_h1=excluded.buyers_h1, sellers_h1=excluded.sellers_h1, chg_h1=excluded.chg_h1,
                       image=COALESCE(excluded.image, meme_pools.image)""",
                    (p["chain_id"], p["token"], net, p["pool"], p["symbol"], p["name"], p["quote"], p["dex"], p["created_ts"], now, now,
                     p["price"], p["fdv"], p["liquidity"], p["vol24"], p["buys_h1"], p["sells_h1"], p["buyers_h1"], p["sellers_h1"],
                     p["chg_h1"], p.get("image")))
            touched.append(p)
    if nets and fails == len(nets):
        raise RuntimeError("semua jaringan GeckoTerminal gagal")
    _signals(app, touched, cfg, now)
    _spikes(app, touched, cfg, now)
    _auto_scan(app, cfg)
    retry_autotokens(app, now)
    db.exec("DELETE FROM meme_pools WHERE first_seen<?", (now - float(cfg.get("keep_days", 7)) * 86400,))
    return new


def _signals(app, touched, cfg, now):
    for p in touched:
        row = app.db.one("SELECT signaled FROM meme_pools WHERE chain_id=? AND token=?", (p["chain_id"], p["token"]))
        trades = p["buys_h1"] + p["sells_h1"]
        if (row and row["signaled"]) or p["liquidity"] < float(cfg.get("signal_min_liquidity_usd", 25000)) \
                or trades < int(cfg.get("signal_min_trades_h1", 30)):
            continue
        flags = risk_flags(p, now)
        slug = DEXS_SLUG.get(p["network"], p["network"])
        sid = emit_signal(app, {
            "source": "meme_new", "ticker": p["symbol"], "name": p["name"], "contract": p["token"], "chain": str(p["chain_id"]),
            "confidence": "rendah" if ({"no_sells", "fdv_high", "fake_liq"} & set(flags)) else "sedang", "ts": int(now),
            "url": f"https://dexscreener.com/{slug}/{p['pool']}",
            "title": f"Meme baru {p['symbol']} ({p['network']}): likuiditas ${p['liquidity']:,.0f}, {p['buys_h1']} beli / "
                     f"{p['sells_h1']} jual dalam 1 jam" + (f" — peringatan: {', '.join(flags)}" if flags else ""),
            "detail": {"pool": p["pool"], "flags": flags, "liquidity": p["liquidity"], "fdv": p["fdv"], "buys": p["buys_h1"], "sells": p["sells_h1"],
                       "network": p["network"], "symbol": p["symbol"]},
            "dedupe_key": f"meme:{p['chain_id']}:{p['token']}"})
        app.db.exec("UPDATE meme_pools SET signaled=1 WHERE chain_id=? AND token=?", (p["chain_id"], p["token"]))
        outcomes.record(app.db, sid, p, flags, "rendah" if ({"no_sells", "fdv_high", "fake_liq"} & set(flags)) else "sedang", int(now))


def _spikes(app, touched, cfg, now):
    """Alarm lonjakan: bandingkan dengan snapshot beberapa menit lalu, lalu simpan snapshot sekarang."""
    hour = int(now // 3600)
    for p in touched:
        flags = risk_flags(p, now)
        spike = spikes.detect(app.db, p, cfg, now, flags)
        if spike:
            slug = DEXS_SLUG.get(p["network"], p["network"])
            conf = "rendah" if ({"fdv_high"} & set(flags)) else "sedang"
            sid = emit_signal(app, {
                "source": "meme_spike", "ticker": p["symbol"], "name": p["name"], "contract": p["token"], "chain": str(p["chain_id"]),
                "confidence": conf, "ts": int(now), "url": f"https://dexscreener.com/{slug}/{p['pool']}",
                "title": f"Lonjakan aktivitas {p['symbol']} ({p['network']}): transaksi 1 jam {spike['before']} → {spike['after']} "
                         f"({spike['ratio']}×) dalam {spike['minutes']} menit, beli {p['buys_h1']} / jual {p['sells_h1']}",
                "detail": {"pool": p["pool"], "flags": flags, "liquidity": p["liquidity"], "fdv": p["fdv"], "buys": p["buys_h1"], "sells": p["sells_h1"],
                           "network": p["network"], "symbol": p["symbol"], "spike": spike},
                "dedupe_key": f"spike:{p['chain_id']}:{p['token']}:{hour}"})
            outcomes.record(app.db, sid, p, flags, conf, int(now), kind="spike")
        spikes.snapshot(app.db, p, now)
    spikes.prune(app.db, now)


def _auto_scan(app, cfg):
    """Pindai otomatis token terbaik: EVM (butuh API key Etherscan) dan Solana (RPC; konfigurasi solana.*)."""
    if cfg.get("auto_scan") and app.cfg.get("etherscan.api_key"):
        rows = app.db.q("""SELECT m.* FROM meme_pools m LEFT JOIN tokens t ON t.chain_id=m.chain_id AND t.contract=m.token
                           WHERE m.chain_id<>101 AND t.id IS NULL AND m.liquidity>=? ORDER BY m.liquidity DESC LIMIT 60""",
                        (float(cfg.get("auto_scan_min_liquidity_usd", 10000)),))
        # jangan buang kuota API untuk pool yang jelas mencurigakan (likuiditas palsu / tak bisa dijual)
        ok = [r for r in rows if not ({"fake_liq", "no_sells"} & set(risk_flags(r)))
              and not app.db.kv_get(f"esunsup:{r['chain_id']}")][: int(cfg.get("auto_scan_max", 3))]
        for r in ok:
            tok = app.db.add_token(r["chain_id"], r["token"])
            app.db.kv_set(f"autotoken:{tok['id']}", True)
    sol = app.cfg.get("solana")
    if cfg.get("auto_scan") and sol.get("auto_scan"):
        rows = app.db.q("""SELECT m.* FROM meme_pools m LEFT JOIN sol_tokens t ON t.mint=m.token
                           WHERE m.chain_id=101 AND t.mint IS NULL AND m.liquidity>=? ORDER BY m.liquidity DESC LIMIT 60""",
                        (float(cfg.get("auto_scan_min_liquidity_usd", 10000)),))
        for r in [r for r in rows if not ({"fake_liq", "no_sells"} & set(risk_flags(r)))][: int(sol.get("auto_scan_max", 2))]:
            add_sol_token(app, r["token"], auto=True)


class MemeWorker(Worker):
    name_id = "meme-radar"

    def interval(self):
        return self.app.cfg.get("memes.poll_seconds", 120)

    def tick(self):
        process_memes(self.app)


class MemeOutcomeWorker(Worker):
    """Mengukur ulang harga sinyal meme pada +1j/+6j/+24j untuk statistik hasil."""
    name_id = "meme-outcome"

    def interval(self):
        return 300

    def tick(self):
        outcomes.process(self.app)
