"""Konfigurasi: config.json digabung dengan DEFAULTS. Thread-safe, bisa disimpan dari UI."""
import copy
import json
import os
import tempfile
import threading

DEFAULTS = {
    "host": "127.0.0.1",
    "port": 8787,
    "db_path": "sonar.db",
    "idr_rate": 18254,
    "telegram": {
        "bot_token": "",
        "chat_id": "",
        "min_notional_usd": 500000,
        "max_per_minute": 10,
        "kirim_sinyal": True,
        "lang": "en",       # bahasa pesan Telegram: "id" atau "en"
        "thread_mode": "reply",     # update posisi paus: "reply" (pesan baru membalas pesan pertama; BERBUNYI) atau "edit" (edit satu pesan; tanpa bunyi)
        "silent_below_score": 50,   # alert paus berskor di bawah ini dikirim tanpa bunyi (0 = mati)
        "silent_below_usd": 0,      # alert paus bernilai di bawah ini dikirim tanpa bunyi (0 = mati)
        "dup_window_min": 30,       # jendela deteksi ticker kembar pada radar meme (menit)
        "kirim_sol": True,  # alert swap wallet Solana yang dipantau
        "kirim_dev": True,  # alert saat klaster wallet dev menjual/memindahkan token
        "min_quality": 0,  # 0 = semua paus; >0 = hanya alert dari paus dengan skor kualitas >= nilai ini
    },
    "github": {
        "token": "",
        "poll_seconds": 600,
        "lookback_days": 3,
        "repos": [{"repo": "BitGo/BitGoJS", "paths": ["modules/statics/src/"]}],
    },
    "etherscan": {
        "api_key": "",
        "api_keys": [],  # kunci tambahan: dirotasi otomatis (menambah laju) dan dilewati saat kena batas
        "base_url": "https://api.etherscan.io/v2/api",
        "chain_ids": [1],
        "min_interval": 0.35,
    },
    "hyperliquid": {
        "poll_seconds": 60,
        "leaderboard_refresh_seconds": 3600,
        "max_watched": 30,
        "week_pnl_min": 1000000,
        "month_pnl_min": 0,
        "account_value_min": 1000000,
        "mm_turnover_ratio": 300,
        "mm_min_positions": 12,
        "min_event_notional_usd": 25000,
        "size_change_pct": 1.0,
        "realtime": False,
        "ws_url": "wss://api.hyperliquid.xyz/ws",
        "ws_max_users": 10,
        "quality_refresh_seconds": 21600,
        "quality_batch": 10,
        "listing_poll_seconds": 300,
        "quality_lookback_days": 30,
        "quality_fill_pages": 5,
    },
    "dev": {
        "poll_seconds": 300,      # interval pemantauan klaster dev
        "track_days": 14,         # token dipantau selama N hari sejak dipindai
        "max_tokens": 15,         # maks. token dipantau sekaligus (batas API)
        "max_wallets": 40,        # maks. wallet terkait dev per token
        "min_link_pct": 0.05,     # penerima dari dev dianggap terkait bila menerima >= % suplai ini
        "min_exit_pct": 0.5,      # alert bila dev keluar >= % suplai ini sekaligus
        "max_contract_checks": 30,
    },
    "ai": {                                     # AI thesis (OpenAI milikmu). Mati secara default; hanya fakta agregat yang dikirim (lihat Pratinjau)
        "enabled": False, "provider": "openai", "api_key": "", "model": "gpt-6.2-astra", "claude_key": "", "claude_model": "claude-fable-5-2", "daily_limit": 30, "max_output_tokens": 450,   # generasi terbaru tingkat menengah (~0,4 sen/thesis); alternatif: gpt-6-luna (hemat), gpt-6.2-astra (flagship)
    },
    "terminal": {                               # halaman Terminal (Hyperliquid): perekam order book + OI
        "enabled": True, "heat_coins": ["BTC", "ETH", "SOL", "HYPE"], "heat_days": 3, "oi_top": 20, "n_sig_figs": 3,
    },
    "backup": {"enabled": True, "dir": "backups", "keep": 7, "hour": 4},     # backup DB harian (.db.gz); ganti dir ke drive lain/OneDrive untuk perlindungan nyata
    "health": {"enabled": True, "offline_gap_min": 5, "worker_fails": 5, "renotify_hours": 6},   # kabar Telegram: Sonar sempat mati / worker terus gagal
    "market_alerts": {                          # alert Telegram: harga, funding, OI, klaster likuidasi paus (butuh Telegram aktif)
        "enabled": True, "coins": ["BTC", "ETH", "SOL", "HYPE"], "price_move_pct": 5, "hour_move_pct": 3, "funding_apr": 100,
        "oi_change_pct": 8, "liq_near_pct": 5, "liq_min_usd": 5_000_000, "cooldown_min": 240, "max_per_cycle": 4, "silent": False,
        "group": True, "busy_n": 6, "busy_cooldown_x": 2.5, "digest": True, "digest_hour": 8,   # gabung alert serentak; perpanjang cooldown saat ramai; ringkasan harian jam lokal 08:00
    },
    "madeonsol": {                              # peringkat KOL Solana per PnL (kunci gratis: 200 permintaan/hari); nonaktif bawaan
        "enabled": False, "api_key": "", "limit": 50, "poll_hours": 6,
    },
    "birdeye": {                                # leaderboard wallet Solana (tier gratis Birdeye: 30.000 CU/bulan, 25 CU/panggilan)
        "enabled": False, "api_key": "", "sort_by": "realized_pnl", "interval": "7d", "limit": 50, "min_trade": 10, "min_volume_usd": 10000,
        "poll_hours": 24, "monthly_cu_budget": 25000, "map_pages": 3,   # peta pemegang: 3 halaman x 100 pemegang x 30 CU   # berhenti memanggil bila CU bulan ini hampir habis
        "label_top": 20, "track_top": 0,                # beri label N teratas; track_top > 0 = otomatis pantau swap N wallet teratas
    },
    "gmgn": {                                   # smart money/KOL feed GMGN (opsional; kunci BACA milikmu dari gmgn.ai/ai)
        "enabled": False, "api_key": "", "chains": ["sol"], "kinds": ["smartmoney", "kol"], "poll_seconds": 60, "limit": 100,
        "label_wallets": True,                  # beri label "Smart money ..."/"KOL ..." pada wallet di feed
        "cluster_min_wallets": 3, "cluster_window_min": 30, "min_trade_usd": 200,   # sinyal: >= N wallet smart money beli token sama
        "auto_watch": False,                    # otomatis pindai token yang memicu sinyal cluster
    },
    "memes": {
        "networks": ["bsc", "base", "solana"],  # jaringan GeckoTerminal yang dipantau
        "poll_seconds": 120,
        "min_liquidity_usd": 3000,              # pool di bawah ini diabaikan
        "signal_min_liquidity_usd": 25000,      # sinyal/alert hanya bila likuiditas >= ini
        "signal_min_trades_h1": 30,             # dan transaksi 1 jam >= ini
        "auto_scan": True,                      # otomatis pindai pembeli awal + klaster dev (butuh API key Etherscan)
        "auto_scan_max": 3,                     # maks. token baru dipindai per putaran
        "auto_scan_min_liquidity_usd": 10000,
        "keep_days": 7,
    },
    "solana": {
        "rpc_urls": [],                # RPC pribadi (Helius/QuickNode/Alchemy), urutan = prioritas; beralih otomatis saat kena batas laju
        "rpc_strategy": "failover",    # "failover" (urutan prioritas) atau "round_robin" (bagi beban antar endpoint)
        "rpc_url": "https://api.mainnet-beta.solana.com",  # RPC publik: selalu jadi cadangan terakhir (sangat dibatasi, 429)
        "poll_seconds": 60,          # interval pantau wallet & saldo pembuat
        "min_trade_usd": 100,        # swap wallet di bawah ini diabaikan
        "min_alert_usd": 500,        # alert Telegram untuk swap wallet >= ini
        "max_sigs_per_wallet": 10,   # maks. transaksi baru diproses per wallet per putaran
        "creator_max_pages": 3,      # halaman (x1000) tanda tangan untuk mencari pembuat token
        "bundle_max_txs": 25,        # transaksi awal token yang dianalisis untuk deteksi bundle/sniper
        "bundle_slot_window": 2,     # pembeli dalam <= N slot dari peluncuran = bundle
        "sniper_window": 10,         # pembeli dalam <= N slot = sniper
        "funding_checks": 6,         # maks. wallet bundle yang ditelusuri pendananya
        "cluster_max_wallets": 6,    # maks. wallet klaster dev (pembuat + bundle) yang dipantau saldonya
        "auto_scan": True,           # radar: pindai otomatis token Solana terbaik
        "auto_scan_max": 2,
    },
    "mm_wallets": [],
    "mm_poll_seconds": 600,
    "early_buyers": {"max_pages": 3, "top_n": 15, "min_pct_supply": 0.01, "funding_window_seconds": 86400},
    "prices": {"ETH": 3300, "BNB": 650, "POL": 0.4, "AVAX": 36, "SOL": 150},
    "workers": {"hyperliquid": True, "github": True, "mm": True, "tokens": True, "alerts": True, "dev": True, "memes": True, "solana": True},
}

SECRETS = [("telegram", "bot_token"), ("ai", "api_key"), ("ai", "claude_key"), ("gmgn", "api_key"), ("birdeye", "api_key"), ("madeonsol", "api_key"), ("github", "token"), ("etherscan", "api_key"), ("solana", "rpc_url")]
SECRET_LISTS = [("solana", "rpc_urls"), ("etherscan", "api_keys")]  # daftar rahasia: tiap entri ditutup, entri tertutup dipulihkan saat disimpan
MASK = "********"


def mask_item(x):
    """Tutup satu rahasia dalam daftar: URL -> skema://host/********, lainnya -> 4 karakter awal + ********."""
    x = str(x)
    if "://" in x:
        scheme, rest = x.split("://", 1)
        return f"{scheme}://{rest.split('/', 1)[0].split('?', 1)[0]}/{MASK}"
    return x[:4] + MASK


def _merge_known(base, patch):
    """Gabungkan patch ke base, hanya kunci yang dikenal; paksa tipe sesuai default."""
    for k, v in patch.items():
        if k not in base:
            continue
        cur = base[k]
        if isinstance(cur, dict) and isinstance(v, dict):
            _merge_known(cur, v)
        elif isinstance(cur, bool):
            base[k] = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "ya", "on")
        elif isinstance(cur, int) and not isinstance(cur, bool):
            base[k] = int(float(v))
        elif isinstance(cur, float):
            base[k] = float(v)
        elif isinstance(cur, str):
            base[k] = str(v)
        elif isinstance(cur, list) and isinstance(v, list):
            base[k] = v
        elif isinstance(cur, dict):
            pass


