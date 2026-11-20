"""Klien JSON-RPC Solana (publik atau pribadi, mis. Helius/QuickNode/Alchemy lewat `solana.rpc_url`).

Metode yang dipakai (bentuk mengikuti dokumentasi Solana RPC https://solana.com/docs/rpc):
- getAccountInfo [mint, {encoding:"jsonParsed"}] -> result.value.data.parsed.info {decimals, supply, mintAuthority, freezeAuthority}
  (bentuk ini DIVERIFIKASI pada respons nyata; null = otoritas sudah dilepas)
- getTokenLargestAccounts [mint] -> result.value [{address, amount, decimals, uiAmount}]   (maks. 20 akun token terbesar)
- getMultipleAccounts [[akun..], {encoding:"jsonParsed"}] -> value[i].data.parsed.info {owner, mint, tokenAmount{amount}}
- getSignaturesForAddress [addr, {limit, before, until}] -> [{signature, slot, err, blockTime}] (terbaru dulu)
- getTransaction [sig, {encoding:"jsonParsed", maxSupportedTransactionVersion:0}] -> {blockTime, meta{err, fee, preBalances,
  postBalances, preTokenBalances, postTokenBalances}, transaction{message{accountKeys:[{pubkey, signer}]}}}
- getTokenAccountsByOwner [owner, {mint}, {encoding:"jsonParsed"}] -> result.value[].account.data.parsed.info.tokenAmount
Catatan: RPC publik api.mainnet-beta.solana.com sangat membatasi laju (HTTP/JSON 429, terutama getTokenLargestAccounts). Saat verifikasi,
getAccountInfo berhasil sedangkan metode lain kena 429. Isi `solana.rpc_urls` dengan beberapa RPC pribadi gratis (Helius, QuickNode, Alchemy):
RpcPool beralih otomatis (failover/round-robin) saat satu endpoint kena batas laju.
"""
import re
import threading
import time
from urllib.parse import urlparse

from ..net import Http, HttpError

DEFAULT_RPC = "https://api.mainnet-beta.solana.com"
RATE_CODES = {429, -32005, -32007}  # batas laju/kuota (Alchemy/Helius 429; QuickNode -32007; umum -32005)
SKIP_HINTS = ("not available", "not supported", "upgrade", "method not found", "disabled", "unsupported")  # metode tak ada di paket gratis


class SolanaError(Exception):
    pass


class SolanaRateLimit(SolanaError):
    pass


