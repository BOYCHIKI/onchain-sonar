"""AI thesis: ringkasan pengamatan dari FAKTA yang sudah dikumpulkan Sonar, ditulis oleh model OpenAI milikmu (opt-in).

Privasi: yang dikirim hanya angka/ringkasan agregat. TIDAK dikirim: alamat wallet, label pribadimu, nama token (bisa berisi teks berbahaya),
kunci/token apa pun. Pratinjau (`preview`) menampilkan PERSIS isi pesan sebelum apa pun dikirim.
Keluaran dipaksa berformat JSON dan dibersihkan; prompt melarang saran beli/jual/target harga. Hasilnya tetap bisa keliru: bukan saran finansial."""
import hashlib
import json
import re
import time

from .. import market_alerts, services
from . import confluence, intel, terminal as T

SAFE_SYM = re.compile(r"[^A-Za-z0-9._-]")
LANG = {"id": "Indonesian", "en": "English"}

SYSTEM = (
    "You are a careful on-chain and market-structure analyst. You receive ONE JSON object of FACTS collected by a personal tracker. Rules: "
    "use only the facts provided and never invent numbers; do NOT give buy/sell/hold advice, price targets or predictions; describe what the data "
    "suggests, how uncertain it is, and what would change the picture; point out important data gaps; be concise and concrete. "
    "When history_24h is present, describe the TREND over the last day rather than only the latest snapshot. The tracker's own confluence score is "
    "an experimental heuristic: treat it as one more fact (mention agreement or disagreement between factors), never as ground truth. "
    "Respond with a single JSON object with exactly these keys: "
    '"summary" (string, max 2 sentences), "observations" (array of up to 4 short strings), "risks" (array of up to 3 short strings), '
    '"watch" (array of up to 3 short strings naming concrete data points to monitor), "confidence" ("low"|"medium"|"high"), '
    '"data_gaps" (array of up to 3 short strings). Keep the whole answer under 170 words. Write every string in {language}.')


def _r(x, n=2):
    return None if x is None else round(float(x), n)