def _deep_update(base, over):
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_update(base[k], v)
        else:
            base[k] = v


class Config:
    def __init__(self, path=None, data=None):
        self.path = path
        self._lock = threading.RLock()
        self.data = copy.deepcopy(DEFAULTS)
        if data:
            _deep_update(self.data, data)
        elif path and os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                _deep_update(self.data, json.load(f))

    def get(self, dotted, default=None):
        with self._lock:
            cur = self.data
            for part in dotted.split("."):
                if not isinstance(cur, dict) or part not in cur:
                    return default
                cur = cur[part]
            return copy.deepcopy(cur)

    def update(self, patch, save=True):
        patch = copy.deepcopy(patch)
        for sec, key in SECRETS:  # nilai bertopeng = jangan diubah
            if isinstance(patch.get(sec), dict) and patch[sec].get(key) == MASK:
                del patch[sec][key]
        with self._lock:
            for sec, key in SECRET_LISTS:  # entri daftar yang bertopeng dipulihkan ke nilai aslinya
                if isinstance(patch.get(sec), dict) and isinstance(patch[sec].get(key), list):
                    known = {mask_item(e): e for e in self.data[sec][key]}
                    patch[sec][key] = [known.get(str(x).strip(), str(x).strip()) for x in patch[sec][key] if str(x).strip()]
            _merge_known(self.data, patch)
            if save:
                self.save()

    def save(self):
        if not self.path:
            return
        with self._lock:
            d = os.path.dirname(os.path.abspath(self.path))
            fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.path)

    def public(self):
        with self._lock:
            d = copy.deepcopy(self.data)
        for sec, key in SECRETS:
            has = bool(d[sec].get(key))
            d[sec]["configured"] = bool(d[sec].get("configured")) or has        # bagian dengan dua kunci (ai): terisi bila salah satunya ada
            d[sec][key + "_set"] = has
            d[sec][key] = MASK if has else ""
        for sec, key in SECRET_LISTS:
            d[sec][key] = [mask_item(x) for x in d[sec].get(key, [])]
        return d
