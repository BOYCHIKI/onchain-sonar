"""Server HTTP stdlib: API JSON + file statis. Hanya localhost secara default."""
import json
import logging
import mimetypes
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class SonarServer(ThreadingHTTPServer):
    # Antrean koneksi bawaan hanya 5: browser membuka belasan koneksi sekaligus untuk memuat halaman, dan di Windows kelebihannya
    # ditolak (ERR_CONNECTION_REFUSED) sehingga skrip gagal dimuat dan halaman tampak kosong.
    request_queue_size = 128
    daemon_threads = True
from urllib.parse import parse_qs, unquote, urlparse

from .. import services as svc
from ..config import MASK

log = logging.getLogger("sonar.web")
STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "static")


class Raw:
    """Respons non-JSON dari route (mis. gambar logo)."""
    def __init__(self, status, body, ctype, headers=None):
        self.status, self.body, self.ctype, self.headers = status, body, ctype, headers or {}


class ApiError(Exception):
    def __init__(self, status, msg):
        super().__init__(msg)
        self.status, self.msg = status, msg


def _need(cond, msg, status=400):
    if not cond:
        raise ApiError(status, msg)


def build_routes(app):
    db, cfg = app.db, app.cfg
    R = []

    def route(method, pattern):
        rx = re.compile("^" + pattern + "$")

        def deco(fn):
            R.append((method, rx, fn))
            return fn
        return deco

    @route("GET", "/api/health")
    def _(m, q, b):
        return {"ok": True}

    @route("GET", "/api/status")
    def _(m, q, b):
        return {"workers": [w.status for w in app.workers], "uptime": __import__("time").time() - app.started,
                "idr_rate": cfg.get("idr_rate"), "demo": bool(getattr(app, "demo", False)),
                "telegram": app.telegram().configured, "etherscan_key": bool(app.etherscan_keys()), "etherscan_keys": app.etherscan_status(),
                "rpc": app.solana_status(), "rpc_strategy": cfg.get("solana.rpc_strategy")}

    @route("GET", "/api/overview")
    def _(m, q, b):
        d = svc.overview(app)
        d["idr_rate"] = cfg.get("idr_rate")
        d["demo"] = bool(getattr(app, "demo", False))
        return d

    @route("GET", "/api/events")
    def _(m, q, b):
        return {"events": db.recent_events(kind=(q.get("kind") or [None])[0], limit=min(int((q.get("limit") or [50])[0]), 200),
                                           before_id=int(q["before"][0]) if q.get("before") else None)}

    @route("GET", "/api/consensus")
    def _(m, q, b):
        return {"consensus": db.consensus(include_bots=(q.get("bots") or ["0"])[0] == "1")}

    @route("GET", "/api/backtest")
    def _(m, q, b):
        from ..analysis.backtest import summarize
        return summarize(app, include_bots=(q.get("bots") or ["0"])[0] == "1")

    @route("GET", "/api/whales")
    def _(m, q, b):
        return {"whales": svc.whales(app, include_bots=(q.get("bots") or ["1"])[0] != "0")}

    @route("GET", "/api/whales/(0x[0-9a-fA-F]{40})")
    def _(m, q, b):
        d = svc.whale_detail(app, m.group(1))
        _need(d, "Dompet tidak ditemukan", 404)
        return d

    @route("GET", "/api/whales/(0x[0-9a-fA-F]{40})/profile")
    def _(m, q, b):
        from ..analysis import profile
        addr = m.group(1).lower()
        _need(db.one("SELECT 1 AS x FROM wallets WHERE address=?", (addr,)), "Dompet tidak ditemukan", 404)     # hanya dompet yang dipantau
        return profile.get(app.hyperliquid(), addr)

    @route("POST", "/api/wallets")
    def _(m, q, b):
        addr = (b.get("address") or "").strip()
        _need(svc.ADDR_RE.match(addr), "Alamat tidak valid (0x + 40 heksadesimal)")
        db.add_manual_wallet(addr, (b.get("label") or "").strip()[:60])
        return {"ok": True}

    @route("PATCH", "/api/wallets/(0x[0-9a-fA-F]{40})")
    def _(m, q, b):
        db.set_label(m.group(1), (b.get("label") or "").strip()[:60])
        return {"ok": True}

    @route("DELETE", "/api/wallets/(0x[0-9a-fA-F]{40})")
    def _(m, q, b):
        db.remove_wallet(m.group(1))
        return {"ok": True}

    @route("GET", "/api/signals")
    def _(m, q, b):
        return {"signals": db.list_signals(limit=int((q.get("limit") or [100])[0]))}

    @route("GET", "/api/tokens")
    def _(m, q, b):
        return {"tokens": db.q("""SELECT t.*, (SELECT COUNT(*) FROM early_buyers e WHERE e.token_id=t.id) AS n_buyers,
                                  d.level AS dev_level, d.risk AS dev_risk
                                  FROM tokens t LEFT JOIN token_dev d ON d.token_id=t.id ORDER BY t.added_at DESC""")}

    @route("GET", "/api/memes")
    def _(m, q, b):
        c = (q.get("chain") or [""])[0]
        return svc.memes(app, int(c) if c.isdigit() else None, min(int((q.get("limit") or [100])[0]), 300))

    @route("GET", "/api/sol/tokens")
    def _(m, q, b):
        rows = db.q("SELECT mint,status,error,symbol,name,creator_held_pct,top10_ex_pool_pct,risk,level,flags,auto,added_at,last_scan FROM sol_tokens ORDER BY added_at DESC")
        for r in rows:
            r["flags"] = json.loads(r["flags"] or "[]")
        return {"tokens": rows}

    @route("POST", "/api/sol/tokens")
    def _(m, q, b):
        from ..workers.solana import add_sol_token
        mint = (b.get("mint") or "").strip()
        _need(svc.SOL_RE.match(mint), "Alamat mint Solana tidak valid (base58, 32-44 karakter)")
        t = add_sol_token(app, mint)
        if t["status"] in ("error", "done"):
            db.exec("UPDATE sol_tokens SET status='pending' WHERE mint=?", (mint,))
        return {"ok": True}

    @route("GET", "/api/sol/tokens/([1-9A-HJ-NP-Za-km-z]{32,44})")
    def _(m, q, b):
        d = svc.sol_token_detail(app, m.group(1))
        _need(d, "Token Solana tidak ditemukan", 404)
        return d

    @route("DELETE", "/api/sol/tokens/([1-9A-HJ-NP-Za-km-z]{32,44})")
    def _(m, q, b):
        db.exec("DELETE FROM sol_tokens WHERE mint=?", (m.group(1),))
        return {"ok": True}

    @route("GET", "/api/sol/wallets")
    def _(m, q, b):
        return {"wallets": db.q("SELECT address,label,added_at,initialized FROM sol_watch ORDER BY added_at DESC"),
                "trades": db.recent_events(kind="SOLW", limit=40)}

    @route("POST", "/api/sol/wallets")
    def _(m, q, b):
        addr = (b.get("address") or "").strip()
        _need(svc.SOL_RE.match(addr), "Alamat wallet Solana tidak valid (base58, 32-44 karakter)")
        db.exec("""INSERT INTO sol_watch(address,label,added_at) VALUES(?,?,?) ON CONFLICT(address) DO UPDATE SET
                   label=CASE WHEN excluded.label<>'' THEN excluded.label ELSE label END""",
                (addr, (b.get("label") or "").strip()[:60], __import__("time").time()))
        return {"ok": True}

    @route("DELETE", "/api/sol/wallets/([1-9A-HJ-NP-Za-km-z]{32,44})")
    def _(m, q, b):
        db.exec("DELETE FROM sol_watch WHERE address=?", (m.group(1),))
        return {"ok": True}

    @route("GET", "/api/labels")
    def _(m, q, b):
        from .. import labels
        return {"labels": labels.list_labels(db, (q.get("q") or [""])[0], 200), "total": db.one("SELECT COUNT(*) AS n FROM labels")["n"]}

    @route("POST", "/api/labels")
    def _(m, q, b):
        from .. import labels
        _need(labels.norm(b.get("address")), "Alamat tidak valid")
        _need(labels.clean_name(b.get("name")), "Nama label kosong")
        labels.set_label(db, b["address"], b["name"], (b.get("kind") or "other").lower(), "user")
        return {"ok": True}

    @route("POST", "/api/labels/import")
    def _(m, q, b):
        from .. import labels
        return labels.import_text(db, str(b.get("text") or "")[:600_000])

    @route("POST", "/api/labels/lookup")
    def _(m, q, b):
        from .. import labels
        a = labels.norm(b.get("address"))
        _need(a and a.startswith("0x"), "Cari ENS hanya untuk alamat EVM (0x…)")
        try:
            name = labels.ens_name(app.etherscan(), a)
        except Exception as e:  # noqa: BLE001
            raise ApiError(502, f"Pencarian ENS gagal: {e}")
        if name:
            labels.set_label(db, a, name, "ens", "ens")
        return {"ens": name}

    @route("DELETE", "/api/labels/([0-9A-Za-z]{32,44})")
    def _(m, q, b):
        from .. import labels
        labels.remove(db, m.group(1))
        return {"ok": True}

    @route("GET", "/api/logo")
    def _(m, q, b):
        from .. import logos
        g = lambda k: (q.get(k) or [""])[0]
        r = logos.get_logo(app, g("kind"), coin=g("coin"), chain=g("chain"), contract=g("contract"))
        if not r:
            raise ApiError(404, "logo tidak ada")
        return Raw(200, r[1], r[0], {"Cache-Control": "public, max-age=86400", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"})

    @route("POST", "/api/ai/thesis")
    def _(m, q, b):
        from ..analysis import thesis
        from ..clients.openai import OpenAIError
        ident = {"coin": b.get("coin"), "chain": b.get("chain"), "contract": b.get("contract")}
        try:
            if b.get("compare") and not b.get("preview"):
                return thesis.generate_compare(app, b.get("scope"), ident, b.get("lang") or "en", bool(b.get("refresh")))
            return thesis.generate(app, b.get("scope"), ident, b.get("lang") or "en", bool(b.get("preview")), bool(b.get("refresh")))
        except PermissionError as e:
            raise ApiError(400 if str(e) in ("ai_off", "ai_compare_keys") else 429, str(e))
        except ValueError as e:
            raise ApiError(400, str(e))
        except LookupError as e:
            raise ApiError(404, str(e))
        except OpenAIError as e:
            raise ApiError(502, str(e))
        except Exception as e:  # noqa: BLE001
            raise ApiError(502, f"Pembuatan thesis gagal: {type(e).__name__}")

    @route("POST", "/api/ai/test")
    def _(m, q, b):
        from ..clients.openai import OpenAIError
        c = cfg.get("ai")
        provider = (b.get("provider") or c.get("provider") or "openai")
        try:
            if provider == "anthropic":
                ids = app.anthropic().models()
                model = c.get("claude_model")
                return {"ok": True, "provider": provider, "models": len(ids), "model": model, "model_ok": model in ids, "suggest": ids[-6:][::-1], "latest": ids[-6:][::-1]}
            ids = app.openai().models()
        except OpenAIError as e:
            raise ApiError(502, str(e))
        from ..clients.openai import OpenAIClient
        latest = OpenAIClient.newest_chat(app.openai().models_detail())
        return {"ok": True, "provider": "openai", "models": len(ids), "model": c.get("model"), "model_ok": c.get("model") in ids, "suggest": latest, "latest": latest}

    @route("GET", "/api/terminal/markets")
    def _(m, q, b):
        try:
            return svc.terminal_markets(app)
        except Exception as e:  # noqa: BLE001
            raise ApiError(502, f"Data pasar gagal: {type(e).__name__}")

    @route("GET", "/api/meme/outcomes")
    def _(m, q, b):
        from ..analysis import outcomes
        return outcomes.summary(db)

    @route("GET", "/api/madeonsol/status")
    def _(m, q, b):
        cfg = app.cfg.get("madeonsol")
        return {"enabled": bool(cfg.get("enabled")), "key_set": bool(cfg.get("api_key")), **(db.kv_get("mos_status", {}) or {})}

    @route("POST", "/api/madeonsol/run")
    def _(m, q, b):
        from ..workers import madeonsol as mw
        _need(cfg.get("madeonsol.api_key"), "Isi dan simpan kunci API MadeOnSol dulu")
        try:
            return mw.process_madeonsol(app, force=True)
        except Exception as e:  # noqa: BLE001
            raise ApiError(502, str(e))

    @route("GET", "/api/rank")
    def _(m, q, b):
        from ..analysis import rank
        return rank.leaderboard(db, (q.get("platform") or ["all"])[0], (q.get("window") or ["30d"])[0], int((q.get("limit") or ["50"])[0]),
                                include_bots=(q.get("bots") or ["0"])[0] == "1")

    @route("GET", "/api/wallet-groups")
    def _(m, q, b):
        from ..analysis import walletcat
        return walletcat.groups(db, limit=int((q.get("limit") or ["60"])[0]))

    @route("GET", "/api/wallet/categories")
    def _(m, q, b):
        from ..analysis import walletcat
        return {"categories": walletcat.categories(db, (q.get("address") or [""])[0])}

    @route("GET", "/api/evm/wallets")
    def _(m, q, b):
        from .. import labels
        rows = db.q("SELECT address,chain,label,added_at,initialized FROM evm_watch ORDER BY added_at DESC")
        for r in rows:
            r["name"] = labels.name_of(db, r["address"]) or r["label"]
        return {"wallets": rows, "transfers": db.recent_events(kind="EVMW", limit=40)}

    @route("POST", "/api/evm/wallets")
    def _(m, q, b):
        from .. import labels
        raw = (b.get("address") or b.get("name") or "").strip()
        chain = int(b.get("chain") or 1)
        _need(chain in (1, 8453), "Jaringan harus Ethereum (1) atau Base (8453)")
        ens = None
        if raw.lower().endswith(".eth"):
            try:
                addr = labels.ens_address(app.etherscan(), raw)
            except Exception as e:  # noqa: BLE001
                raise ApiError(502, f"Gagal membaca ENS: {type(e).__name__}")
            _need(addr, "Nama ENS tidak ditemukan atau tidak menunjuk ke alamat")
            ens = raw.lower()
        else:
            addr = raw.lower()
            _need(re.match(r"^0x[0-9a-f]{40}$", addr), "Alamat EVM tidak valid (0x + 40 hex) dan bukan nama .eth")
        label = (b.get("label") or "").strip()[:60] or ens or ""
        db.exec("""INSERT INTO evm_watch(address,chain,label,added_at) VALUES(?,?,?,?) ON CONFLICT(address) DO UPDATE SET
                   label=CASE WHEN excluded.label<>'' THEN excluded.label ELSE label END, chain=excluded.chain""",
                (addr, chain, label, __import__("time").time()))
        if ens:
            labels.set_label(db, addr, ens, "ens", "ens")
        return {"ok": True, "address": addr, "name": ens or label}

    @route("DELETE", "/api/evm/wallets/(0x[0-9a-fA-F]{40})")
    def _(m, q, b):
        db.exec("DELETE FROM evm_watch WHERE address=?", (m.group(1).lower(),))
        return {"ok": True}

    @route("GET", "/api/narratives")
    def _(m, q, b):
        from ..analysis import narratives
        try:
            return narratives.build(svc.terminal_markets(app)["markets"])
        except Exception as e:  # noqa: BLE001
            raise ApiError(502, f"Data pasar gagal: {type(e).__name__}")

    @route("GET", "/api/terminal/market")
    def _(m, q, b):
        try:
            return svc.terminal_market(app, (q.get("coin") or [""])[0])
        except ValueError as e:
            raise ApiError(400, str(e))
        except LookupError as e:
            raise ApiError(404, str(e))
        except Exception as e:  # noqa: BLE001
            raise ApiError(502, f"Data pasar gagal: {type(e).__name__}")

    @route("GET", "/api/terminal/candles")
    def _(m, q, b):
        g = lambda k, d="": (q.get(k) or [d])[0]
        try:
            return svc.terminal_candles(app, g("coin"), g("interval", "15m"), int(g("limit", "300")))
        except ValueError as e:
            raise ApiError(400, str(e))
        except Exception as e:  # noqa: BLE001
            raise ApiError(502, f"Data grafik gagal: {type(e).__name__}")

    @route("GET", "/api/terminal/heat")
    def _(m, q, b):
        from ..analysis import terminal as T
        coin = (q.get("coin") or [""])[0]
        _need(T.valid_coin(coin), "koin tidak valid")
        hours = max(1, min(int((q.get("hours") or ["6"])[0]), 168))
        cols = max(60, min(int((q.get("cols") or ["300"])[0]), 600))
        return T.heat_series(db, coin, hours, cols)

    @route("GET", "/api/confluence")
    def _(m, q, b):
        from ..analysis import confluence
        return {"scores": confluence.all_scores(app), "track": confluence.evaluate(db)}

    @route("GET", "/api/command")
    def _(m, q, b):
        from ..analysis import command
        return command.build(app)

    @route("GET", "/api/heat")
    def _(m, q, b):
        from ..analysis import intel
        return {**intel.heat_index(db), "history": intel.record_heat(db)}

    @route("GET", "/api/intel/search")
    def _(m, q, b):
        from ..analysis import intel
        return {"results": intel.search(db, (q.get("q") or [""])[0])}

    @route("GET", "/api/intel/case")
    def _(m, q, b):
        from ..analysis import intel
        chain, contract = (q.get("chain") or [""])[0], (q.get("contract") or [""])[0].strip()
        _need(contract and chain, "chain dan contract wajib diisi")
        c = intel.case(db, chain, contract)
        _need(c, "Token belum dikenal Sonar. Pindai dulu dari halaman Solana/Pembeli Awal.", 404)
        bc = cfg.get("birdeye")
        c["map"] = {"ready": bool(bc.get("enabled") and bc.get("api_key")) and c["chain"] == "solana", "solana": c["chain"] == "solana",
                    "pages": max(1, min(int(bc.get("map_pages", 3)), 5))}
        return c

    @route("GET", "/api/intel/map")
    def _(m, q, b):
        from ..analysis import intel
        g = lambda k, d="": (q.get(k) or [d])[0]
        mint = g("contract").strip()
        _need(svc.SOL_RE.match(mint), "Peta pemegang lengkap hanya untuk token Solana (alamat mint base58)")
        r = intel.full_map(app, mint, refresh=g("refresh") == "1")
        _need(r, "Token belum dikenal Sonar. Pindai dulu.", 404)
        return r

    @route("GET", "/api/chart")
    def _(m, q, b):
        g = lambda k, d="": (q.get(k) or [d])[0]
        try:
            return svc.chart(app, g("network"), g("pool"), g("tf", "minute"), int(g("agg", "5")), int(g("limit", "120")))
        except ValueError as e:
            raise ApiError(400, str(e))
        except RuntimeError as e:
            raise ApiError(429 if str(e) == "rate_limited" else 502, str(e))
        except Exception as e:  # noqa: BLE001
            raise ApiError(502, "chart_failed")

    @route("GET", "/api/birdeye")
    def _(m, q, b):
        from ..workers import birdeye as bw
        c = cfg.get("birdeye")
        return {"enabled": bool(c.get("enabled")), "configured": bool(c.get("api_key")), "used": bw.usage(db), "budget": c.get("monthly_cu_budget"),
                "last": db.kv_get("birdeye_last", 0), "top": db.kv_get("birdeye_top", [])[:20]}

    @route("POST", "/api/birdeye/run")
    def _(m, q, b):
        from ..workers import birdeye as bw
        try:
            return bw.process_birdeye(app, force=True)
        except Exception as e:  # noqa: BLE001
            raise ApiError(502, str(e))

    @route("GET", "/api/notes")
    def _(m, q, b):
        from .. import notes
        g = lambda k: (q.get(k) or [""])[0]
        return {"notes": notes.list_notes(db, g("kind") or None, g("tag") or None, g("status") or None, g("q") or None)}

    @route("GET", "/api/note")
    def _(m, q, b):
        from .. import notes
        try:
            return {"note": notes.get(db, (q.get("kind") or [""])[0], (q.get("subject") or [""])[0])}
        except ValueError as e:
            raise ApiError(400, str(e))

    @route("POST", "/api/note")
    def _(m, q, b):
        from .. import notes
        try:
            return {"ok": True, "note": notes.set_note(db, b.get("kind"), b.get("subject"), b.get("note"), b.get("tags"), b.get("status"))}
        except ValueError as e:
            raise ApiError(400, str(e))

    @route("DELETE", "/api/note")
    def _(m, q, b):
        from .. import notes
        try:
            notes.delete(db, (q.get("kind") or [""])[0], (q.get("subject") or [""])[0])
        except ValueError as e:
            raise ApiError(400, str(e))
        return {"ok": True}

    @route("GET", "/api/export/(wallets|notes)")
    def _(m, q, b):
        from .. import notes
        fmt = (q.get("fmt") or ["csv"])[0]
        _need(fmt in ("csv", "md"), "format harus csv atau md")
        stamp = __import__("time").strftime("%Y%m%d")
        if m.group(1) == "wallets":
            rows = notes.wallet_rows(app)
            body, ctype = (notes.to_csv(rows), "text/csv; charset=utf-8") if fmt == "csv" else (notes.to_markdown(rows), "text/markdown; charset=utf-8")
        else:
            nrows = notes.list_notes(db)
            if fmt == "csv":
                flat = [{"kind": r["kind"], "subject": r["subject"], "status": r["status"], "tags": ",".join(r["tags"]), "note": r["note"]} for r in nrows]
                body, ctype = notes.to_csv(flat, ["kind", "subject", "status", "tags", "note"]), "text/csv; charset=utf-8"
            else:
                body, ctype = notes.notes_markdown(db), "text/markdown; charset=utf-8"
        return Raw(200, body.encode("utf-8"), ctype, {"Content-Disposition": f'attachment; filename="sonar-{m.group(1)}-{stamp}.{fmt}"', "Cache-Control": "no-store"})

    @route("GET", "/api/focus")
    def _(m, q, b):
        from .. import focus
        return {"focus": focus.list_focus(db)}

    @route("POST", "/api/focus")
    def _(m, q, b):
        from .. import focus
        try:
            return {"ok": True, **focus.set_focus(app, (b.get("address") or "").strip(), (b.get("label") or "").strip()[:60])}
        except ValueError as e:
            raise ApiError(400, str(e))

    @route("DELETE", "/api/focus/([0-9A-Za-z]{32,44})")
    def _(m, q, b):
        from .. import focus
        focus.unset_focus(app, m.group(1))
        return {"ok": True}

    @route("GET", "/api/devs")
    def _(m, q, b):
        return {"devs": db.q("SELECT * FROM dev_watch ORDER BY added_at DESC")}

    @route("POST", "/api/devs")
    def _(m, q, b):
        addr = (b.get("address") or "").strip().lower()
        _need(svc.ADDR_RE.match(addr), "Alamat tidak valid (0x + 40 heksadesimal)")
        db.exec("""INSERT INTO dev_watch(address,label,added_at) VALUES(?,?,?) ON CONFLICT(address) DO UPDATE SET
                   label=CASE WHEN excluded.label<>'' THEN excluded.label ELSE label END""",
                (addr, (b.get("label") or "").strip()[:60], __import__("time").time()))
        return {"ok": True}

    @route("DELETE", "/api/devs/(0x[0-9a-fA-F]{40})")
    def _(m, q, b):
        db.exec("DELETE FROM dev_watch WHERE address=?", (m.group(1).lower(),))
        return {"ok": True}

    @route("POST", "/api/tokens")
    def _(m, q, b):
        try:
            return {"token": svc.add_token(app, b.get("chain_id") or 1, (b.get("contract") or "").strip())}
        except ValueError as e:
            raise ApiError(400, str(e))

    @route("GET", r"/api/tokens/(\d+)")
    def _(m, q, b):
        d = svc.token_detail(app, int(m.group(1)))
        _need(d, "Token tidak ditemukan", 404)
        return d

    @route("POST", r"/api/tokens/(\d+)/scan")
    def _(m, q, b):
        db.exec("UPDATE tokens SET status='pending' WHERE id=?", (int(m.group(1)),))
        return {"ok": True}

    @route("DELETE", r"/api/tokens/(\d+)")
    def _(m, q, b):
        i = int(m.group(1))
        db.exec("DELETE FROM early_buyers WHERE token_id=?", (i,))
        db.exec("DELETE FROM token_dev WHERE token_id=?", (i,))
        db.exec("DELETE FROM kv WHERE key=?", (f"devstate:{i}",))
        db.exec("DELETE FROM tokens WHERE id=?", (i,))
        return {"ok": True}

    @route("GET", "/api/bedah")
    def _(m, q, b):
        try:
            return svc.bedah(app, (q.get("address") or [""])[0], (q.get("chain") or [1])[0], (q.get("contract") or [None])[0],
                            "en" if (q.get("lang") or [""])[0] == "en" else "id")
        except ValueError as e:
            raise ApiError(400, str(e))
        except Exception as e:  # kegagalan jaringan/Etherscan -> pesan jelas, bukan 500 misterius
            raise ApiError(502, f"Gagal mengambil data on-chain: {e}")

    @route("GET", "/api/config")
    def _(m, q, b):
        return cfg.public()

    @route("POST", "/api/config")
    def _(m, q, b):
        cfg.update(b)
        return cfg.public()

    @route("POST", "/api/telegram/test")
    def _(m, q, b):
        tg = app.telegram()
        _need(tg.configured, "Isi bot token dan chat id Telegram lebih dulu (lalu simpan)")
        try:
            from ..tgformat import sample
            tg.send(sample(cfg.get("telegram.lang", "id"), cfg.get("idr_rate")))
        except Exception as e:
            raise ApiError(502, str(e))
        return {"ok": True}

    return R


def make_handler(app):
    routes = build_routes(app)
    allowed_hosts = {"localhost", "127.0.0.1", "[::1]"}
    extra = app.cfg.get("host")
    if extra:
        allowed_hosts.add(extra)

    class H(BaseHTTPRequestHandler):
        server_version = "OnchainSonar/0.1"

        def log_message(self, fmt, *a):
            log.debug(fmt, *a)

        def _send(self, status, body, ctype="application/json; charset=utf-8", extra=None):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            if "Cache-Control" not in (extra or {}):
                self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status, obj):
            self._send(status, json.dumps(obj, ensure_ascii=False, default=str).encode())

        def _host_ok(self):
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0] if not (self.headers.get("Host") or "").startswith("[") \
                else (self.headers.get("Host") or "").split("]")[0] + "]"
            return host in allowed_hosts or host.startswith("192.168.") or host.startswith("10.")

        def _handle(self, method):
            try:
                if not self._host_ok():
                    return self._json(403, {"error": "Host tidak diizinkan"})
                u = urlparse(self.path)
                path, q = unquote(u.path), parse_qs(u.query)
                body = {}
                if method in ("POST", "PATCH", "DELETE") and path.startswith("/api/"):
                    origin = self.headers.get("Origin")
                    if origin and urlparse(origin).netloc != self.headers.get("Host"):
                        return self._json(403, {"error": "Origin tidak cocok"})
                    n = int(self.headers.get("Content-Length") or 0)
                    if n:
                        if "application/json" not in (self.headers.get("Content-Type") or ""):
                            return self._json(415, {"error": "Content-Type harus application/json"})
                        if n > 200_000:
                            return self._json(413, {"error": "Body terlalu besar"})
                        body = json.loads(self.rfile.read(n) or b"{}")
                    elif method == "POST" and "application/json" not in (self.headers.get("Content-Type") or ""):
                        return self._json(415, {"error": "Content-Type harus application/json"})
                if path.startswith("/api/"):
                    for mth, rx, fn in routes:
                        mm = rx.match(path)
                        if mm and mth == method:
                            res = fn(mm, q, body)
                            if isinstance(res, Raw):
                                return self._send(res.status, res.body, res.ctype, res.headers)
                            return self._json(200, res)
                    return self._json(404, {"error": "Endpoint tidak ada"})
                if method != "GET":
                    return self._json(405, {"error": "Metode tidak didukung"})
                return self._static(path)
            except ApiError as e:
                self._json(e.status, {"error": e.msg})
            except (ValueError, json.JSONDecodeError) as e:
                self._json(400, {"error": f"Permintaan tidak valid: {e}"})
            except Exception as e:  # noqa: BLE001
                log.exception("error handler")
                self._json(500, {"error": f"Kesalahan internal: {type(e).__name__}"})

        def _static(self, path):
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            if rel.startswith("static/"):
                rel = rel[len("static/"):]
            full = os.path.realpath(os.path.join(STATIC, rel))
            if not full.startswith(os.path.realpath(STATIC) + os.sep) or not os.path.isfile(full):
                return self._json(404, {"error": "Tidak ditemukan"})
            ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype.endswith("javascript"):
                ctype += "; charset=utf-8"
            with open(full, "rb") as f:
                self._send(200, f.read(), ctype)

        def do_GET(self): self._handle("GET")
        def do_POST(self): self._handle("POST")
        def do_PATCH(self): self._handle("PATCH")
        def do_DELETE(self): self._handle("DELETE")

    return H


def serve(app, host=None, port=None, block=True):
    host = host or app.cfg.get("host", "127.0.0.1")
    port = port if port is not None else app.cfg.get("port", 8787)
    httpd = SonarServer((host, port), make_handler(app))
    httpd.daemon_threads = True
    if block:
        httpd.serve_forever()
    else:
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd
