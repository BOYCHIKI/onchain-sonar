"""Worker radar pra-listing: GitHub (PR + commit yang menambah definisi koin) dan wallet market-maker."""
import calendar
import logging
import time

from ..analysis.early_buyers import STABLES, WRAPPED
from ..analysis.github_extract import extract_from_files, extract_from_title
from .base import Worker

log = logging.getLogger("sonar.signals")


def _iso_ts(s):
    try:
        return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S"))
    except Exception:
        return time.time()


def emit_signal(app, sig):
    sid = app.db.add_signal(sig)
    if sid:
        d = {k: sig.get(k) for k in ("ticker", "contract", "chain", "url", "source", "confidence")}
        d.update({k: v for k, v in (sig.get("detail") or {}).items() if k not in d and v is not None})
        app.db.add_event({"kind": "SIGNAL", "type": sig["source"].upper(), "ts": sig.get("ts", time.time()),
                          "coin": sig.get("ticker"), "title": sig["title"], "detail": d,
                          "dedupe_key": f"sig:{sid}"})
    return sid


def _seen_get(app, key):
    return set(app.db.kv_get(key, []))


def _seen_put(app, key, seen):
    app.db.kv_set(key, sorted(seen)[-800:])


def process_github(app):
    gh = app.github()
    lookback = app.cfg.get("github.lookback_days", 3) * 86400
    new = 0
    for rc in app.cfg.get("github.repos", []):
        repo, paths = rc["repo"], rc.get("paths") or []
        # --- commit
        skey = f"gh:seen:c:{repo}"
        first_run = app.db.kv_get(skey) is None
        seen = _seen_get(app, skey)
        commits = []
        for p in (paths or [None]):
            commits += gh.list_commits(repo, path=p)
        for c in commits:
            sha = c["sha"]
            if sha in seen:
                continue
            seen.add(sha)
            ts = _iso_ts(c.get("commit", {}).get("committer", {}).get("date", ""))
            if first_run and ts < time.time() - lookback:
                continue
            detail = gh.get_commit(repo, sha)
            title = (c.get("commit", {}).get("message") or "").splitlines()[0]
            new += _handle(app, repo, detail.get("files", []), paths, title, c.get("html_url"), ts, "github_commit")
        _seen_put(app, skey, seen)
        # --- PR
        skey = f"gh:seen:p:{repo}"
        first_run = app.db.kv_get(skey) is None
        seen = _seen_get(app, skey)
        for pr in gh.list_pulls(repo):
            key = str(pr["number"])
            if key in seen:
                continue
            seen.add(key)
            ts = _iso_ts(pr.get("created_at", ""))
            if first_run and ts < time.time() - lookback:
                continue
            new += _handle(app, repo, gh.pull_files(repo, pr["number"]), paths, pr.get("title", ""),
                           pr.get("html_url"), ts, "github_pr")
        _seen_put(app, skey, seen)
    return new


def _handle(app, repo, files, paths, title, url, ts, source):
    found = extract_from_files(files, paths)
    n = 0
    label = "PR" if source == "github_pr" else "commit"
    for t in found:
        n += bool(emit_signal(app, {
            "source": source, "ticker": t["ticker"], "name": t["name"], "contract": t["contract"],
            "chain": str(t["chain"]) if t["chain"] is not None else None, "confidence": t["confidence"], "ts": ts,
            "url": url, "title": f"{repo}: {label} menambah definisi {t['ticker']} — {title}",
            "detail": {"file": t.get("file"), "decimals": t.get("decimals")},
            "dedupe_key": f"gh:{repo}:{t['ticker']}:{t['contract']}"}))
    if not found and any(f.get("filename", "").startswith(tuple(paths or [""])) for f in files):
        tt = extract_from_title(title)
        if tt:
            n += bool(emit_signal(app, {
                "source": source, "ticker": tt["ticker"], "name": "", "contract": None, "chain": None,
                "confidence": "rendah", "ts": ts, "url": url,
                "title": f"{repo}: {label} menyentuh statics, kemungkinan koin {tt['ticker']} — {title}",
                "detail": {}, "dedupe_key": f"gh:{repo}:{tt['ticker']}:"}))
    return n


def process_mm(app):
    es = app.etherscan()
    new = 0
    for w in app.cfg.get("mm_wallets", []):
        addr, label = w["address"].lower(), w.get("label") or ""
        for chain in app.cfg.get("etherscan.chain_ids", [1]):
            rows = es.token_transfers(chain, address=addr, sort="desc", offset=50, page=1)
            ikey = f"mm:init:{addr}:{chain}"
            initialized = app.db.kv_get(ikey, False)
            for t in rows:
                c = t["contractAddress"].lower()
                sym = (t.get("tokenSymbol") or "").upper()
                if sym in STABLES or sym in WRAPPED:
                    continue
                if app.db.one("SELECT 1 AS x FROM mm_seen WHERE wallet=? AND chain_id=? AND contract=?", (addr, chain, c)):
                    continue
                app.db.exec("INSERT OR IGNORE INTO mm_seen VALUES(?,?,?)", (addr, chain, c))
                if not initialized:
                    continue
                arah = "masuk" if t["to"].lower() == addr else "keluar"
                new += bool(emit_signal(app, {
                    "source": "mm_wallet", "ticker": t.get("tokenSymbol"), "name": t.get("tokenName"),
                    "contract": c, "chain": str(chain), "confidence": "sedang", "ts": int(t["timeStamp"]),
                    "url": None, "title": f"Wallet MM {label or addr[:8]} berinteraksi dengan token baru "
                                          f"{t.get('tokenSymbol')} (transfer {arah})",
                    "detail": {"wallet": addr, "label": label, "hash": t.get("hash"), "direction": arah},
                    "dedupe_key": f"mm:{addr}:{chain}:{c}"}))
            app.db.kv_set(ikey, True)
    return new


class GitHubWorker(Worker):
    name_id = "github"

    def interval(self):
        return self.app.cfg.get("github.poll_seconds", 600)

    def tick(self):
        process_github(self.app)


class MMWorker(Worker):
    name_id = "mm-wallets"

    def interval(self):
        return self.app.cfg.get("mm_poll_seconds", 600)

    def tick(self):
        if self.app.cfg.get("mm_wallets"):
            process_mm(self.app)
