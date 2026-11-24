"""Klien Hyperliquid (API publik, tanpa kunci).

Docs:
- Info endpoint (POST https://api.hyperliquid.xyz/info), body {"type":"clearinghouseState","user":"0x.."}:
  https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint/perpetuals
  (bentuk respons diverifikasi lewat https://docs.chainstack.com/reference/hyperliquid-info-clearinghousestate.md)
- {"type":"allMids"} -> {"BTC":"95000.5", ...}  (docs info-endpoint, spot/umum)
- Leaderboard (GET, tanpa auth, tidak ada di docs resmi; didokumentasikan pihak ketiga):
  https://stats-data.hyperliquid.xyz/Mainnet/leaderboard
  https://web3-ethereum-defi.tradingstrategy.ai/api/hyperliquid/_autosummary_hyperliquid/eth_defi.hyperliquid.api.fetch_leaderboard
  Bentuk: {"leaderboardRows":[{"ethAddress","accountValue","displayName",
           "windowPerformances":[["day",{"pnl","roi","vlm"}],["week",..],["month",..],["allTime",..]]}]}
"""
import time

from ..net import Http

INFO_URL = "https://api.hyperliquid.xyz/info"
LEADERBOARD_URL = "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard"


def _f(x, default=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


class HyperliquidClient:
    def __init__(self, http=None):
        # batas publik 1200 bobot/menit/IP; clearinghouseState berbobot kecil -> jeda 0.12 dtk aman
        self.http = http or Http(min_interval=0.12)

    def leaderboard(self):
        r = self.http.get(LEADERBOARD_URL, headers={"Accept": "application/json"})
        return self.parse_leaderboard(r.data)

    @staticmethod
    def parse_leaderboard(data):
        rows = (data or {}).get("leaderboardRows", []) if isinstance(data, dict) else (data or [])
        out = []
        for row in rows:
            addr = (row.get("ethAddress") or "").lower()
            if not addr:
                continue
            win = {name: m for name, m in row.get("windowPerformances", [])}
            g = lambda w, k: _f(win.get(w, {}).get(k))
            out.append({
                "address": addr, "display_name": row.get("displayName") or "",
                "account_value": _f(row.get("accountValue")),
                "day_pnl": g("day", "pnl"), "week_pnl": g("week", "pnl"), "month_pnl": g("month", "pnl"),
                "alltime_pnl": g("allTime", "pnl"), "week_vlm": g("week", "vlm"), "month_vlm": g("month", "vlm"),
            })
        return out

    def clearinghouse_state_raw(self, address):
        return self.http.post(INFO_URL, json_body={"type": "clearinghouseState", "user": address}).data

    def clearinghouse_state(self, address):
        return self.parse_state(self.clearinghouse_state_raw(address))

    def meta(self, dex=None):
        """Daftar perp satu dex ({name, max_leverage, delisted, only_isolated}); dex=None = dex utama, nama = dex HIP-3."""
        body = {"type": "meta"}
        if dex:
            body["dex"] = dex
        return self.parse_meta(self.http.post(INFO_URL, json_body=body).data)

    def perp_dexs(self):
        d = self.http.post(INFO_URL, json_body={"type": "perpDexs"}).data
        return [x for x in d if isinstance(x, dict)] if isinstance(d, list) else []

    def spot_meta(self):
        return self.parse_spot(self.http.post(INFO_URL, json_body={"type": "spotMeta"}).data)

    @staticmethod
    def parse_meta(raw):
        out = []
        for u in (raw or {}).get("universe", []) if isinstance(raw, dict) else []:
            if u.get("name"):
                out.append({"name": u["name"], "max_leverage": u.get("maxLeverage"), "delisted": bool(u.get("isDelisted")),
                            "only_isolated": bool(u.get("onlyIsolated"))})
        return out

    @staticmethod
    def parse_spot(raw):
        out = []
        for t in (raw or {}).get("tokens", []) if isinstance(raw, dict) else []:
            if t.get("tokenId") and t.get("name"):
                out.append({"name": t["name"], "index": int(t.get("index") or 0), "token_id": t["tokenId"],
                            "canonical": bool(t.get("isCanonical")), "full_name": t.get("fullName"),
                            "evm_contract": ((t.get("evmContract") or {}).get("address") or "").lower() or None})
        return out

    def user_fills(self, address):
        """Riwayat fill terbaru (maks. ~2000, terbaru dulu). Dipakai untuk skor kualitas paus."""
        d = self.http.post(INFO_URL, json_body={"type": "userFills", "user": address}).data
        return self.parse_fills(d)

    @staticmethod
    def parse_fills(data):
        out = []
        for f in (data if isinstance(data, list) else []):
            out.append({
                "coin": f.get("coin"), "px": _f(f.get("px")), "sz": _f(f.get("sz")), "side": f.get("side"),
                "ts": _f(f.get("time")) / 1000.0, "dir": f.get("dir") or "", "closed_pnl": _f(f.get("closedPnl")),
                "fee": _f(f.get("fee")), "oid": f.get("oid"), "tid": f.get("tid"),
            })
        return out

    def user_fills_by_time(self, address, start_ms, end_ms=None):
        body = {"type": "userFillsByTime", "user": address, "startTime": int(start_ms)}
        if end_ms:
            body["endTime"] = int(end_ms)
        return self.parse_fills(self.http.post(INFO_URL, json_body=body).data)

    def fills_history(self, address, days=30, max_pages=5, now=None):
        """Fill selama `days` hari terakhir, berhalaman (maks. 2000 per halaman, urut naik). Untuk akun berfrekuensi tinggi
        API hanya menyimpan fill terbaru, jadi rentang yang kembali bisa jauh lebih pendek dari `days`."""
        import time as _t
        start = int(((now if now is not None else _t.time()) - days * 86400) * 1000)
        out, seen = [], set()
        for _ in range(max(1, max_pages)):
            rows = self.user_fills_by_time(address, start)
            fresh = [r for r in rows if (r.get("tid"), r["ts"]) not in seen]
            seen.update((r.get("tid"), r["ts"]) for r in fresh)
            out += fresh
            if len(rows) < 2000 or not rows:
                break
            start = int(max(r["ts"] for r in rows) * 1000)  # inklusif; duplikat dibuang lewat `seen`
        return out

    def user_funding(self, address, start_ms):
        """Riwayat funding yang dibayar/diterima akun sejak start_ms: [{ts, coin, usdc, szi, rate}] (usdc negatif = membayar)."""
        d = self.http.post(INFO_URL, json_body={"type": "userFunding", "user": address, "startTime": int(start_ms)}).data
        out = []
        for x in (d if isinstance(d, list) else []):
            dl = x.get("delta") or {}
            out.append({"ts": _f(x.get("time")) / 1000.0, "coin": dl.get("coin"), "usdc": _f(dl.get("usdc")), "szi": _f(dl.get("szi")), "rate": _f(dl.get("fundingRate"))})
        return out

    def open_orders(self, address):
        d = self.http.post(INFO_URL, json_body={"type": "openOrders", "user": address}).data
        return [{"coin": x.get("coin"), "side": "BUY" if x.get("side") == "B" else "SELL", "px": _f(x.get("limitPx")), "sz": _f(x.get("sz")),
                 "ts": _f(x.get("timestamp")) / 1000.0, "oid": x.get("oid")} for x in (d if isinstance(d, list) else [])]

    def ledger_updates(self, address, start_ms):
        """Deposit/penarikan/transfer akun sejak start_ms: [{ts, type, usdc}] (usdc negatif = keluar)."""
        d = self.http.post(INFO_URL, json_body={"type": "userNonFundingLedgerUpdates", "user": address, "startTime": int(start_ms)}).data
        out = []
        for x in (d if isinstance(d, list) else []):
            dl = x.get("delta") or {}
            usdc = _f(dl.get("usdc"))
            if dl.get("type") in ("withdraw", "withdrawal"):
                usdc = -abs(usdc)
            out.append({"ts": _f(x.get("time")) / 1000.0, "type": dl.get("type") or "", "usdc": usdc})
        return out

    def portfolio(self, address):
        return self.parse_portfolio(self.http.post(INFO_URL, json_body={"type": "portfolio", "user": address}).data)

    @staticmethod
    def parse_portfolio(data):
        """[[jendela, {accountValueHistory:[[ms,"v"]], pnlHistory:[[ms,"v"]], vlm}]] -> {jendela: {av, pnl, vlm}} (ts detik)."""
        out = {}
        for item in (data if isinstance(data, list) else []):
            try:
                name, v = item
                out[name] = {"av": [(float(t) / 1000.0, _f(x)) for t, x in v.get("accountValueHistory", [])],
                             "pnl": [(float(t) / 1000.0, _f(x)) for t, x in v.get("pnlHistory", [])], "vlm": _f(v.get("vlm"))}
            except (TypeError, ValueError, AttributeError):
                continue
        return out

    # ---- data pasar untuk halaman Terminal (info API publik; bentuk diverifikasi dari respons nyata) ----
    INTERVAL_MS = {"1m": 60_000, "3m": 180_000, "5m": 300_000, "15m": 900_000, "30m": 1_800_000, "1h": 3_600_000, "2h": 7_200_000,
                   "4h": 14_400_000, "8h": 28_800_000, "12h": 43_200_000, "1d": 86_400_000}

    def candles(self, coin, interval="15m", limit=300, end_ms=None):
        """candleSnapshot: list {t,T,s,i,o,c,h,l,v,n}; kita kembalikan [{t(detik), o,h,l,c,v}] urut naik."""
        if interval not in self.INTERVAL_MS:
            raise ValueError("interval tidak valid")
        end_ms = end_ms or int(time.time() * 1000)
        limit = max(10, min(int(limit), 1000))
        start = end_ms - self.INTERVAL_MS[interval] * limit
        raw = self.http.post(INFO_URL, json_body={"type": "candleSnapshot", "req": {"coin": coin, "interval": interval, "startTime": start, "endTime": end_ms}}).data
        out = []
        for x in raw if isinstance(raw, list) else []:
            try:
                out.append({"t": int(x["t"]) // 1000, "o": float(x["o"]), "h": float(x["h"]), "l": float(x["l"]), "c": float(x["c"]), "v": float(x["v"])})
            except (KeyError, TypeError, ValueError):
                continue
        out.sort(key=lambda c: c["t"])
        return out

    def l2_book(self, coin, n_sig_figs=3):
        """l2Book: levels=[bids[20], asks[20]] masing-masing {px,sz,n}. nSigFigs=3 melebarkan jangkauan (BTC +-3%) dengan tick lebih kasar."""
        body = {"type": "l2Book", "coin": coin}
        if n_sig_figs:
            body["nSigFigs"] = int(n_sig_figs)
        d = self.http.post(INFO_URL, json_body=body).data
        lv = (d or {}).get("levels") if isinstance(d, dict) else None
        if not (isinstance(lv, list) and len(lv) == 2):
            return {"time": 0, "bids": [], "asks": []}
        side = lambda xs: [[float(x["px"]), float(x["sz"])] for x in xs if "px" in x and "sz" in x]
        return {"time": int(d.get("time") or 0) // 1000, "bids": side(lv[0]), "asks": side(lv[1])}

    def funding_history(self, coin, start_ms):
        d = self.http.post(INFO_URL, json_body={"type": "fundingHistory", "coin": coin, "startTime": int(start_ms)}).data
        out = []
        for x in d if isinstance(d, list) else []:
            try:
                out.append({"t": int(x["time"]) // 1000, "rate": float(x["fundingRate"]), "premium": float(x.get("premium") or 0)})
            except (KeyError, TypeError, ValueError):
                continue
        return out

    def asset_ctxs(self):
        """metaAndAssetCtxs -> {coin: {funding, oi, mark, oracle, vol24, premium, prev}}; oi dalam satuan koin."""
        d = self.http.post(INFO_URL, json_body={"type": "metaAndAssetCtxs"}).data
        try:
            meta, ctx = d
            names = [u["name"] for u in meta["universe"]]
        except (TypeError, ValueError, KeyError):
            return {}
        f = lambda v: float(v) if v not in (None, "") else 0.0
        out = {}
        for n, c in zip(names, ctx):
            try:
                out[n] = {"funding": f(c.get("funding")), "oi": f(c.get("openInterest")), "mark": f(c.get("markPx")), "oracle": f(c.get("oraclePx")),
                          "vol24": f(c.get("dayNtlVlm")), "premium": f(c.get("premium")), "prev": f(c.get("prevDayPx"))}
            except (AttributeError, TypeError, ValueError):
                continue
        return out

    def all_mids(self):
        d = self.http.post(INFO_URL, json_body={"type": "allMids"}).data
        return {k: _f(v) for k, v in (d or {}).items()}

    @staticmethod
    def parse_state(raw):
        raw = raw or {}
        ms = raw.get("marginSummary", {})
        positions = []
        for ap in raw.get("assetPositions", []):
            p = ap.get("position", {})
            szi = _f(p.get("szi"))
            if szi == 0:
                continue
            lev = p.get("leverage") or {}
            liq = p.get("liquidationPx")
            positions.append({
                "coin": p.get("coin"), "szi": szi, "side": "LONG" if szi > 0 else "SHORT",
                "entry_px": _f(p.get("entryPx")), "position_value": abs(_f(p.get("positionValue"))),
                "leverage": _f(lev.get("value")), "lev_type": lev.get("type", ""),
                "liq_px": _f(liq) if liq is not None else None, "upnl": _f(p.get("unrealizedPnl")),
                "margin_used": _f(p.get("marginUsed")), "roe": _f(p.get("returnOnEquity")),
            })
        return {"account_value": _f(ms.get("accountValue")), "total_ntl": _f(ms.get("totalNtlPos")),
                "withdrawable": _f(raw.get("withdrawable")), "time": raw.get("time"), "positions": positions}
