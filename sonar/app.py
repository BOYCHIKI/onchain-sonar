"""Konteks aplikasi: config + DB + klien (dengan transport yang bisa disuntik untuk tes/demo) + worker."""
import logging
import threading
import time

from .clients.etherscan import EtherscanClient
from .clients.geckoterminal import GeckoTerminalClient
from .clients.github import GitHubClient
from .clients.gmgn import GmgnClient
from .clients.anthropic import AnthropicClient
from .clients.openai import OpenAIClient
from .clients.hyperliquid import HyperliquidClient
from .clients.solana import RpcPool, SolanaClient
from .clients.telegram import TelegramClient
from .net import Http

log = logging.getLogger("sonar")
NATIVE = {101: "SOL", 1: "ETH", 8453: "ETH", 10: "ETH", 42161: "ETH", 56: "BNB", 137: "POL", 43114: "AVAX"}


class App:
    def __init__(self, cfg, db, transport=None):
        self.cfg, self.db, self.transport = cfg, db, transport
        self.workers = []
        self.state_lock = threading.Lock()
        self.started = time.time()
        sleep = (lambda s: None) if transport is not None else time.sleep
        mk = lambda **kw: Http(transport=transport, sleep=sleep, **kw)
        self._hl = HyperliquidClient(mk(min_interval=0.0 if transport else 0.12))
        self._gh_http = mk(min_interval=0.0 if transport else 0.5)
        self._gh = None
        self._es_http = mk(min_interval=0.0 if transport else cfg.get("etherscan.min_interval", 0.35))
        self._openai_http = mk(min_interval=0.0 if transport else 0.5, retries=1, timeout=90)
        self._anthropic_http = mk(min_interval=0.0 if transport else 0.5, retries=1, timeout=90)
        self._gmgn_http = mk(min_interval=0.0 if transport else 0.3, retries=1)
        self._tg_http = mk(min_interval=0.0 if transport else 1.1, retries=2)
        self._helius_http = mk(min_interval=0.0 if transport else 0.6, retries=1, timeout=60)
        self._mos_http = mk(min_interval=0.0 if transport else 1.0, retries=1)
        self._ds_http = mk(min_interval=0.0 if transport else 0.25, retries=1)
        self._bs_http = mk(min_interval=0.0 if transport else 1.0, retries=1)
        self._gt = GeckoTerminalClient(mk(min_interval=0.0 if transport else 2.1))
        self._sol_pool = RpcPool([], http=Http(transport=transport, sleep=sleep, retries=0), min_interval=0.0 if transport else 0.25, sleep=sleep)
        self._es_state = {}  # kesehatan tiap API key Etherscan (dipakai bersama antar panggilan)
        self._etags = {}
        self.mids, self.mids_ts = {}, 0.0  # harga tengah terbaru semua koin (diisi worker hl-poll)

    def hyperliquid(self):
        return self._hl

    def solana_urls(self):
        """Endpoint RPC efektif: rpc_urls pribadi (prioritas) lalu rpc_url (publik) sebagai cadangan terakhir, tanpa duplikat."""
        urls = [*self.cfg.get("solana.rpc_urls", []), self.cfg.get("solana.rpc_url")]
        return list(dict.fromkeys(u.strip() for u in urls if u and u.strip()))

    def solana(self):
        self._sol_pool.configure(self.solana_urls(), self.cfg.get("solana.rpc_strategy", "failover"))
        return SolanaClient(self._sol_pool)

    def geckoterminal(self):
        return self._gt

    def github(self):
        return GitHubClient(self.cfg.get("github.token", ""), http=self._gh_http, etag_store=self._etags)

    def etherscan_keys(self):
        ks = [self.cfg.get("etherscan.api_key", ""), *self.cfg.get("etherscan.api_keys", [])]
        return list(dict.fromkeys(k.strip() for k in ks if k and k.strip()))

    def solana_status(self):
        self._sol_pool.configure(self.solana_urls(), self.cfg.get("solana.rpc_strategy", "failover"))
        return self._sol_pool.status()

    def etherscan_status(self):
        now = time.monotonic()
        out = []
        for k in self.etherscan_keys():
            st = self._es_state.get(k, {"until": 0.0, "fails": 0, "invalid": False})
            out.append({"key": "…" + k[-4:], "ok": st["until"] <= now and not st["invalid"], "cooldown_s": max(0, round(st["until"] - now)),
                        "fails": st["fails"], "invalid": st["invalid"]})
        return out

    def etherscan(self):
        keys = self.etherscan_keys()
        # tiap key punya batas laju sendiri: dengan N key, jeda antar-permintaan boleh N kali lebih rapat
        self._es_http.min_interval = 0.0 if self.transport else float(self.cfg.get("etherscan.min_interval", 0.35)) / max(1, len(keys))
        return EtherscanClient(keys, self.cfg.get("etherscan.base_url"), http=self._es_http,
                               sleep=(lambda s: None) if self.transport else time.sleep, state=self._es_state)

    def telegram(self):
        return TelegramClient(self.cfg.get("telegram.bot_token", ""), self.cfg.get("telegram.chat_id", ""),
                              http=self._tg_http)

    def dexscreener(self):
        from .clients.dexscreener import DexScreenerClient
        return DexScreenerClient(self._ds_http)

    def helius_key(self):
        """Kunci Helius: helius.api_key, atau diambil dari URL RPC Helius di solana.rpc_urls."""
        from .clients.helius import key_from_urls
        return self.cfg.get("helius.api_key", "") or key_from_urls(self.cfg.get("solana.rpc_urls", []))

    def helius(self):
        from .clients.helius import HeliusClient
        return HeliusClient(self.helius_key(), self._helius_http)

    def openai(self):
        return OpenAIClient(self.cfg.get("ai.api_key", ""), http=self._openai_http)

    def anthropic(self):
        return AnthropicClient(self.cfg.get("ai.claude_key", ""), http=self._anthropic_http)

    def gmgn(self):
        return GmgnClient(self.cfg.get("gmgn.api_key", ""), http=self._gmgn_http)

    def telegram_poll(self):
        """Klien khusus long-polling (Http sendiri, tanpa throttle/retry) agar tidak menghambat pengiriman alert."""
        mk = Http(transport=self.transport, sleep=(lambda s: None) if self.transport is not None else time.sleep, retries=0, timeout=40)
        return TelegramClient(self.cfg.get("telegram.bot_token", ""), self.cfg.get("telegram.chat_id", ""), http=mk)

    def native_price(self, chain_id):
        sym = NATIVE.get(int(chain_id), "ETH")
        mids = self.db.kv_get("mids", {})
        return float(mids.get(sym) or self.cfg.get(f"prices.{sym}", 0) or 0), sym

    def start_workers(self):
        from .workers import build_workers
        self.workers = build_workers(self)
        for w in self.workers:
            w.start()

    def stop_workers(self):
        for w in self.workers:
            w.stop()
