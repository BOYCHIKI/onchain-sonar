"""Klien GMGN OpenAPI (hanya endpoint BACA). Sumber: kode gmgn-cli (github.com/GMGNAI/gmgn-skills) dan SKILL.md-nya.

GET https://openapi.gmgn.ai/v1/user/smartmoney?chain=sol&limit=100&timestamp=<unix detik>&client_id=<uuid>
GET https://openapi.gmgn.ai/v1/user/kol?...            header: X-APIKEY: <kunci>
Respons: {"code":0,"data":{"list":[{maker, side, base_address, base_token:{symbol}, amount_usd, is_open_or_close, timestamp,
maker_info:{name, twitter_username, tags}}]}}; galat: {"code":!=0,"error":"RATE_LIMIT_EXCEEDED","message":...}.
timestamp harus dalam +-5 detik dari server; client_id (UUID) yang diulang ditolak dalam 7 detik. Batas: leaky bucket 20/dtk, bobot 1.
Hanya IPv4. Kunci PRIVAT (Ed25519) hanya untuk trading dan SENGAJA tidak didukung di sini - Sonar tidak pernah menyimpan atau memakainya.
"""
import json
import time
import uuid

from ..net import Http, HttpError

HOST = "https://openapi.gmgn.ai"
CHAINS = {"sol": "101", "bsc": "56", "base": "8453", "eth": "1"}


class GmgnError(Exception):
    pass


class GmgnClient:
    def __init__(self, api_key, http=None, clock=time.time):
        self.api_key, self.clock = (api_key or "").strip(), clock
        self.http = http or Http(min_interval=0.3, retries=1)

    @property
    def configured(self):
        return bool(self.api_key)

    def _get(self, path, **params):
        if not self.configured:
            raise GmgnError("API key GMGN belum diisi (Pengaturan > Smart money feeds)")
        query = {**{k: v for k, v in params.items() if v is not None}, "timestamp": int(self.clock()), "client_id": str(uuid.uuid4())}
        try:
            r = self.http.get(HOST + path, params=query, headers={"X-APIKEY": self.api_key, "User-Agent": "onchain-sonar/0.1"})
        except HttpError as e:  # jangan pernah menyertakan kunci/URL berparameter di pesan galat
            body = e.body.decode("utf-8", "replace") if isinstance(e.body, bytes) else str(e.body or "")
            try:
                j = json.loads(body)
            except ValueError:
                j = {}
            if e.status in (401, 403):
                raise GmgnError(f"GMGN menolak kunci (HTTP {e.status}). Periksa API key; GMGN hanya mendukung IPv4") from None
            raise GmgnError(f"GMGN gagal (HTTP {e.status}) {j.get('error') or j.get('message') or ''}".strip()) from None
        d = r.data
        if not isinstance(d, dict) or d.get("code") != 0:
            raise GmgnError(f"GMGN: {(d or {}).get('error') or (d or {}).get('message') or 'respons tak dikenal'}") if isinstance(d, dict) else GmgnError("GMGN: respons bukan JSON")
        return d.get("data")

    def trades(self, kind, chain, limit=100):
        """kind: "smartmoney" | "kol". Mengembalikan daftar transaksi (list kosong bila tak ada)."""
        if kind not in ("smartmoney", "kol"):
            raise ValueError("kind harus smartmoney atau kol")
        if chain not in CHAINS:
            raise ValueError("chain harus salah satu dari " + "/".join(CHAINS))
        data = self._get(f"/v1/user/{kind}", chain=chain, limit=max(1, min(int(limit), 200)))
        rows = (data or {}).get("list") if isinstance(data, dict) else None
        return rows if isinstance(rows, list) else []
