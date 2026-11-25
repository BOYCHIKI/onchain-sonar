"""Peringkat Solana DEX: Sonar menghitung profit dompet sendiri dari riwayat swap Helius (lihat analysis/solpnl.py).

Hemat kuota dan tidak mencoba memindai pasar: tiap putaran memeriksa SATU dompet kandidat, dengan batas harian (bawaan 40 dompet/hari) dan batas halaman
per dompet (bawaan 3 x 100 swap). Kandidat: dompet pantau Solana, KOL MadeOnSol, lalu pemegang besar token yang baru dipindai (kecuali pembuat, sniper/bundle, label otomatis).
Dompet berfrekuensi sangat tinggi ditandai bot (disembunyikan dari peringkat bawaan). Riwayat yang terpotong ditandai parsial."""
import json
import logging
import time

from ..analysis import rank, solpnl
from ..clients.helius import HeliusClient, HeliusError, key_from_urls
from .base import Worker

log = logging.getLogger("sonar.soldex")
RECHECK = 3 * 86400
MIN_HOLDER_PCT = 0.3


def day_key(now):
    return "sdx_day:" + time.strftime("%Y%m%d", time.gmtime(now))


def candidates(db, now, cap=300):
    """Alamat kandidat terurut dari yang paling layak diperiksa dan belum diperiksa dalam RECHECK."""
    skip = {r["creator"] for r in db.q("SELECT DISTINCT creator FROM sol_tokens WHERE creator IS NOT NULL")}
    out = [r["address"] for r in db.q("SELECT address FROM sol_watch ORDER BY added_at DESC")]
    # KOL dari MadeOnSol lebih dulu: hampir pasti manusia (bukan bot), dan PnL-nya bisa dibandingkan dengan hitungan Sonar
    out += [r["address"] for r in db.q("SELECT address FROM trader_rank WHERE platform='solana_kol' ORDER BY pnl_30d DESC")]
    for r in db.q("SELECT holders, bundle FROM sol_tokens WHERE status='done' AND holders IS NOT NULL AND holders<>'[]' AND last_scan>? ORDER BY last_scan DESC LIMIT 200", (now - 7 * 86400,)):
        try:
            hs = json.loads(r["holders"] or "[]")
            bots = {w.get("owner") for w in (json.loads(r["bundle"] or "{}").get("wallets") or []) if w.get("kind") in ("sniper", "bundle")}
        except ValueError:
            continue
        if hs and hs[0].get("pct", 0) >= 30:                    # pemegang terbesar ~ pool/kurva: lewati
            hs = hs[1:]
        for h in hs[:10]:
            o = h.get("owner")
            if o and h.get("pct", 0) >= MIN_HOLDER_PCT and o not in skip and o not in bots and 32 <= len(o) <= 44:
                out.append(o)
    out = [a for a in dict.fromkeys(out) if now - db.kv_get(f"sdx:{a}", 0) >= RECHECK]
    return out[:cap]


def evaluate(app, address, fetch_page, now, sol_usd, max_pages=3, supply_of=None):
    """Ambil hingga max_pages halaman swap dompet lalu hitung profitnya. (hasil|None, partial, jumlah_swap_dilewati)."""
    trades, skipped, before, partial = [], 0, None, False
    for _ in range(max_pages):
        page = fetch_page(address, before)
        if not page:                                            # halaman kosong = riwayat habis (halaman bisa < 100 karena filter SWAP, jadi jangan berhenti di < 100)
            partial = False
            break
        for tx in page:
            t = solpnl.parse_swap(tx, address, sol_usd)
            if t:
                trades.append(t)
            else:
                skipped += 1
        before = page[-1].get("signature")
        partial = True                                          # ada halaman terakhir yang berisi: mungkin masih ada yang lebih lama
    return solpnl.compute(trades, now, supply_of=supply_of), partial, skipped


def process_soldex(app, now=None, fetch_page=None, force=False):
    now = now or time.time()
    cfg, db = app.cfg.get("helius"), app.db
    if not cfg.get("enabled", True):
        return {"skipped": "disabled"}
    key = cfg.get("api_key") or key_from_urls(app.cfg.get("solana.rpc_urls", []))
    if fetch_page is None:
        if not key:
            return {"skipped": "nokey"}
        fetch_page = lambda a, b: HeliusClient(key, app._helius_http).swaps_page(a, b)
    cap = int(cfg.get("max_wallets_per_day", 40))
    done_today = db.kv_get(day_key(now), 0)
    if done_today >= cap:
        return {"skipped": "daily_cap", "done": done_today, "cap": cap}
    sol_usd, _ = app.native_price(101)
    if not sol_usd:
        return {"skipped": "no_sol_price"}
    todo = candidates(db, now)
    if not todo:
        return {"skipped": "no_candidates"}
    a = todo[0]
    try:
        supply_of = lambda m: ((db.one("SELECT supply FROM sol_tokens WHERE mint=?", (m,)) or {}).get("supply") or None)
        res, partial, skipped = evaluate(app, a, fetch_page, now, sol_usd, int(cfg.get("max_pages", 3)), supply_of)
    except HeliusError as e:
        db.kv_set("sdx_status", {"ts": now, "error": str(e)[:200], "done_today": done_today, "cap": cap})
        return {"error": str(e)}              # masalah kunci/layanan: jangan menandai dompet
    except Exception as e:  # noqa: BLE001 - satu dompet bermasalah tidak boleh memblokir antrean: coba lagi 6 jam lagi
        db.kv_set(f"sdx:{a}", now - RECHECK + 6 * 3600)
        db.kv_set("sdx_status", {"ts": now, "error": f"{type(e).__name__}: {e}"[:200], "done_today": done_today, "cap": cap, "failed": a})
        return {"error": str(e)}
    db.kv_set(f"sdx:{a}", now)
    db.kv_set(day_key(now), done_today + 1)
    if res:
        rank.save_dex(db, a, res, partial, skipped, now)
    db.kv_set("sdx_status", {"ts": now, "error": None, "done_today": done_today + 1, "cap": cap, "last": a, "ranked": db.one("SELECT COUNT(*) AS n FROM trader_rank WHERE platform='solana_dex'")["n"]})
    return {"address": a, "ranked": bool(res), "partial": partial}


class SolDexWorker(Worker):
    name_id = "sol-dex-rank"

    def interval(self):
        return 90

    def tick(self):
        process_soldex(self.app)
