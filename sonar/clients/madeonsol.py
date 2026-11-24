"""Klien MadeOnSol (API Solana; kunci gratis 200 permintaan/hari): peringkat KOL berdasarkan PnL.

  GET https://madeonsol.com/api/v1/kol/leaderboard?period=7d|30d|90d|180d&limit=N     header: Authorization: Bearer msk_...
Alamat, header, dan parameter diambil dari SDK Python resmi mereka. BENTUK RESPONS belum terverifikasi (tidak ada kunci saat ini dibuat),
jadi normalisasi di bawah sengaja toleran terhadap beberapa nama kolom dan melaporkan bila tidak ada yang dikenali.
"""
BASE = "https://madeonsol.com"
ROW_KEYS = ("leaderboard", "kols", "data", "results", "rows", "items", "wallets")
ADDR = ("wallet", "wallet_address", "address", "pubkey", "kol_wallet", "walletAddress")
NAME = ("name", "kol_name", "kol", "label", "display_name", "username", "twitter", "handle")
PNL_USD = ("pnl_usd", "total_pnl_usd", "realized_pnl_usd", "profit_usd", "pnlUsd", "net_pnl_usd")
PNL_SOL = ("pnl_sol", "total_pnl_sol", "realized_pnl_sol", "profit_sol", "pnlSol", "net_pnl_sol", "pnl", "total_pnl")
VOL = ("volume_usd", "volume", "volume_sol", "total_volume")
WIN = ("winrate", "win_rate", "winRate")


class MadeOnSolError(Exception):
    pass


def _first(row, keys):
    for k in keys:
        if row.get(k) is not None:
            return row[k]
    return None


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def rows_of(data):
    """Daftar baris dari respons (list langsung, atau di bawah salah satu kunci umum, atau satu tingkat lebih dalam)."""
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        for k in ROW_KEYS:
            v = data.get(k)
            if isinstance(v, list):
                return [x for x in v if isinstance(x, dict)]
            if isinstance(v, dict):
                inner = rows_of(v)
                if inner:
                    return inner
    return []


def normalize(data, sol_usd=None):
    """[{address, name, pnl_usd, volume, winrate}] dari respons leaderboard. pnl_usd dihitung dari SOL dengan harga SOL bila perlu."""
    out = []
    for r in rows_of(data):
        addr = _first(r, ADDR)
        if not isinstance(addr, str) or not (32 <= len(addr) <= 44):
            continue
        usd = _num(_first(r, PNL_USD))
        if usd is None:
            sol = _num(_first(r, PNL_SOL))
            usd = sol * sol_usd if sol is not None and sol_usd else None
        if usd is None:
            continue
        name = _first(r, NAME)
        out.append({"address": addr, "name": str(name)[:40] if name else "", "pnl_usd": usd, "volume": _num(_first(r, VOL)), "winrate": _num(_first(r, WIN))})
    return out


class MadeOnSolClient:
    def __init__(self, api_key, http):
        self.api_key, self.http = api_key, http

    @property
    def configured(self):
        return bool(self.api_key)

    def leaderboard_raw(self, period="30d", limit=50):
        if not self.configured:
            raise MadeOnSolError("kunci API MadeOnSol belum diisi")
        r = self.http.get(f"{BASE}/api/v1/kol/leaderboard?period={period}&limit={int(limit)}",
                          headers={"Accept": "application/json", "Authorization": f"Bearer {self.api_key}"})
        return r.data
