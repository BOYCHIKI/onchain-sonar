"""Worker Solana: (1) pindai token (keamanan mint, konsentrasi pemegang, pembuat), (2) pantau saldo pembuat -> alert dev jual,
(3) pantau wallet pilihan Anda -> event/alert tiap swap beli/jual. RPC publik sangat dibatasi (429): semua langkah berat
dibuat tahan gagal (tanda `no_holder_data` / `creator_unknown`, bukan error) dan dianjurkan memakai RPC pribadi."""
import json
import logging
import time

from ..analysis import snipers as SN
from ..analysis import solana as S
from ..clients.solana import SolanaRateLimit
from .base import Worker

log = logging.getLogger("sonar.solana")


def short(a, n=4):
    return a if len(a) <= 2 * n + 2 else f"{a[:n]}…{a[-n:]}"


def symbol_of(app, mint):
    """Simbol token: dari token yang dipindai, radar, cache, atau GeckoTerminal (sekali, lalu di-cache)."""
    r = app.db.one("SELECT symbol FROM sol_tokens WHERE mint=? AND symbol<>''", (mint,)) or \
        app.db.one("SELECT symbol FROM meme_pools WHERE token=? AND symbol<>''", (mint,))
    if r:
        return r["symbol"]
    c = app.db.kv_get(f"solsym:{mint}")
    if c is not None:
        return c or short(mint)
    try:
        sym = app.geckoterminal().token_info("solana", mint).get("symbol") or ""
    except Exception:  # noqa: BLE001 - label opsional
        sym = ""
    app.db.kv_set(f"solsym:{mint}", sym)
    return sym or short(mint)


def add_sol_token(app, mint, auto=False):
    app.db.exec("INSERT OR IGNORE INTO sol_tokens(mint,status,added_at,auto) VALUES(?, 'pending', ?, ?)", (mint, time.time(), int(auto)))
    return app.db.one("SELECT * FROM sol_tokens WHERE mint=?", (mint,))


