"""Worker dev: (1) pantau klaster wallet dev tiap token yang sudah dipindai, alert saat jual/pindah/pecah wallet;
(2) pantau daftar wallet dev pilihan Anda dan tangkap deploy kontrak baru (otomatis dipindai)."""
import json
import logging
import time

from ..analysis import dev as D
from .base import Worker
from .github import emit_signal

log = logging.getLogger("sonar.dev")
TITLES = {"sell_dex": "Dev/wallet terkait MENJUAL {pct:.2f}% suplai {sym} ke pool",
          "moved_out": "Dev/wallet terkait MEMINDAHKAN {pct:.2f}% suplai {sym} keluar klaster",
          "split": "Dev MEMECAH {pct:.2f}% suplai {sym} ke wallet baru ({n} wallet)",
          "pool_in": "Dev/wallet terkait MENARIK {pct:.2f}% suplai {sym} dari pool (tarik likuiditas atau beli kembali)"}
ETYPE = {"sell_dex": "DEV_SELL", "moved_out": "DEV_MOVE", "split": "DEV_SPLIT", "pool_in": "DEV_LP"}


def _save(app, tok, state, deployer, tx, now):
    s = D.summarize(state)
    app.db.kv_set(f"devstate:{tok['id']}", state)
    try:
        from .. import labels
        labels.derive_cluster(app.db, list(state.get("wallets", {})), tok.get("symbol"), deployer)
    except Exception as e:  # noqa: BLE001 - label hanya pelengkap
        log.info("label klaster gagal: %s", e)
    app.db.exec("INSERT OR REPLACE INTO token_dev(token_id,deployer,deploy_tx,summary,risk,level,updated_at) VALUES(?,?,?,?,?,?,?)",
                (tok["id"], deployer, tx, json.dumps(s), s["risk"], s["level"], now))
    return s


def init_token_dev(app, tok, transfers, decimals, supply, candidates, max_rows):
    """Dipanggil setelah scan_token: cari deployer, bangun klaster awal dari transfer yang sudah diambil."""
    es, cfg = app.etherscan(), app.cfg.get("dev")
    cr = es.contract_creation(tok["chain_id"], tok["contract"])
    if not cr or not cr["deployer"]:
        return None
    state = D.new_state(cr["deployer"], tok["contract"], supply, decimals)
    state["approx"] = len(transfers) >= max_rows  # daftar transfer terpotong: saldo awal perkiraan
    chain = tok["chain_id"]
    D.process(state, transfers, cfg, lambda a: es.is_contract(chain, a))
    funded = {c["wallet"]: c["funding"]["source"] for c in candidates if c.get("funding")}
    D.add_funded(state, funded, D.balances(transfers, decimals), cfg)
    return _save(app, tok, state, cr["deployer"], cr.get("tx"), time.time())


def _emit(app, tok, kind, evs, now):
    pct = sum(e["pct"] for e in evs)
    sym = tok.get("symbol") or "TOKEN"
    title = TITLES[kind].format(pct=pct, sym=sym, n=len({e["to"] for e in evs}))
    app.db.add_event({"kind": "DEV", "type": ETYPE[kind], "address": evs[0]["to" if kind == "pool_in" else "from"], "coin": sym, "side": None,
                      "size": sum(e["amount"] for e in evs), "notional": None, "title": title, "ts": now,
                      "dedupe_key": f"dev:{tok['id']}:{kind}:{int(max(e['ts'] for e in evs))}",
                      "detail": {"token_id": tok["id"], "contract": tok["contract"], "chain": tok["chain_id"], "pct": pct,
                                 "to": sorted({e["to"] for e in evs})[:5], "hash": evs[-1].get("hash")}})


def refresh_token_dev(app, tok, now=None, emit=True):
    """Ambil transfer terbaru token, perbarui klaster (tumbuh bila dev memecah lagi), buat event bila melewati ambang."""
    now = now or time.time()
    state = app.db.kv_get(f"devstate:{tok['id']}")
    if not state:
        return 0
    es, cfg = app.etherscan(), app.cfg.get("dev")
    chain, rows, reached = tok["chain_id"], [], False
    for page in range(1, 4):
        got = es.token_transfers(chain, contract=tok["contract"], page=page, offset=1000, sort="desc")
        rows += [t for t in got if int(t["timeStamp"]) >= state["last_ts"]]
        if len(got) < 1000 or int(got[-1]["timeStamp"]) < state["last_ts"]:
            reached = True
            break
    if not reached:
        state["gap"] = True  # lebih dari ~3000 transfer sejak pengecekan terakhir: sebagian terlewat
    new = D.process(state, rows, cfg, lambda a: es.is_contract(chain, a))
    old = app.db.one("SELECT deploy_tx FROM token_dev WHERE token_id=?", (tok["id"],)) or {}
    _save(app, tok, state, state["deployer"], old.get("deploy_tx"), now)
    made = 0
    if emit and new:
        thr = float(cfg.get("min_exit_pct", 0.5))
        for kind in ("sell_dex", "moved_out", "split", "pool_in"):
            evs = [e for e in new if e["kind"] == kind]
            if evs and sum(e["pct"] for e in evs) >= thr:
                _emit(app, tok, kind, evs, now)
                made += 1
    return made


def process_dev(app, now=None):
    now = now or time.time()
    cfg = app.cfg.get("dev")
    since = now - float(cfg.get("track_days", 14)) * 86400
    toks = app.db.q("""SELECT t.* FROM tokens t JOIN token_dev d ON d.token_id=t.id
                       WHERE t.status='done' AND t.last_scan>? ORDER BY t.last_scan DESC LIMIT ?""",
                    (since, int(cfg.get("max_tokens", 15))))
    made = errs = 0
    for t in toks:
        try:
            made += refresh_token_dev(app, t, now)
        except Exception as e:  # satu token gagal tidak menghentikan yang lain
            errs += 1
            log.warning("dev %s gagal: %s", t["contract"], e)
    return made, errs


def process_dev_watch(app, now=None):
    """Tangkap deploy kontrak baru dari wallet dev yang dipantau; token otomatis ditambahkan untuk dipindai."""
    now = now or time.time()
    es, new = app.etherscan(), 0
    for w in app.db.q("SELECT * FROM dev_watch"):
        addr, label = w["address"], w["label"] or w["address"][:8]
        for chain in app.cfg.get("etherscan.chain_ids", [1]):
            rows = es.tx_list(chain, addr, offset=50, sort="desc")
            ikey = f"devwatch:init:{addr}:{chain}"
            initialized = app.db.kv_get(ikey, False)
            for t in rows:
                c = (t.get("contractAddress") or "").lower()
                if not c or (t.get("to") or "") != "" or t.get("isError") == "1":
                    continue  # bukan pembuatan kontrak
                key = f"devdeploy:{addr}:{chain}:{c}"
                if app.db.one("SELECT 1 AS x FROM signals WHERE dedupe_key=?", (key,)):
                    continue
                if not initialized:  # putaran pertama = baseline: jangan alert riwayat lama
                    app.db.add_signal({"source": "dev_deploy_seed", "dedupe_key": key, "ts": int(t["timeStamp"]),
                                       "title": "baseline", "confidence": "rendah"})
                    continue
                tok = app.db.add_token(chain, c)
                app.db.kv_set(f"autotoken:{tok['id']}", True)
                new += bool(emit_signal(app, {
                    "source": "dev_deploy", "ticker": None, "name": None, "contract": c, "chain": str(chain),
                    "confidence": "sedang", "ts": int(t["timeStamp"]), "url": None,
                    "title": f"Dev pantauan {label} men-deploy kontrak baru {c[:10]}… (otomatis dipindai)",
                    "detail": {"dev": addr, "label": w["label"], "hash": t.get("hash")}, "dedupe_key": key}))
            app.db.kv_set(ikey, True)
    retry_autotokens(app, now)
    return new


def retry_autotokens(app, now=None):
    """Token yang ditambahkan otomatis (deploy dev pantauan / radar meme) tetapi gagal dipindai (mis. belum ada transfer):
    coba lagi selama 6 jam, jeda minimal 120 dtk."""
    now = now or time.time()
    for t in app.db.q("SELECT * FROM tokens WHERE status='error' AND added_at>?", (now - 6 * 3600,)):
        if app.db.kv_get(f"esunsup:{t['chain_id']}"):
            continue  # chain tidak didukung paket Etherscan Anda: mengulang hanya membuang kuota
        if app.db.kv_get(f"autotoken:{t['id']}") and now - (t["last_scan"] or 0) > 120:
            app.db.exec("UPDATE tokens SET status='pending' WHERE id=?", (t["id"],))


class DevWorker(Worker):
    name_id = "dev-track"

    def interval(self):
        return self.app.cfg.get("dev.poll_seconds", 300)

    def tick(self):
        if not self.app.cfg.get("etherscan.api_key"):
            return
        made, errs = process_dev(self.app)
        if errs and not made:
            raise RuntimeError(f"{errs} token gagal dipantau (cek API key/batas laju Etherscan)")


class DevWatchWorker(Worker):
    name_id = "dev-watch"

    def interval(self):
        return min(self.app.cfg.get("dev.poll_seconds", 300), 300)

    def tick(self):
        if self.app.cfg.get("etherscan.api_key") and self.app.db.one("SELECT 1 AS x FROM dev_watch"):
            process_dev_watch(self.app)
