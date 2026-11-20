"""Seed DB dari fixture (tanpa jaringan) lewat jalur kode yang sama dengan produksi."""
import random
import time

from . import services as svc
from .fixtures import FixtureTransport, load
from .workers.dev import refresh_token_dev
from .workers.github import process_github, process_mm
from .workers.hl_listing import process_hl_listings
from .workers.memes import process_memes
from .workers.solana import add_sol_token, process_sol_tokens, process_sol_wallets, refresh_creators
from .fixtures import SOL_CREATOR, SOL_MINT, SOL_SAFE, SOL_WALLET, b58, sol_add_swap
from .analysis.backtest import process_outcomes
from .analysis.quality import refresh_quality
from .workers.hl import apply_leaderboard, poll_wallets
from .workers.tokens import process_tokens

CHAIN = 8453


def seed(app):
    tr = app.transport
    assert isinstance(tr, FixtureTransport)
    meta, now = load("meta.json"), time.time()
    cfg, db = app.cfg, app.db
    cfg.update({"etherscan": {"api_key": "DEMO", "chain_ids": [CHAIN]},
                "github": {"lookback_days": 36500},
                "mm_wallets": [{"address": meta["MM"], "label": "MM contoh #1"}]}, save=False)
    # 1) Hyperliquid: leaderboard -> 5 fase polling -> event hasil diff
    apply_leaderboard(app, app.hyperliquid().leaderboard())
    for phase in range(5):
        tr.phase = phase
        poll_wallets(app, now=now - (5 - phase) * 3.2 * 3600)
    # riwayat akun 7 hari untuk sparkline (random walk deterministik berakhir di nilai fase-0)
    rnd = random.Random(11)
    for w in db.watched_wallets():
        end = w["account_value"] or 1e6
        v, pts = end, []
        for i in range(120):
            ts = now - 20 * 3600 - i * 4400
            pts.append((w["address"], ts, v, 0, 0))
            v *= 1 + rnd.uniform(-0.018, 0.017)
        for p in pts:
            db.exec("INSERT INTO snapshots(address,ts,account_value,total_ntl,n_pos) VALUES(?,?,?,?,?)", p)
    labels = {"Si Paus BTC": "Paus BTC", "hype maxi": "Pejuang HYPE"}
    for w in db.watched_wallets():
        if w["display_name"] in labels:
            db.set_label(w["address"], labels[w["display_name"]])
    db.kv_set("mids", {"ETH": 3251.2, "BNB": 655.1, "BTC": 94500.5})
    # skor kualitas dari fill sintetis + riwayat hasil event sintetis (khusus demo, condong ke paus berskor tinggi)
    cfg.update({"hyperliquid": {"quality_batch": 100}}, save=False)
    refresh_quality(app, now)
    qm, rnd2 = db.quality_map(), random.Random(5)
    for w in db.watched_wallets():
        q = qm.get(w["address"]) or {}
        edge = ((q.get("score") or 40) - 50) / 100.0
        for k in range(rnd2.randint(3, 8)):
            ts = now - rnd2.uniform(2, 20) * 86400
            side = rnd2.choice(["LONG", "SHORT"])
            r1, r24, r7 = (rnd2.gauss(edge * m, 1.2 * m) for m in (0.8, 2.5, 6.0))
            db.exec("""INSERT INTO event_outcomes(event_id,address,coin,side,type,ts,base_px,p_1h,p_24h,p_7d,r_1h,r_24h,r_7d,done)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,7)""",
                    (-(len(db.q("SELECT 1 FROM event_outcomes")) + 1), w["address"], rnd2.choice(["BTC", "ETH", "SOL", "HYPE"]),
                     side, rnd2.choice(["OPEN", "INCREASE", "FLIP"]), ts, 100.0, 100.0, 100.0, 100.0, r1, r24, r7))
    app.mids = {"BTC": 94500.5, "ETH": 3251.2}
    # 2) sinyal GitHub + wallet MM (baseline dulu, lalu token baru muncul)
    process_github(app)
    tr.mm_full = False
    process_mm(app)
    tr.mm_full = True
    process_mm(app)
    # 3) pembeli awal KCNG (Base) + cache Bedah
    svc.add_token(app, CHAIN, meta["KCNG"])
    dm = load("dev_meta.json")  # token fiktif RUGX: dev memecah wallet, menjual, memindahkan
    svc.add_token(app, CHAIN, dm["TOKEN"])
    process_tokens(app)
    row = load(f"es_tokentx_contract_{dm['TOKEN'][2:10]}.json")["result"][0]
    tr.extra_transfers[dm["TOKEN"]] = [
        {**row, "hash": "0xdemo-dev-sell", "timeStamp": str(int(now) - 900), "blockNumber": "32000001", "from": dm["A"][3],
         "to": dm["POOL"], "value": str(int(10 ** 9 * 10 ** 18 * 8 / 100))},
        {**row, "hash": "0xdemo-dev-split", "timeStamp": str(int(now) - 600), "blockNumber": "32000002", "from": dm["A1B"],
         "to": "0x" + "9" * 40, "value": str(int(10 ** 9 * 10 ** 18 * 3 / 100))}]
    refresh_token_dev(app, db.one("SELECT * FROM tokens WHERE contract=?", (dm["TOKEN"],)), now=now - 300)
    db.exec("INSERT OR IGNORE INTO dev_watch(address,label,added_at) VALUES(?,?,?)", (dm["DEPLOYER"], "Dev contoh (fixture)", now))
    # listing Hyperliquid: baseline lalu ada perp/token spot baru + delisting; radar meme (tanpa pindai otomatis)
    tr.hl_listing_phase = 0
    process_hl_listings(app)
    tr.hl_listing_phase = 1
    process_hl_listings(app)
    cfg.update({"memes": {"auto_scan": False}}, save=False)
    process_memes(app, now=now - 120)
    # Solana: pindai token contoh (mint berisiko & aman), pantau wallet pintar contoh, lalu pembuat menjual
    db.kv_set("mids", {"ETH": 3251.2, "BNB": 655.1, "BTC": 94500.5, "SOL": 150.0})
    add_sol_token(app, SOL_MINT)
    add_sol_token(app, SOL_SAFE)
    process_sol_tokens(app, now=now - 90)
    db.exec("INSERT OR IGNORE INTO sol_watch(address,label,added_at) VALUES(?,?,?)", (SOL_WALLET, "Wallet pintar contoh (fixture)", now))
    process_sol_wallets(app, now=now - 200)
    sol_add_swap(tr.sol, SOL_WALLET, b58("demo-buy", 64), SOL_MINT, 5000.0, -4.0, ts=int(now) - 600)
    sol_add_swap(tr.sol, SOL_WALLET, b58("demo-sell", 64), SOL_SAFE, -1500.0, 2.5, ts=int(now) - 300)
    process_sol_wallets(app, now=now - 100)
    tr.sol["balances"][(SOL_CREATOR, SOL_MINT)] = 2.0e7
    refresh_creators(app, now=now - 20)
    svc.bedah(app, meta["BUY"][0], CHAIN)
    app.db.kv_set("demo_seeded", True)
    return meta