def scan_sol_token(app, row, now=None):
    now = now or time.time()
    sc, cfg = app.solana(), app.cfg.get("solana")
    mint = row["mint"]
    info = sc.mint_info(mint)
    if not info:
        raise RuntimeError("Bukan mint SPL token yang valid (alamat salah atau akun bukan mint)")
    supply = info["supply"] or 1
    holders, conc, holders_known = [], None, True
    try:
        largest = sc.largest_accounts(mint)
        holders = S.holders_by_owner(largest, sc.account_owners([a["address"] for a in largest]), supply)
        conc = S.concentration(holders)
    except SolanaRateLimit:
        holders_known = False  # RPC publik membatasi laju: lanjut tanpa data pemegang, jangan gagal total
    except Exception as e:  # noqa: BLE001
        log.info("pemegang %s gagal: %s", mint, e)
        holders_known = False
    creator, created_ts, creator_pct, bundle, links, cluster = None, None, None, None, None, []
    supply_ui = supply / 10 ** info["decimals"]
    try:
        launch = S.launch_info(sc, mint, int(cfg.get("creator_max_pages", 3)), int(cfg.get("bundle_max_txs", 25)))
        creator, created_ts = launch["creator"], launch["created_ts"]
        bundle = S.analyze_bundle(launch, mint, supply_ui, int(cfg.get("bundle_slot_window", 2)), int(cfg.get("sniper_window", 10)))
        if bundle and bundle["n_bundle"] >= 2:
            links = S.link_funders(sc, bundle, creator, int(cfg.get("funding_checks", 6)))
        cluster = S.cluster_wallets(creator, bundle, links, int(cfg.get("cluster_max_wallets", 6)))
        for w in cluster:  # saldo tiap anggota klaster (gagal satu tidak membatalkan yang lain)
            try:
                w["held_pct"] = sc.owner_balance(w["owner"], mint) / supply_ui * 100
            except Exception:  # noqa: BLE001
                w["held_pct"] = None
        if cluster and cluster[0]["role"] == "creator":
            creator_pct = cluster[0]["held_pct"]
    except Exception as e:  # noqa: BLE001 - pembuat/bundle opsional
        log.info("peluncuran %s gagal: %s", mint, e)
    risk, level, flags = S.score_token(info, conc, creator, creator_pct, holders_known, bundle, links)
    sym = name = ""
    try:
        ti = app.geckoterminal().token_info("solana", mint)
        sym, name = ti.get("symbol", ""), ti.get("name", "")
    except Exception:  # noqa: BLE001
        pass
    c = conc or {}
    known = [w["held_pct"] for w in cluster if w.get("held_pct") is not None]
    cluster_pct = sum(known) if known else None
    app.db.exec("""UPDATE sol_tokens SET status='done', error='', symbol=COALESCE(NULLIF(?,''),symbol), name=COALESCE(NULLIF(?,''),name),
                   decimals=?, supply=?, mint_auth=?, freeze_auth=?, creator=?, created_ts=?, creator_held_pct=?,
                   creator_peak_pct=MAX(COALESCE(creator_peak_pct,0), COALESCE(?,0)), top1_pct=?, top5_pct=?, top10_pct=?, top10_ex_pool_pct=?,
                   holders=?, risk=?, level=?, flags=?, last_scan=?, last_creator_check=?, bundle=?, links=?, cluster=?,
                   cluster_held_pct=?, cluster_peak_pct=MAX(COALESCE(cluster_peak_pct,0), COALESCE(?,0)) WHERE mint=?""",
                (sym, name, info["decimals"], supply / 10 ** info["decimals"], info["mint_authority"], info["freeze_authority"], creator,
                 created_ts, creator_pct, creator_pct, c.get("top1"), c.get("top5"), c.get("top10"), c.get("top10_ex_pool"),
                 json.dumps([{"owner": h["owner"], "pct": round(h["pct"], 3)} for h in holders[:10]]), risk, level, json.dumps(flags),
                 now, now, json.dumps(bundle or {}), json.dumps(links or {}), json.dumps(cluster), cluster_pct, cluster_pct, mint))
    try:
        from .. import labels
        labels.derive_cluster(app.db, [w["owner"] for w in cluster], sym or short_mint(mint), creator)
    except Exception as e:  # noqa: BLE001 - label hanya pelengkap
        log.info("label klaster gagal: %s", e)
    return risk


def short_mint(m):
    return m[:4] + "…" + m[-4:]


def process_sol_tokens(app, now=None, limit=3):
    done = 0
    for row in app.db.q("SELECT * FROM sol_tokens WHERE status='pending' ORDER BY added_at LIMIT ?", (limit,)):
        app.db.exec("UPDATE sol_tokens SET status='scanning' WHERE mint=?", (row["mint"],))
        try:
            scan_sol_token(app, row, now)
            done += 1
        except Exception as e:  # noqa: BLE001 - satu token gagal tidak menghentikan yang lain
            app.db.exec("UPDATE sol_tokens SET status='error', error=?, last_scan=? WHERE mint=?",
                        (str(e)[:300], now or time.time(), row["mint"]))
    return done


def refresh_creators(app, now=None):
    """Periksa ulang saldo KLASTER dev (pembuat + wallet bundle terhubung); total turun >= dev.min_exit_pct suplai -> event DEV
    (jual/pindah). Token lama tanpa klaster tersimpan dipantau hanya pembuatnya."""
    now = now or time.time()
    dev = app.cfg.get("dev")
    since = now - float(dev.get("track_days", 14)) * 86400
    thr, made = float(dev.get("min_exit_pct", 0.5)), 0
    sc = app.solana()
    rows = app.db.q("""SELECT * FROM sol_tokens WHERE status='done' AND creator IS NOT NULL AND last_scan>? AND last_creator_check<?
                       ORDER BY last_creator_check LIMIT ?""", (since, now - 60, int(dev.get("max_tokens", 15))))
    for r in rows:
        cluster = json.loads(r["cluster"] or "[]") or [{"owner": r["creator"], "role": "creator"}]
        supply = r["supply"] or 1
        for w in cluster:
            try:
                w["held_pct"] = sc.owner_balance(w["owner"], r["mint"]) / supply * 100
            except Exception as e:  # noqa: BLE001
                log.info("saldo klaster %s gagal: %s", r["mint"], e)
        known = [w["held_pct"] for w in cluster if w.get("held_pct") is not None]
        if len(known) < len(cluster):  # ada anggota yang gagal dibaca: jangan simpulkan penurunan dari data sebagian
            continue
        cur = sum(known)
        base = r["cluster_held_pct"] if r["cluster_held_pct"] is not None else r["creator_held_pct"]
        peak = max(r["cluster_peak_pct"] or 0.0, base or 0.0)
        drop = peak - cur
        creator_now = next((w["held_pct"] for w in cluster if w["role"] == "creator"), r["creator_held_pct"])
        app.db.exec("""UPDATE sol_tokens SET cluster=?, cluster_held_pct=?, cluster_peak_pct=?, creator_held_pct=?, last_creator_check=?,
                       creator_peak_pct=MAX(COALESCE(creator_peak_pct,0), COALESCE(?,0)) WHERE mint=?""",
                    (json.dumps(cluster), cur, max(peak, cur) if drop < thr else cur, creator_now, now, creator_now, r["mint"]))
        if drop >= thr:
            sym = r["symbol"] or short(r["mint"])
            who = "Klaster dev+bundle" if len(cluster) > 1 else "Pembuat"
            app.db.add_event({"kind": "DEV", "type": "DEV_SELL", "address": r["creator"], "coin": sym, "side": None, "size": None,
                              "notional": None, "ts": now, "dedupe_key": f"soldev:{r['mint']}:{int(cur * 100)}",
                              "title": f"{who} {sym} (Solana) MENJUAL/MEMINDAHKAN {drop:.2f}% suplai (sisa {cur:.2f}%)",
                              "detail": {"mint": r["mint"], "chain": 101, "pct": drop, "left": cur, "contract": r["mint"],
                                         "wallets": len(cluster)}})
            made += 1
    return made