def history_24h(app, coin, now):
    """Tren 24 jam dari rekaman Sonar, diringkas ~tiap 4 jam (agregat saja): harga, OI, funding."""
    rows = app.db.q("SELECT ts, oi_usd, funding, mark FROM oi_hist WHERE coin=? AND ts>=? ORDER BY ts", (coin, now - 24 * 3600))
    if len(rows) < 2:
        return None
    buckets = {}
    for r in rows:
        buckets[int((now - r["ts"]) // (4 * 3600))] = r                         # sampel terakhir per ember 4 jam
    if len(buckets) < 2:                                                       # satu titik bukan tren
        return None
    return [{"hours_ago": round((now - r["ts"]) / 3600, 1), "price": r["mark"], "open_interest_usd": _r(r["oi_usd"], 0), "funding_apr_pct": round(r["funding"] * 24 * 365 * 100)}
            for _, r in sorted(buckets.items(), reverse=True)]


def confluence_context(app, coin, now):
    """Skor konfluensi Sonar saat ini, arah 24 jam terakhir, jumlah alert, dan jejak rekam (jujur: sampel kecil disebutkan)."""
    sc = confluence.score(app, coin, now)
    out = {}
    if sc:
        out["now"] = {"bias": sc["bias"], "label": sc["label"], "conviction_pct": sc["conviction"], "factors_available_pct": sc["coverage"],
                      "factors": [{"id": f["id"], "signal": f["s"]} for f in sc["factors"]]}
    rec = [r for r in app.db.kv_get(confluence.HIST_KEY, []) if r[1] == coin and r[0] >= now - 24 * 3600]
    if rec:
        out["recorded_bias_24h"] = [{"hours_ago": round((now - r[0]) / 3600, 1), "bias": r[2]} for r in rec[-6:]]
    log = app.db.kv_get(market_alerts.LOG_KEY, {})
    out["alerts_sent_24h"] = sum(1 for k, v in log.items() if now - v < 86400 and k.split(":")[1:2] == [coin])
    ev = confluence.evaluate(app.db, now)
    h24 = ev["horizons"].get("24") or {}
    out["track_record_24h"] = {"samples": h24.get("n", 0), "same_direction_pct": h24.get("hit_rate")} if h24.get("n") else {"samples": 0}
    return out


def context_market(app, coin, now=None):
    now = now or time.time()
    m = services.terminal_market(app, coin)
    hist = [h for h in m["oi_history"] if h["t"] >= now - 24 * 3600]
    oi_chg = (hist[-1]["oi_usd"] / hist[0]["oi_usd"] - 1) * 100 if len(hist) >= 2 and hist[0]["oi_usd"] else None
    fh = m["funding_history"][-24:]
    fund_avg = sum(x["rate"] for x in fh) / len(fh) * 24 * 365 * 100 if fh else None
    liq = m["liq"]
    near = lambda side, rev: sorted([{"price_offset_pct": _r((((b["lo"] + b["hi"]) / 2) / m["mark"] - 1) * 100, 1), "usd": _r(b[side], 0)} for b in liq["bins"] if b[side] > 0],
                                    key=lambda x: abs(x["price_offset_pct"]))[:3]
    snap = app.db.one("SELECT bids, asks, mid FROM l2_snaps WHERE coin=? ORDER BY ts DESC LIMIT 1", (coin,))
    book = None
    if snap:
        bid = sum(p * s for p, s in json.loads(snap["bids"]))
        ask = sum(p * s for p, s in json.loads(snap["asks"]))
        book = {"bid_depth_usd_top20": _r(bid, 0), "ask_depth_usd_top20": _r(ask, 0), "bid_share_pct": _r(bid / (bid + ask) * 100, 1) if bid + ask else None}
    try:
        cs = services.terminal_candles(app, coin, "1h", 24)["candles"]
        rng = {"high_24h": max(c["h"] for c in cs), "low_24h": min(c["l"] for c in cs)} if cs else None
    except Exception:  # noqa: BLE001 - candle hanya pelengkap
        rng = None
    w = m["whales"]
    tot = w["long_usd"] + w["short_usd"]
    gaps = ["Peta likuidasi & posisi paus hanya mencakup wallet yang dipantau Sonar, bukan seluruh pasar."]
    if not book:
        gaps.append("Order book belum direkam untuk koin ini.")
    if oi_chg is None:
        gaps.append("Riwayat OI 24 jam belum cukup.")
    hist24 = history_24h(app, coin, now)
    if hist24 is None:
        gaps.append("Riwayat 24 jam belum cukup untuk membaca tren.")
    conf = confluence_context(app, coin, now)
    if not conf.get("now") or (conf["track_record_24h"].get("samples") or 0) < 20:
        gaps.append("Skor konfluensi bersifat eksperimental dan jejak rekamnya belum cukup untuk menilai ketepatannya.")
    return {"scope": "perp_market", "history_24h": hist24, "sonar_confluence": conf, "asset": SAFE_SYM.sub("", coin)[:16], "mark_price": m["mark"], "change_24h_pct": m["chg24"], "range_24h": rng,
            "funding_apr_pct_now": m["apr"], "funding_apr_pct_avg_24h": _r(fund_avg, 1), "premium_pct": _r(m["premium"] * 100, 3),
            "open_interest_usd": _r(m["oi_usd"], 0), "open_interest_change_24h_pct": _r(oi_chg, 1), "volume_24h_usd": _r(m["vol24"], 0),
            "tracked_whales": {"long_usd": _r(w["long_usd"], 0), "short_usd": _r(w["short_usd"], 0), "n_long": w["n_long"], "n_short": w["n_short"],
                               "long_share_pct": _r(w["long_usd"] / tot * 100, 1) if tot else None},
            "whale_liquidations_nearest": {"longs_below_price": near("long_usd", False), "shorts_above_price": near("short_usd", True)},
            "recorded_orderbook_snapshot": book, "data_gaps": gaps}


def context_token(app, chain, contract):
    c = intel.case(app.db, chain, contract)
    if not c:
        raise LookupError("token belum dikenal Sonar")
    m = c.get("market") or {}
    age = (time.time() - m["created_ts"]) / 3600 if m.get("created_ts") else None
    types = {}
    for t in c["timeline"]:
        types[t["type"]] = types.get(t["type"], 0) + 1
    gaps = ["Skor risiko adalah heuristik dari pola on-chain, bukan bukti niat."]
    if not m:
        gaps.append("Data pool/likuiditas tidak tersedia.")
    if c["status"] != "done":
        gaps.append("Pemindaian token belum selesai; bukti belum lengkap.")
    return {"scope": "token", "symbol": SAFE_SYM.sub("", c.get("symbol") or "")[:12], "chain": str(c["chain"]),
            "risk_score": c["verdict"]["score"], "risk_level": c["verdict"]["level"],
            "market": {"liquidity_usd": _r(m.get("liquidity"), 0), "fdv_usd": _r(m.get("fdv"), 0), "volume_24h_usd": _r(m.get("vol24"), 0),
                       "buys_1h": m.get("buys_h1"), "sells_1h": m.get("sells_h1"), "price_change_1h_pct": _r(m.get("chg_h1"), 1), "pool_age_hours": _r(age, 1)} if m else None,
            "indicators": [{"id": i["id"], "severity": i["severity"], "numbers": i.get("p", []), "wallets_involved": len(i.get("evidence", []))} for i in c["indicators"]],
            "graph": {"wallet_nodes": len(c["graph"]["nodes"]), "links": len(c["graph"]["edges"])}, "recent_event_types": types, "data_gaps": gaps}


def build_messages(ctx, lang="en"):
    return [{"role": "system", "content": SYSTEM.replace("{language}", LANG.get(lang, "English"))},
            {"role": "user", "content": "FACTS (JSON):\n" + json.dumps(ctx, ensure_ascii=False, separators=(",", ":"))}]


def clean(text):
    """Keluaran model -> struktur aman untuk UI: kunci tetap, panjang dibatasi, tipe dipaksa."""
    try:
        d = json.loads(text)
        if not isinstance(d, dict):
            raise ValueError
    except ValueError:
        m = re.search(r"\{.*\}", text or "", re.S)
        try:
            d = json.loads(m.group(0)) if m else {}
        except ValueError:
            d = {}
    s = lambda v, n: (v if isinstance(v, str) else "")[:n]
    arr = lambda v, k, n: [s(x, 240) for x in (v if isinstance(v, list) else [])[:k] if isinstance(x, str) and x.strip()]
    out = {"summary": s(d.get("summary"), 700), "observations": arr(d.get("observations"), 5, 240), "risks": arr(d.get("risks"), 4, 240),
           "watch": arr(d.get("watch"), 4, 240), "confidence": d.get("confidence") if d.get("confidence") in ("low", "medium", "high") else "low",
           "data_gaps": arr(d.get("data_gaps"), 5, 240)}
    if not out["summary"] and not out["observations"]:
        out["summary"] = (text or "")[:700]
    return out


def _day(now):
    return time.strftime("%Y-%m-%d", time.gmtime(now))


def used_today(db, now=None):
    return db.kv_get("ai_calls:" + _day(now or time.time()), 0)


def generate(app, scope, ident, lang="en", preview=False, refresh=False, now=None, provider=None):
    """ident: {"coin"} atau {"chain","contract"}. Mengembalikan dict hasil; melempar PermissionError('ai_off'|'ai_limit') / ValueError / LookupError."""
    from ..clients.openai import OpenAIError  # noqa: F401  (agar pemanggil bisa menangkapnya)
    now = now or time.time()
    cfg, db = app.cfg.get("ai"), app.db
    provider = "anthropic" if (provider or cfg.get("provider")) == "anthropic" else "openai"
    api_key = cfg.get("claude_key") if provider == "anthropic" else cfg.get("api_key")
    if not preview and not (cfg.get("enabled") and api_key):                  # pratinjau boleh tanpa kunci: untuk memeriksa data SEBELUM mengaktifkan AI
        raise PermissionError("ai_off")
    lang = lang if lang in LANG else "en"
    if scope == "market":
        coin = ident.get("coin") or ""
        if not T.valid_coin(coin):
            raise ValueError("koin tidak valid")
        ctx, key = context_market(app, coin, now), f"ai:m:{coin}:{lang}:{provider}"
    elif scope == "token":
        ctx, key = context_token(app, ident.get("chain"), ident.get("contract") or ""), f"ai:t:{ident.get('chain')}:{ident.get('contract')}:{lang}:{provider}"
    else:
        raise ValueError("scope tidak valid")
    msgs = build_messages(ctx, lang)
    model = (cfg.get("claude_model") or "claude-fable-5-2") if provider == "anthropic" else (cfg.get("model") or "gpt-6.2-astra")
    if preview:
        return {"preview": True, "provider": provider, "model": model, "messages": msgs, "chars": sum(len(m["content"]) for m in msgs)}
    hit = db.kv_get(key)
    if hit and not refresh and now - hit["ts"] < 1800 and hit.get("model") == model:
        return {"thesis": hit["thesis"], "model": model, "cached": True, "generated_at": hit["ts"], "used": used_today(db, now), "limit": cfg.get("daily_limit", 30)}
    if used_today(db, now) >= int(cfg.get("daily_limit", 30)):
        raise PermissionError("ai_limit")
    r = (app.anthropic() if provider == "anthropic" else app.openai()).chat(model, msgs, int(cfg.get("max_output_tokens", 450)))
    db.kv_set("ai_calls:" + _day(now), used_today(db, now) + 1)
    thesis = clean(r["text"])
    db.kv_set(key, {"ts": now, "thesis": thesis, "model": model})
    return {"thesis": thesis, "provider": provider, "model": r["model"], "cached": False, "generated_at": now, "used": used_today(db, now), "limit": cfg.get("daily_limit", 30),
            "usage": r["usage"]}


def generate_compare(app, scope, ident, lang="en", refresh=False, now=None):
    """Mode bandingkan: thesis yang sama dari GPT dan Claude berdampingan (2 panggilan, keduanya dihitung ke batas harian).
    Satu sisi gagal/terbatas tidak menggagalkan sisi lain: galat per sisi dikembalikan di `errors`."""
    cfg = app.cfg.get("ai")
    if not cfg.get("enabled"):
        raise PermissionError("ai_off")
    if not (cfg.get("api_key") and cfg.get("claude_key")):
        raise PermissionError("ai_compare_keys")
    out, errors = {}, {}
    for prov in ("openai", "anthropic"):
        try:
            out[prov] = generate(app, scope, ident, lang, False, refresh, now, provider=prov)
        except (ValueError, LookupError):
            raise                                                    # masukan tidak valid: sama untuk kedua sisi
        except PermissionError as e:
            errors[prov] = str(e)
        except Exception as e:  # noqa: BLE001 - galat klien sudah dibersihkan dari kunci
            errors[prov] = str(e) or type(e).__name__
    if not out:
        if all(v == "ai_limit" for v in errors.values()):
            raise PermissionError("ai_limit")
        raise ValueError("; ".join(f"{k}: {v}" for k, v in errors.items()))
    return {"compare": True, "results": out, "errors": errors}
