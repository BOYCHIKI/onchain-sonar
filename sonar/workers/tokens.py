"""Worker pembeli awal: pindai token berstatus 'pending' (dari form UI atau sinyal)."""
import json
import logging
import time

from ..analysis.early_buyers import analyze_transfers, cluster_by_funder, trace_funding
from .dev import init_token_dev
from .base import Worker

log = logging.getLogger("sonar.tokens")


def scan_token(app, tok):
    es, cfg = app.etherscan(), app.cfg.get("early_buyers")
    chain, contract = tok["chain_id"], tok["contract"]
    transfers = es.all_token_transfers(chain, contract, max_pages=cfg["max_pages"])
    if not transfers:
        raise RuntimeError("Tidak ada transfer token ditemukan (kontrak/chain salah?)")
    first = transfers[0]
    decimals = int(first.get("tokenDecimal") or 18)
    try:
        supply = es.token_supply(chain, contract)
    except Exception as e:  # suplai opsional; fallback ke jumlah mint
        log.info("tokensupply gagal: %s", e)
        supply = None
    res = analyze_transfers(transfers, decimals, supply, cfg["top_n"], cfg["min_pct_supply"], contract)
    for c in res["candidates"]:
        try:
            native = es.tx_list(chain, c["wallet"], offset=100, sort="desc", endblock=c["first_buy_block"])
            toks = es.token_transfers(chain, address=c["wallet"], sort="desc", offset=100, endblock=c["first_buy_block"])
            c["funding"] = trace_funding(c["wallet"], c["first_buy_ts"], native, toks, cfg["funding_window_seconds"])
        except Exception as e:
            log.info("funding %s gagal: %s", c["wallet"], e)
            c["funding"] = None
    clusters = cluster_by_funder(res["candidates"])
    db = app.db
    db.exec("DELETE FROM early_buyers WHERE token_id=?", (tok["id"],))
    for i, c in enumerate(res["candidates"], 1):
        db.exec("INSERT INTO early_buyers VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (tok["id"], c["wallet"], i, c["amount"], c["pct_supply"], c["first_buy_ts"], c["secs_after_launch"],
                 c["n_buys"], c["score"], json.dumps(c.get("funding")), c.get("cluster")))
    db.exec("""UPDATE tokens SET symbol=?, name=?, decimals=?, total_supply=?, status='done', error='', last_scan=?,
               launch_ts=? WHERE id=?""",
            (first.get("tokenSymbol", ""), first.get("tokenName", ""), decimals, str(res["total_supply"]), time.time(),
             res["launch_ts"], tok["id"]))
    db.kv_set(f"clusters:{tok['id']}", clusters)
    try:  # dev & klaster wallet terkait: kegagalan di sini tidak membatalkan hasil scan
        init_token_dev(app, {**tok, "symbol": first.get("tokenSymbol", "")}, transfers, decimals, res["total_supply"],
                       res["candidates"], cfg["max_pages"] * 1000)
    except Exception as e:
        log.info("dev token %s gagal: %s", contract, e)
    return len(res["candidates"])


def process_tokens(app):
    for tok in app.db.q("SELECT * FROM tokens WHERE status='pending' ORDER BY id"):
        app.db.exec("UPDATE tokens SET status='scanning' WHERE id=?", (tok["id"],))
        try:
            scan_token(app, tok)
        except Exception as e:
            if "not supported for this chain" in str(e):  # paket gratis Etherscan tidak mencakup chain ini
                app.db.kv_set(f"esunsup:{tok['chain_id']}", True)
            app.db.exec("UPDATE tokens SET status='error', error=?, last_scan=? WHERE id=?",
                        (str(e)[:300], time.time(), tok["id"]))


class TokenWorker(Worker):
    name_id = "tokens"

    def interval(self):
        return 3

    def tick(self):
        process_tokens(self.app)