def refresh_snipers(app, now=None, balance=None):
    """Pantau total kepemilikan wallet sniper/bundle tiap token; turun jauh dari puncak -> event DEV (SNIPER_EXIT).
    Putaran pertama per token = baseline dari hasil pemindaian. Gagal membaca satu wallet = lewati token itu (jangan menyimpulkan dari data sebagian)."""
    now = now or time.time()
    dev = app.cfg.get("dev")
    since = now - float(dev.get("track_days", 14)) * 86400
    sc = app.solana() if balance is None else None
    bal = balance or sc.owner_balance
    made = 0
    rows = app.db.q("SELECT mint, symbol, supply, bundle, last_scan FROM sol_tokens WHERE status='done' AND last_scan>? AND supply>0 AND bundle IS NOT NULL ORDER BY last_scan DESC LIMIT 40", (since,))
    todo = []
    for r in rows:
        st = app.db.kv_get(f"snip:{r['mint']}")
        if st is None:
            st = SN.initial_state(json.loads(r["bundle"] or "{}")) or {"none": True}
            app.db.kv_set(f"snip:{r['mint']}", {**st, "ts": now})
            continue
        if st.get("none") or now - st.get("ts", 0) < 120:
            continue
        todo.append((r, st))
    for r, st in todo[: int(dev.get("max_tokens", 15)) // 3 or 1]:
        try:
            cur = sum(bal(w["owner"], r["mint"]) / r["supply"] * 100 for w in st["wallets"])
        except Exception as e:  # noqa: BLE001
            log.info("saldo sniper %s gagal: %s", r["mint"], e)
            continue
        out, drop = SN.exit_decision(st, cur)
        peak = max(st["peak"], cur)
        app.db.kv_set(f"snip:{r['mint']}", {**st, "peak": peak, "cur": cur, "ts": now})
        if out:
            sym = r["symbol"] or short(r["mint"])
            added = app.db.add_event({"kind": "DEV", "type": "SNIPER_EXIT", "address": st["wallets"][0]["owner"], "coin": sym, "side": None, "size": None,
                              "notional": None, "ts": now, "dedupe_key": f"sniperexit:{r['mint']}:{int(cur)}",
                              "title": f"Sniper/bundle {sym} (Solana) MULAI KELUAR: {drop:.2f}% suplai dilepas (sisa {cur:.2f}% dari puncak {peak:.2f}%)",
                              "detail": {"mint": r["mint"], "chain": 101, "pct": drop, "left": cur, "contract": r["mint"], "wallets": len(st["wallets"])}})
            made += 1 if added else 0
    return made


def process_sol_wallets(app, now=None):
    """Pantau wallet Solana pilihan: transaksi baru -> swap beli/jual -> event SOLW. Putaran pertama = baseline."""
    now = now or time.time()
    cfg, sc = app.cfg.get("solana"), app.solana()
    sol_usd, _ = app.native_price(101)
    made = errs = 0
    for w in app.db.q("SELECT * FROM sol_watch"):
        try:
            sigs = sc.signatures(w["address"], limit=int(cfg.get("max_sigs_per_wallet", 10)), until=w["last_sig"] if w["initialized"] else None)
            if not sigs:
                if not w["initialized"]:
                    app.db.exec("UPDATE sol_watch SET initialized=1 WHERE address=?", (w["address"],))
                continue
            newest = sigs[0]["signature"]
            if w["initialized"]:
                for s in reversed(sigs):  # lama -> baru
                    if s.get("err") is not None:
                        continue
                    for t in S.parse_wallet_trades(sc.transaction(s["signature"]), w["address"], sol_usd):
                        if t["usd"] is not None and t["usd"] < float(cfg.get("min_trade_usd", 100)):
                            continue
                        sym = symbol_of(app, t["mint"])
                        who = w["label"] or short(w["address"])
                        usd = f" ≈ ${t['usd']:,.0f}" if t["usd"] is not None else ""
                        app.db.add_event({"kind": "SOLW", "type": t["side"], "address": w["address"], "coin": sym, "side": None,
                                          "size": t["token"], "notional": t["usd"], "ts": s.get("block_time") or now,
                                          "title": f"{who} {'BELI' if t['side'] == 'BUY' else 'JUAL'} {sym}{usd} (Solana)",
                                          "detail": {"mint": t["mint"], "sig": s["signature"], "sol": t["sol"], "label": w["label"]},
                                          "dedupe_key": f"solw:{s['signature']}:{t['mint']}"})
                        made += 1
            app.db.exec("UPDATE sol_watch SET last_sig=?, initialized=1 WHERE address=?", (newest, w["address"]))
        except Exception as e:  # noqa: BLE001 - satu wallet gagal tidak menghentikan yang lain
            errs += 1
            log.warning("wallet %s gagal: %s", w["address"], e)
    return made, errs


class SolScanWorker(Worker):
    name_id = "sol-scan"

    def interval(self):
        return 5

    def tick(self):
        process_sol_tokens(self.app)


class SolTrackWorker(Worker):
    name_id = "sol-track"

    def interval(self):
        return self.app.cfg.get("solana.poll_seconds", 60)

    def tick(self):
        made, errs = process_sol_wallets(self.app)
        refresh_creators(self.app)
        try:
            refresh_snipers(self.app)
        except Exception as e:  # noqa: BLE001 - pelengkap, jangan ganggu pemantauan wallet
            log.info("pantau sniper gagal: %s", e)
        if errs and not made and self.app.db.one("SELECT COUNT(*) AS n FROM sol_watch")["n"] == errs:
            raise RuntimeError(f"{errs} wallet Solana gagal dipantau (cek solana.rpc_url / batas laju)")