class RpcPool:
    """Beberapa endpoint RPC dengan failover otomatis: endpoint yang kena batas laju/gagal masuk masa tunggu (cooldown, naik dua kali lipat
    tiap kegagalan beruntun, maks. 10 menit) dan panggilan langsung dialihkan ke endpoint berikutnya; sukses mereset kesehatannya.
    strategy: "failover" (urutan = prioritas) atau "round_robin" (membagi beban antar endpoint sehat). Bila SEMUA sedang cooldown, tetap dicoba
    yang paling cepat pulih (tidak pernah macet). Status per endpoint bisa dilihat lewat `status()` (URL tidak dibocorkan, hanya host)."""

    def __init__(self, urls, http=None, strategy="failover", min_interval=0.25, sleep=time.sleep, clock=time.monotonic):
        self.http = http or Http(retries=0)
        self.strategy, self.min_interval, self.sleep, self.clock = strategy, min_interval, sleep, clock
        self.urls, self.state, self._rr, self._lock = [], {}, 0, threading.Lock()
        self.configure(urls, strategy)

    def configure(self, urls, strategy=None):
        urls = list(dict.fromkeys(u.strip() for u in urls if u and u.strip()))
        with self._lock:
            self.urls = urls
            self.strategy = strategy or self.strategy
            for u in urls:  # kesehatan endpoint yang sama dipertahankan saat konfigurasi berubah
                self.state.setdefault(u, {"fails": 0, "until": 0.0, "last_error": None, "calls": 0, "ok": 0, "last_call": 0.0})
            for u in [k for k in self.state if k not in urls]:
                del self.state[u]

    def _order(self):
        now = self.clock()
        with self._lock:
            ready = [u for u in self.urls if self.state[u]["until"] <= now]
            cooling = sorted((u for u in self.urls if self.state[u]["until"] > now), key=lambda u: self.state[u]["until"])
            if self.strategy == "round_robin" and len(ready) > 1:
                k = self._rr % len(ready)
                self._rr += 1
                ready = ready[k:] + ready[:k]
        return ready + cooling

    @staticmethod
    def _scrub(text, url):
        host = urlparse(url).netloc or "rpc"
        for u in sorted({url, url.split("?")[0], url.rstrip("/")}, key=len, reverse=True):
            text = text.replace(u, host)
        return text

    def _penalize(self, url, why, base, factor=True):
        with self._lock:
            st = self.state[url]
            st["fails"] += 1
            st["last_error"] = why
            st["until"] = self.clock() + min(600.0, base * (2 ** (st["fails"] - 1) if factor else 1))

    def _ok(self, url):
        with self._lock:
            st = self.state[url]
            st["fails"], st["until"], st["last_error"] = 0, 0.0, None
            st["ok"] += 1

    def call(self, method, params, rid=1):
        if not self.urls:
            raise SolanaError("tidak ada endpoint RPC Solana (isi solana.rpc_urls atau solana.rpc_url)")
        errors, only_rate = [], True
        for url in self._order():
            st = self.state[url]
            wait = st["last_call"] + self.min_interval - self.clock()
            if wait > 0:
                self.sleep(wait)
            st["last_call"] = self.clock()
            st["calls"] += 1
            host = urlparse(url).netloc or url
            try:
                d = self.http.post(url, json_body={"jsonrpc": "2.0", "id": rid, "method": method, "params": params}).data
            except HttpError as e:
                if e.status == 429:
                    self._penalize(url, "429 batas laju", 30)
                    errors.append(f"{host}: 429")
                elif e.status in (401, 403):  # kunci salah/diblokir: tunggu lama, jangan dipukul terus
                    self._penalize(url, f"HTTP {e.status} (kunci salah/ditolak?)", 300, factor=False)
                    errors.append(f"{host}: HTTP {e.status}")
                    only_rate = False
                else:
                    msg = self._scrub(str(e), url)  # pesan galat HTTP memuat URL lengkap (berisi token): ganti dengan host saja
                    self._penalize(url, msg[:120], 10)
                    errors.append(f"{host}: {msg[:60]}")
                    only_rate = False
                continue
            if not isinstance(d, dict):
                self._penalize(url, "respons bukan JSON-RPC", 10)
                errors.append(f"{host}: respons tidak valid")
                only_rate = False
                continue
            err = d.get("error")
            if isinstance(err, dict):
                code, msg = err.get("code"), str(err.get("message") or "")
                if code in RATE_CODES:
                    self._penalize(url, f"{code} batas laju", 30)
                    errors.append(f"{host}: {code}")
                    continue
                if any(h in msg.lower() for h in SKIP_HINTS):  # metode ini tak tersedia di endpoint ini: coba yang lain, endpoint tetap sehat
                    errors.append(f"{host}: {msg[:50]}")
                    only_rate = False
                    continue
                self._ok(url)  # kesalahan permintaan (parameter salah, dll): bukan salah endpoint, jangan failover
                raise SolanaError(f"{method}: {msg}")
            self._ok(url)
            return d.get("result")
        if only_rate:
            raise SolanaRateLimit("semua RPC Solana membatasi laju (429); tambah endpoint di solana.rpc_urls (" + "; ".join(errors) + ")")
        raise SolanaError("semua RPC Solana gagal: " + "; ".join(errors))

    @staticmethod
    def hint(url):
        """Petunjuk bila URL penyedia tampak tidak lengkap (kunci/token hilang): penyebab umum galat 401."""
        p = urlparse(url)
        h, path = p.netloc.lower(), p.path.strip("/")
        if "quiknode.pro" in h and not path:
            return "URL is missing the token path: copy the full HTTP Provider URL"
        if "helius-rpc.com" in h and "api-key" not in p.query:
            return "URL is missing ?api-key=..."
        if "alchemy.com" in h and not re.search(r"v2/.+", path):
            return "URL is missing /v2/<key>"
        return None

    def status(self):
        now = self.clock()
        with self._lock:
            return [{"host": urlparse(u).netloc or u, "ok": self.state[u]["until"] <= now, "cooldown_s": max(0, round(self.state[u]["until"] - now)),
                     "fails": self.state[u]["fails"], "last_error": self.state[u]["last_error"], "calls": self.state[u]["calls"],
                     "success": self.state[u]["ok"], "hint": self.hint(u)} for u in self.urls]


