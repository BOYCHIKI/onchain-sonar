"""Smart money feeds dari GMGN (opsional, mati secara default, butuh API key BACA milikmu sendiri).
Yang dilakukan: (1) memberi label wallet smart money/KOL di lapisan label, (2) sinyal "cluster": >= N wallet smart money berbeda
membeli token yang sama dalam jendela waktu -> event SIGNAL (diteruskan ke Telegram). Tidak ada alamat milikmu yang dikirim ke GMGN."""
import logging
import re
import time

from .. import labels
from ..clients.gmgn import CHAINS, GmgnError
from ..tgformat import DEX_SLUG
from .base import Worker
from .github import emit_signal

log = logging.getLogger("sonar.gmgn")
KEEP = 4000          # jumlah transaksi terbaru yang diingat untuk deteksi cluster
CLEAN = re.compile(r"[^\w .@-]", re.U)


def _label(kind, mi):
    base = CLEAN.sub("", (mi.get("name") or "").strip())[:30].strip() or (f"@{CLEAN.sub('', mi['twitter_username'])[:20]}" if mi.get("twitter_username") else "")
    head = "KOL" if kind == "kol" else "Smart money"
    return f"{head} {base}".strip(), "kol" if kind == "kol" else "smart"


def process_gmgn(app, now=None):
    now = now or time.time()
    cfg = app.cfg.get("gmgn")
    if not cfg.get("enabled") or not cfg.get("api_key"):
        return {"skipped": True}
    cl, db = app.gmgn(), app.db
    kinds = [k for k in cfg.get("kinds", ["smartmoney", "kol"]) if k in ("smartmoney", "kol")]
    fetched, errors, new_trades = 0, [], []
    for chain in [c for c in cfg.get("chains", ["sol"]) if c in CHAINS]:
        for kind in kinds:
            try:
                rows = cl.trades(kind, chain, cfg.get("limit", 100))
            except GmgnError as e:
                errors.append(str(e))
                continue
            for t in rows:
                t["_chain"], t["_kind"] = chain, kind
            new_trades += rows
            fetched += len(rows)
    if errors and not fetched:
        raise GmgnError(errors[0])
    labelled = 0
    if cfg.get("label_wallets", True):
        for t in new_trades[:400]:
            name, kind = _label(t["_kind"], t.get("maker_info") or {})
            if t.get("maker") and labels.set_label(db, t["maker"], name, kind, "gmgn", overwrite_equal=False):
                labelled += 1
    signals = _clusters(app, cfg, new_trades, now)
    return {"fetched": fetched, "labelled": labelled, "signals": signals, "errors": errors}


def _clusters(app, cfg, trades, now):
    window = float(cfg.get("cluster_window_min", 30)) * 60
    seen = app.db.kv_get("gmgn_trades", [])
    have = {(x["h"], x["m"]) for x in seen}
    for t in trades:
        h, m, tok = t.get("transaction_hash"), t.get("maker"), t.get("base_address")
        if not (h and m and tok) or (h, m) in have:
            continue
        have.add((h, m))
        seen.append({"h": h, "m": m, "tok": tok, "chain": t["_chain"], "kind": t["_kind"], "side": t.get("side"),
                     "open": t.get("is_open_or_close", 0), "usd": float(t.get("amount_usd") or 0), "ts": float(t.get("timestamp") or now),
                     "sym": ((t.get("base_token") or {}).get("symbol") or "")[:20], "who": _label(t["_kind"], t.get("maker_info") or {})[0]})
    seen = [x for x in seen if now - x["ts"] <= max(window * 2, 3600)][-KEEP:]
    app.db.kv_set("gmgn_trades", seen)
    need, min_usd, made = int(cfg.get("cluster_min_wallets", 3)), float(cfg.get("min_trade_usd", 200)), 0
    groups = {}
    for x in seen:
        if x["side"] == "buy" and not x["open"] and now - x["ts"] <= window and x["usd"] >= min_usd:
            groups.setdefault((x["chain"], x["tok"]), []).append(x)
    for (chain, tok), xs in groups.items():
        smart = {x["m"]: x for x in xs if x["kind"] == "smartmoney"}
        if len(smart) < need:
            continue
        kols = {x["m"] for x in xs if x["kind"] == "kol"}
        tier = 2 if len(smart) >= 2 * need else 1
        sym = next((x["sym"] for x in xs if x["sym"]), "") or tok[:6]
        total = sum(x["usd"] for x in xs if x["m"] in smart)
        mins = max(1, round((now - min(x["ts"] for x in xs)) / 60))
        slug = DEX_SLUG.get(int(CHAINS[chain]))
        sid = emit_signal(app, {
            "source": "gmgn_cluster", "ticker": sym, "contract": tok, "chain": CHAINS[chain], "ts": now,
            "confidence": "tinggi" if tier == 2 else "sedang",
            "url": f"https://dexscreener.com/{slug}/{tok}" if slug else None,
            "title": f"Cluster smart money {sym}: {len(smart)} wallet membeli ${total:,.0f} dalam {mins} menit",
            "dedupe_key": f"gmgn_cluster:{chain}:{tok}:{tier}",
            "detail": {"wallets": len(smart), "total_usd": round(total), "minutes": mins, "kol": len(kols),
                       "names": [x["who"] for x in list(smart.values())[:3]]}})
        if sid:
            made += 1
            if cfg.get("auto_watch"):
                try:
                    from .. import focus
                    focus.watch_token(app, "s" if chain == "sol" else CHAINS[chain], tok)
                except Exception as e:  # noqa: BLE001 - pemantauan otomatis hanya pelengkap
                    log.info("auto-watch gagal: %s", e)
    return made


class GmgnWorker(Worker):
    name_id = "gmgn"

    def interval(self):
        return max(20, int(self.app.cfg.get("gmgn.poll_seconds", 60)))

    def tick(self):
        process_gmgn(self.app)
