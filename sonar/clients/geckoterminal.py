"""Klien GeckoTerminal (API publik tanpa kunci; batas ~30 request/menit).

Docs: https://api.geckoterminal.com/docs/index.html  (endpoint "New Pools by Network")
  GET https://api.geckoterminal.com/api/v2/networks/{network}/new_pools?include=base_token,dex&page=1
  Bentuk (JSON:API, diverifikasi dari respons nyata): {"data":[{"id":"bsc_0x..pool","attributes":{address,name:"AAA / WBNB",
  pool_created_at,base_token_price_usd,fdv_usd,reserve_in_usd,volume_usd{h1,h24},transactions{h1{buys,sells,buyers,sellers}},
  price_change_percentage{h1}},"relationships":{base_token:{data:{id:"bsc_0x..token"}},dex:{data:{id}}}}],
  "included":[{"id":"bsc_0x..token","type":"token","attributes":{address,name,symbol}},{"id":"pancakeswap_v2","type":"dex","attributes":{name}}]}
"""
import html
import calendar
import time

from ..net import Http

BASE = "https://api.geckoterminal.com/api/v2"
# nama jaringan GeckoTerminal -> chain id (Etherscan V2)
SOLANA_CHAIN = 101  # id semu untuk Solana (bukan chain EVM)
NETWORKS = {"solana": SOLANA_CHAIN, "eth": 1, "bsc": 56, "base": 8453, "arbitrum": 42161, "optimism": 10, "polygon_pos": 137, "avax": 43114}


def _f(x, default=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def _ts(s):
    try:
        return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ"))
    except (TypeError, ValueError):
        return 0


class GeckoTerminalClient:
    def __init__(self, http=None):
        self.http = http or Http(min_interval=2.1)  # 30 req/menit

    def new_pools(self, network, page=1):
        r = self.http.get(f"{BASE}/networks/{network}/new_pools", params={"include": "base_token,dex", "page": page},
                          headers={"Accept": "application/json"})
        return self.parse_pools(r.data, network)

    def ohlcv(self, network, pool, timeframe="minute", aggregate=5, limit=120):
        """Candle OHLCV sebuah pool: GET /networks/{n}/pools/{pool}/ohlcv/{minute|hour|day}?aggregate=&limit=&currency=usd
        Respons: data.attributes.ohlcv_list = [[ts, open, high, low, close, volume], ...] (terbaru dulu, diverifikasi dari respons nyata)."""
        r = self.http.get(f"{BASE}/networks/{network}/pools/{pool}/ohlcv/{timeframe}",
                          params={"aggregate": aggregate, "limit": limit, "currency": "usd"}, headers={"Accept": "application/json"})
        d = r.data if isinstance(r.data, dict) else {}
        rows = (((d.get("data") or {}).get("attributes") or {}).get("ohlcv_list")) or []
        out = []
        for x in rows:
            if isinstance(x, list) and len(x) >= 6:
                out.append({"t": int(x[0]), "o": _f(x[1]), "h": _f(x[2]), "l": _f(x[3]), "c": _f(x[4]), "v": _f(x[5])})
        out.sort(key=lambda c: c["t"])
        return out

    def pool_price(self, network, pool):
        """Harga USD token dasar sebuah POOL (pool yang sama dengan harga awal sinyal). None bila tidak ada.
        Harga tingkat token (token_info) tidak dipakai untuk hasil sinyal: untuk token BSC/Base ia menunjuk pair lain yang mati, sehingga tampak ambruk 99.9%."""
        r = self.http.get(f"{BASE}/networks/{network}/pools/{pool}", headers={"Accept": "application/json"})
        a = (((r.data or {}).get("data") or {}).get("attributes") or {}) if isinstance(r.data, dict) else {}
        return _f(a.get("base_token_price_usd")) or None

    def token_info(self, network, address):
        """Nama/simbol token (untuk melabeli mint Solana di feed). {} bila tidak ditemukan."""
        r = self.http.get(f"{BASE}/networks/{network}/tokens/{address}", headers={"Accept": "application/json"})
        a = ((r.data or {}).get("data") or {}).get("attributes") or {} if isinstance(r.data, dict) else {}
        return {"symbol": html.unescape(a.get("symbol") or ""), "name": html.unescape(a.get("name") or ""), "price": _f(a.get("price_usd")), "image": a.get("image_url") or None}

    @staticmethod
    def parse_pools(data, network):
        data = data if isinstance(data, dict) else {}
        inc = {i.get("id"): i.get("attributes", {}) for i in data.get("included", [])}
        out = []
        for p in data.get("data", []):
            a = p.get("attributes", {})
            rel = p.get("relationships", {})
            tid = (rel.get("base_token", {}).get("data") or {}).get("id")
            tok = inc.get(tid, {})
            addr = tok.get("address") or (tid or "").split("_", 1)[-1]
            if network == "solana":  # base58 membedakan huruf besar/kecil: jangan diubah
                if not (32 <= len(addr) <= 44):
                    continue
            else:
                addr = addr.lower()
                if not addr.startswith("0x"):
                    continue
            tx = a.get("transactions", {}).get("h1", {})
            name = a.get("name") or ""
            out.append({
                "network": network, "chain_id": NETWORKS.get(network), "token": addr, "pool": a.get("address") if network == "solana" else (a.get("address") or "").lower(),
                "symbol": html.unescape(tok.get("symbol") or name.split(" / ")[0]), "name": html.unescape(tok.get("name") or ""),
                "quote": name.split(" / ")[1].split(" ")[0] if " / " in name else "",
                "dex": inc.get((rel.get("dex", {}).get("data") or {}).get("id"), {}).get("name") or "",
                "created_ts": _ts(a.get("pool_created_at")), "price": _f(a.get("base_token_price_usd")), "image": tok.get("image_url") or None,
                "fdv": _f(a.get("fdv_usd")), "liquidity": _f(a.get("reserve_in_usd")),
                "vol24": _f(a.get("volume_usd", {}).get("h24")), "buys_h1": int(tx.get("buys") or 0), "sells_h1": int(tx.get("sells") or 0),
                "buyers_h1": int(tx.get("buyers") or 0), "sellers_h1": int(tx.get("sellers") or 0),
                "chg_h1": _f(a.get("price_change_percentage", {}).get("h1")),
            })
        return out