class SolanaClient:
    """`rpc` boleh berupa satu URL, daftar URL, atau RpcPool bersama (dipakai app agar status failover tersimpan antar panggilan)."""

    def __init__(self, rpc=DEFAULT_RPC, http=None):
        if isinstance(rpc, RpcPool):
            self.pool = rpc
        else:
            self.pool = RpcPool([rpc] if isinstance(rpc, str) else list(rpc or [DEFAULT_RPC]), http=http, min_interval=0.0, sleep=lambda s: None)
        self._id = 0

    def _rpc(self, method, params):
        self._id += 1
        return self.pool.call(method, params, self._id)

    # ---- mint & pemegang
    def mint_info(self, mint):
        r = self._rpc("getAccountInfo", [mint, {"encoding": "jsonParsed"}])
        return self.parse_mint(r)

    @staticmethod
    def parse_mint(r):
        v = (r or {}).get("value") if isinstance(r, dict) else None
        info = ((v or {}).get("data") or {}).get("parsed", {}) if isinstance(v, dict) else {}
        if not isinstance(info, dict) or info.get("type") != "mint":
            return None
        i = info.get("info", {})
        return {"decimals": int(i.get("decimals") or 0), "supply": int(i.get("supply") or 0),
                "mint_authority": i.get("mintAuthority"), "freeze_authority": i.get("freezeAuthority")}

    def largest_accounts(self, mint):
        r = self._rpc("getTokenLargestAccounts", [mint])
        return [{"address": x["address"], "amount": int(x.get("amount") or 0)} for x in ((r or {}).get("value") or [])]

    def account_owners(self, addresses):
        """{akun_token: {owner, amount}} lewat getMultipleAccounts (maks. 100 alamat per panggilan)."""
        out = {}
        for i in range(0, len(addresses), 100):
            chunk = addresses[i:i + 100]
            r = self._rpc("getMultipleAccounts", [chunk, {"encoding": "jsonParsed"}])
            for addr, acc in zip(chunk, (r or {}).get("value") or []):
                info = (((acc or {}).get("data") or {}).get("parsed") or {}).get("info") or {}
                if info.get("owner"):
                    out[addr] = {"owner": info["owner"], "amount": int((info.get("tokenAmount") or {}).get("amount") or 0)}
        return out

    def owner_balance(self, owner, mint):
        """Saldo (unit UI) token `mint` milik `owner`, dijumlah dari semua akun tokennya."""
        r = self._rpc("getTokenAccountsByOwner", [owner, {"mint": mint}, {"encoding": "jsonParsed"}])
        tot = 0.0
        for v in (r or {}).get("value") or []:
            ta = ((((v.get("account") or {}).get("data") or {}).get("parsed") or {}).get("info") or {}).get("tokenAmount") or {}
            try:
                tot += float(ta.get("uiAmountString") or ta.get("uiAmount") or 0)
            except (TypeError, ValueError):
                pass
        return tot

    # ---- transaksi
    def signatures(self, address, limit=100, before=None, until=None):
        opt = {"limit": limit}
        if before:
            opt["before"] = before
        if until:
            opt["until"] = until
        r = self._rpc("getSignaturesForAddress", [address, opt])
        return [{"signature": s["signature"], "err": s.get("err"), "block_time": s.get("blockTime"), "slot": s.get("slot")}
                for s in (r or []) if isinstance(s, dict) and s.get("signature")]

    def transaction(self, signature):
        return self._rpc("getTransaction", [signature, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}])
