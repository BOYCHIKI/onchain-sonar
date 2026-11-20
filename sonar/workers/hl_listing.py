"""Detektor listing Hyperliquid: perp baru (dex utama + dex HIP-3 buatan builder), delisting, dan token spot baru (HIP-1).

Putaran pertama = baseline (tanpa sinyal). Berikutnya, nama yang belum pernah terlihat memicu sinyal. Sinyal listing perp baru
bernilai karena pasar baru sering bergerak tajam saat likuiditas awal; ini data publik, bukan saran finansial."""
import logging

from .base import Worker
from .github import emit_signal

log = logging.getLogger("sonar.hl_listing")
KEYS = ("hllist:perps", "hllist:delisted", "hllist:spot")
URL = "https://app.hyperliquid.xyz/trade/"


def _signal(app, source, ticker, title, conf, url=None, contract=None, name=None, detail=None):
    return bool(emit_signal(app, {"source": source, "ticker": ticker, "name": name, "contract": contract, "chain": None,
                                  "confidence": conf, "url": url, "title": title, "detail": detail or {},
                                  "dedupe_key": f"{source}:{ticker}:{contract or ''}"}))


def process_hl_listings(app):
    hl, db = app.hyperliquid(), app.db
    first = db.kv_get(KEYS[0]) is None
    perps, delisted, errs = {}, set(), 0
    dexes = [None]
    try:
        dexes += [d["name"] for d in hl.perp_dexs() if d and d.get("name")]
    except Exception as e:  # tanpa daftar dex HIP-3, dex utama tetap dipantau
        errs += 1
        log.info("perpDexs gagal: %s", e)
    for dex in dexes:
        try:
            for u in hl.meta(dex):
                if u["delisted"]:
                    delisted.add(u["name"])
                else:
                    perps[u["name"]] = {**u, "dex": dex}
        except Exception as e:  # satu dex gagal tidak menghentikan yang lain
            errs += 1
            log.info("meta %s gagal: %s", dex, e)
    spot = {}
    try:
        for t in hl.spot_meta():
            spot[t["token_id"]] = t
    except Exception as e:
        errs += 1
        log.info("spotMeta gagal: %s", e)
    if errs and not perps and not spot:
        raise RuntimeError("semua permintaan listing Hyperliquid gagal")
    new = 0
    seen_p, seen_d, seen_s = (set(db.kv_get(k) or []) for k in KEYS)
    if not first:
        for name, u in sorted(perps.items()):
            if name not in seen_p and seen_p:
                lev = f", leverage maks. {u['max_leverage']}x" if u.get("max_leverage") else ""
                where = f" (dex HIP-3 {u['dex']})" if u.get("dex") else ""
                new += _signal(app, "hl_listing", name, f"Hyperliquid listing perp BARU: {name}{where}{lev}", "tinggi",
                               url=URL + name, detail={"dex": u.get("dex"), "max_leverage": u.get("max_leverage")})
        for name in sorted(delisted - seen_d):
            if name in seen_p:  # hanya yang sebelumnya aktif dan kini ditandai delisted
                new += _signal(app, "hl_delist", name, f"Hyperliquid DELISTING perp: {name}", "tinggi", url=URL + name)
        for tid, t in sorted(spot.items(), key=lambda kv: kv[1]["index"]):
            if tid not in seen_s and seen_s:
                kind = "kanonik" if t["canonical"] else "dibuat pengguna (HIP-1)"
                new += _signal(app, "hl_spot", t["name"], f"Hyperliquid token spot baru: {t['name']} ({kind})",
                               "sedang" if not t["canonical"] else "tinggi", contract=t.get("evm_contract"), name=t.get("full_name"),
                               detail={"index": t["index"], "token_id": tid, "canonical": t["canonical"]})
    if perps:
        db.kv_set(KEYS[0], sorted(perps))
    db.kv_set(KEYS[1], sorted(delisted | seen_d))
    if spot:
        db.kv_set(KEYS[2], sorted(spot))
    return new


class HLListingWorker(Worker):
    name_id = "hl-listing"

    def interval(self):
        return self.app.cfg.get("hyperliquid.listing_poll_seconds", 300)

    def tick(self):
        process_hl_listings(self.app)
