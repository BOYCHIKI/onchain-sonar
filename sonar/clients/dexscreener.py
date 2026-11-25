"""Klien DexScreener (API publik tanpa kunci): harga banyak POOL sekaligus.

  GET https://api.dexscreener.com/latest/dex/pairs/{chainId}/{pool1,pool2,...}   (hingga 30 alamat pool)
Harga HARUS diambil dari pool yang sama dengan harga awal sinyal. Percobaan pertama memakai /tokens/v1/{chain}/{token} dan terbukti keliru: untuk
token BSC/Base endpoint itu mengembalikan pair lain yang sudah mati (likuiditas ~0) sehingga hasil sinyal tampak ambruk 99.9%. Karena itu pencocokan
dilakukan lewat alamat pool, bukan alamat token. Diperiksa langsung: harga DexScreener dan GeckoTerminal untuk pool yang sama selisih < 1%.
Tidak punya daftar "pair terbaru" dan tidak punya jumlah pembeli unik, jadi hanya dipakai untuk harga, bukan penemuan token.
"""
BASE = "https://api.dexscreener.com"
MAX_BATCH = 30
# nama jaringan GeckoTerminal (dipakai Sonar) -> chainId DexScreener
CHAINS = {"solana": "solana", "eth": "ethereum", "bsc": "bsc", "base": "base", "arbitrum": "arbitrum", "optimism": "optimism",
          "polygon_pos": "polygon", "avax": "avalanche"}


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


class DexScreenerClient:
    def __init__(self, http):
        self.http = http

    def pool_prices(self, network, pools):
        """{pool (huruf kecil): harga USD token dasar pool itu} untuk pool yang ditemukan. Pool yang tidak dikenal tidak muncul di hasil."""
        chain = CHAINS.get(network)
        if not chain or not pools:
            return {}
        out = {}
        for i in range(0, len(pools), MAX_BATCH):
            chunk = pools[i:i + MAX_BATCH]
            r = self.http.get(f"{BASE}/latest/dex/pairs/{chain}/{','.join(chunk)}", headers={"Accept": "application/json"})
            data = r.data if isinstance(r.data, dict) else {}
            for p in data.get("pairs") or []:
                px = _f(p.get("priceUsd"))
                if p.get("pairAddress") and px and px > 0:
                    out[p["pairAddress"].lower()] = px
        return out
