"""Klien Helius: (1) riwayat transaksi bertipe SWAP satu dompet, (2) daftar pemegang token (DAS getTokenAccounts).
Kunci diambil dari helius.api_key atau dari URL RPC Helius yang sudah ada di solana.rpc_urls.

  GET  https://api.helius.xyz/v0/addresses/{address}/transactions?api-key=...&type=SWAP&limit=100[&before=SIG]
       (API lama dalam mode pemeliharaan, digantikan Parsed Events, tetapi masih berfungsi saat dicoba; ~1,2 dtk/halaman, 270-650 KB)
  POST https://mainnet.helius-rpc.com/?api-key=...   {"method":"getTokenAccounts","params":{"mint","limit":1000,"page":N}}   (~0,2 dtk)
DAS getTokenAccounts TIDAK terurut berdasarkan saldo; karena itu peta pemegang hanya dibuat penuh bila jumlah akun token kecil (lihat holders()).
"""
import urllib.parse

BASE = "https://api.helius.xyz"
RPC = "https://mainnet.helius-rpc.com"
MAX_ACCOUNTS = 5000          # di atas ini daftar tidak bisa diambil utuh (urutan DAS acak): kembali ke grafik RPC


class HeliusError(Exception):
    pass


def key_from_urls(urls):
    for u in urls or []:
        if "helius" in u:
            k = urllib.parse.parse_qs(urllib.parse.urlparse(u).query).get("api-key", [""])[0]
            if k:
                return k
    return ""


class HeliusClient:
    def __init__(self, api_key, http):
        self.api_key, self.http = api_key, http

    @property
    def configured(self):
        return bool(self.api_key)

    def swaps_page(self, address, before=None, limit=100):
        if not self.configured:
            raise HeliusError("kunci Helius tidak ditemukan")
        q = {"api-key": self.api_key, "type": "SWAP", "limit": int(limit)}
        if before:
            q["before"] = before
        r = self.http.get(f"{BASE}/v0/addresses/{address}/transactions?{urllib.parse.urlencode(q)}", headers={"Accept": "application/json"})
        return r.data if isinstance(r.data, list) else []

    def token_accounts(self, mint, page=1, limit=1000):
        """Satu halaman akun token sebuah mint: ({token_accounts:[{address, owner, amount}], total}, ...). amount dalam satuan mentah."""
        if not self.configured:
            raise HeliusError("kunci Helius tidak ditemukan")
        r = self.http.post(f"{RPC}/?api-key={urllib.parse.quote(self.api_key)}",
                           json_body={"jsonrpc": "2.0", "id": "sonar", "method": "getTokenAccounts", "params": {"mint": mint, "limit": int(limit), "page": int(page)}})
        d = r.data if isinstance(r.data, dict) else {}
        if d.get("error"):
            raise HeliusError(str(d["error"].get("message") if isinstance(d["error"], dict) else d["error"])[:150])
        return d.get("result") or {}

    def holders(self, mint, decimals, top=300):
        """Pemegang per DOMPET (akun token digabung per pemilik), terurut saldo terbesar, maks `top`.
        Mengembalikan {"holder": jumlah pemilik, "items": [{owner, ui_amount, usd}]}, atau None bila akun token terlalu banyak untuk diambil utuh."""
        first = self.token_accounts(mint, 1)
        total_accounts = int(first.get("total") or len(first.get("token_accounts") or []))
        if total_accounts > MAX_ACCOUNTS:
            return None
        agg, pages = {}, max(1, -(-total_accounts // 1000))
        for pg in range(1, pages + 1):
            res = first if pg == 1 else self.token_accounts(mint, pg)
            for a in res.get("token_accounts") or []:
                if a.get("owner"):
                    agg[a["owner"]] = agg.get(a["owner"], 0) + int(a.get("amount") or 0)
        scale = 10 ** int(decimals or 0)
        items = sorted(({"owner": o, "ui_amount": v / scale, "usd": None} for o, v in agg.items() if v > 0), key=lambda x: -x["ui_amount"])
        return {"holder": len(items), "items": items[:top]}
