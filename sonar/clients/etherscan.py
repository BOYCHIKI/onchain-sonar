"""Klien Etherscan API V2 (multichain, satu API key untuk semua chain lewat parameter chainid).

Docs:
- tokentx:  https://docs.etherscan.io/api-reference/endpoint/tokentx
  GET https://api.etherscan.io/v2/api?chainid=1&module=account&action=tokentx&contractaddress=..&address=..
      &startblock=0&endblock=999999999&page=1&offset=100&sort=asc&apikey=KEY
  Respons: {"status":"1","message":"OK","result":[{blockNumber,timeStamp,hash,nonce,blockHash,from,contractAddress,
            to,value,tokenName,tokenSymbol,tokenDecimal,transactionIndex,gas,gasPrice,gasUsed,...}]}
- txlist:   module=account&action=txlist (blockNumber,timeStamp,hash,from,to,value,isError,...)
  https://docs.etherscan.io/api-reference/endpoint/txlist
- tokensupply: module=stats&action=tokensupply&contractaddress=.. -> {"status":"1","result":"21265524714464"}
  https://docs.etherscan.io/api-reference/endpoint/tokensupply
- V2 FAQ: https://docs.etherscan.io/etherscan-v2/support/v2-faq
Kesalahan: status "0" + message "No transactions found" = kosong (bukan error);
status "0" + result "Max rate limit reached" = tunggu lalu ulangi. Batas tier gratis tidak tercantum jelas di docs
yang bisa saya ambil; default 0.35 dtk/request (dapat diubah di config).
"""
import time

from ..net import Http, HttpError


class EtherscanError(Exception):
    pass


class EtherscanClient:
    """`api_key` boleh satu kunci atau daftar kunci. Beberapa kunci dirotasi (round-robin) untuk menambah laju (tiap kunci punya batas
    sendiri); kunci yang kena batas laju masuk cooldown singkat dan permintaan langsung dialihkan ke kunci lain; kunci yang tidak valid
    dilewati lama. `state` (dict) dibagi antar instance agar kesehatan kunci tidak hilang."""

    def __init__(self, api_key="", base_url="https://api.etherscan.io/v2/api", http=None, min_interval=0.35,
                 sleep=time.sleep, state=None, clock=time.monotonic):
        keys = [api_key] if isinstance(api_key, str) else list(api_key or [])
        self.keys = [k for k in dict.fromkeys(k.strip() for k in keys if k and k.strip())]
        self.api_key = self.keys[0] if self.keys else ""
        self.base_url = base_url
        self.http = http or Http(min_interval=min_interval)
        self.sleep = sleep
        self.state = state if state is not None else {}
        self.clock = clock

    def _st(self, key):
        return self.state.setdefault(key, {"until": 0.0, "fails": 0, "invalid": False})

    def _pick(self):
        now = self.clock()
        ready = [k for k in self.keys if self._st(k)["until"] <= now]
        if ready:
            n = self.state.get("_rr", 0)
            self.state["_rr"] = n + 1
            return ready[n % len(ready)]
        k = min(self.keys, key=lambda x: self._st(x)["until"])  # semua cooldown: pakai yang paling cepat pulih setelah menunggu
        wait = self._st(k)["until"] - now
        if wait > 0:
            self.sleep(min(wait, 5.0))
        return k

    def _fetch(self, params):
        if not self.keys:
            raise EtherscanError("API key Etherscan belum diisi (Pengaturan atau config.json)")
        for _ in range(max(4, 2 * len(self.keys) + 2)):
            key = self._pick()
            data = self.http.get(self.base_url, params={**params, "apikey": key}).data or {}
            result = data.get("result")
            text = result.lower() if isinstance(result, str) else ""
            st = self._st(key)
            if "rate limit" in text:
                st["fails"] += 1
                st["until"] = self.clock() + 1.5 * min(st["fails"], 4)
                continue
            if "invalid api key" in text:
                st["invalid"], st["until"] = True, self.clock() + 600
                if all(self._st(k)["invalid"] for k in self.keys):
                    raise EtherscanError("Invalid API Key: semua API key Etherscan ditolak (periksa Pengaturan)")
                continue
            st["fails"], st["invalid"] = 0, False
            return data
        raise EtherscanError("Kena rate limit Etherscan berulang kali")

    def _call(self, chain_id, **params):
        data = self._fetch({"chainid": chain_id, **params})
        result = data.get("result")
        if str(data.get("status")) == "1":
            return result
        msg = str(data.get("message", ""))
        if "No transactions found" in msg or "No records found" in msg:
            return []
        raise EtherscanError(f"{msg}: {result}")

    def token_transfers(self, chain_id, contract=None, address=None, page=1, offset=1000, sort="asc",
                        startblock=0, endblock=999999999):
        if not (contract or address):
            raise ValueError("butuh contract atau address")
        p = dict(module="account", action="tokentx", page=page, offset=offset, sort=sort,
                 startblock=startblock, endblock=endblock)
        if contract:
            p["contractaddress"] = contract
        if address:
            p["address"] = address
        return self._call(chain_id, **p) or []

    def tx_list(self, chain_id, address, page=1, offset=100, sort="asc", endblock=99999999):
        return self._call(chain_id, module="account", action="txlist", address=address, startblock=0,
                          endblock=endblock, page=page, offset=offset, sort=sort) or []

    def contract_creation(self, chain_id, contract):
        """Pembuat (deployer) kontrak: module=contract&action=getcontractcreation. None bila tidak ditemukan."""
        rows = self._call(chain_id, module="contract", action="getcontractcreation", contractaddresses=contract)
        if isinstance(rows, list) and rows:
            r = rows[0]
            return {"deployer": (r.get("contractCreator") or "").lower(), "tx": r.get("txHash"),
                    "ts": int(r["timestamp"]) if str(r.get("timestamp", "")).isdigit() else None}
        return None

    def is_contract(self, chain_id, address):
        """True bila alamat berisi kode (pool/router/kontrak), False bila EOA. Memakai proxy eth_getCode (bentuk JSON-RPC)."""
        data = self._fetch({"chainid": chain_id, "module": "proxy", "action": "eth_getCode", "address": address, "tag": "latest"})
        code = data.get("result")
        if not isinstance(code, str) or not code.startswith("0x"):
            raise EtherscanError(f"eth_getCode gagal: {data.get('message') or code}")
        return len(code) > 2

    def eth_call(self, chain_id, to, data):
        """Panggilan baca kontrak (proxy eth_call). Mengembalikan hex hasil ("0x...")."""
        r = self._fetch({"chainid": chain_id, "module": "proxy", "action": "eth_call", "to": to, "data": data, "tag": "latest"}).get("result")
        if not isinstance(r, str) or not r.startswith("0x"):
            raise EtherscanError(f"eth_call gagal: {r}")
        return r

    def token_supply(self, chain_id, contract):
        return int(self._call(chain_id, module="stats", action="tokensupply", contractaddress=contract))

    def all_token_transfers(self, chain_id, contract, max_pages=3, offset=1000):
        out = []
        for page in range(1, max_pages + 1):
            rows = self.token_transfers(chain_id, contract=contract, page=page, offset=offset, sort="asc")
            out.extend(rows)
            if len(rows) < offset:
                break
        return out
