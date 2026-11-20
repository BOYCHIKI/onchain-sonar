"""Klien Birdeye Data API (hanya yang terbuka di tier gratis "Standard"). Sumber: docs.birdeye.so (tabel akses paket, CU cost, OpenAPI).

GET https://public-api.birdeye.so/wallet/v2/leaderboard   header: X-API-KEY, x-chain: solana     (25 CU/permintaan, Standard ke atas)
param: sort_by (total_value|trade_count|volume_usd|realized_pnl|unrealized_pnl), interval (30m..90d|all_time), min_trade, min_volume_usd,
       from_value (>= 100000, bawaan 100000), limit 1..100, offset <= 10000
Respons: {"success":true,"data":[{owner,total_value,trade_count,volume_usd,realized_pnl,unrealized_pnl}]}

GET /defi/v3/token/holder?address=<mint>&mode=wallet&limit<=100&offset<=10000   (30 CU/halaman, Standard ke atas, Solana)
Respons: {"success":true,"data":{"holder":<jumlah pemegang>,"top10HoldPercent":x,"items":[{owner,amount,decimals,ui_amount,amountUsd,...}]}}

Tier gratis: 30.000 CU/bulan, 1 req/dtk (per akun, semua API digabung). Identity, Smart Money, funded-by butuh paket berbayar - TIDAK dipakai di sini.
"""
import re

from ..net import Http, HttpError

HOST = "https://public-api.birdeye.so"
SORTS = {"total_value", "trade_count", "volume_usd", "realized_pnl", "unrealized_pnl"}
INTERVALS = {"30m", "1h", "2h", "4h", "6h", "8h", "12h", "24h", "2d", "3d", "7d", "14d", "30d", "60d", "90d", "all_time"}
CU_LEADERBOARD = 25
CU_HOLDERS = 30
MINT_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


class BirdeyeError(Exception):
    pass


class BirdeyeClient:
    def __init__(self, api_key, http=None):
        self.api_key = (api_key or "").strip()
        self.http = http or Http(min_interval=1.1, retries=1)

    @property
    def configured(self):
        return bool(self.api_key)

    def _get(self, path, params):
        if not self.configured:
            raise BirdeyeError("API key Birdeye belum diisi (Pengaturan > Birdeye)")
        try:
            r = self.http.get(HOST + path, params=params, headers={"X-API-KEY": self.api_key, "x-chain": "solana", "accept": "application/json"})
        except HttpError as e:  # jangan pernah menyertakan kunci di pesan galat
            msg = {401: "kunci ditolak (periksa API key)", 403: "ditolak (kunci tak punya akses/diblokir)", 429: "rate limit (tier gratis 1 req/dtk)"}.get(e.status, f"HTTP {e.status}")
            raise BirdeyeError(f"Birdeye {msg}") from None
        d = r.data
        if not isinstance(d, dict) or not d.get("success"):
            raise BirdeyeError(f"Birdeye: {(d or {}).get('message') if isinstance(d, dict) else 'respons bukan JSON'}")
        return d.get("data")

    def leaderboard(self, sort_by="realized_pnl", interval="7d", limit=50, min_trade=10, min_volume_usd=10000, from_value=100000, offset=0):
        if sort_by not in SORTS or interval not in INTERVALS:
            raise ValueError("sort_by/interval tidak valid")
        params = {"sort_by": sort_by, "interval": interval, "limit": max(1, min(int(limit), 100)), "offset": max(0, min(int(offset), 10000)),
                  "min_trade": max(0, int(min_trade)), "min_volume_usd": max(0, float(min_volume_usd)), "from_value": max(100000, float(from_value))}
        rows = self._get("/wallet/v2/leaderboard", params)
        return [x for x in rows if isinstance(x, dict) and x.get("owner")] if isinstance(rows, list) else []

    def holders(self, mint, limit=100, offset=0):
        """Pemegang token Solana per DOMPET (mode=wallet). {"holder": jumlah total, "top10": %, "items": [{owner, ui_amount, usd}]}."""
        if not MINT_RE.match(mint or ""):
            raise ValueError("mint tidak valid")
        data = self._get("/defi/v3/token/holder", {"address": mint, "mode": "wallet", "limit": max(1, min(int(limit), 100)), "offset": max(0, min(int(offset), 10000))})
        data = data if isinstance(data, dict) else {}
        items = []
        for x in data.get("items") or []:
            try:
                items.append({"owner": x["owner"], "ui_amount": float(x.get("ui_amount") or 0), "usd": float(x.get("amountUsd") or 0)})
            except (KeyError, TypeError, ValueError):
                continue
        return {"holder": data.get("holder"), "top10": data.get("top10HoldPercent"), "items": items}
