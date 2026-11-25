# Onchain Sonar

Pelacak **smart money on-chain** pribadi, jalan di laptop Linux sendiri. Tanpa dependensi pihak ketiga:
backend Python 3.11+ (hanya stdlib), frontend HTML/CSS/JS murni (tanpa CDN, tanpa build).
Tampilan terminal gelap, teks Bahasa Indonesia, nilai dalam USD dan IDR.

> **Bukan saran finansial.** Alat ini hanya menampilkan data publik. Keputusan dan risikonya milik Anda sepenuhnya.

![Beranda](docs/beranda.png)

## Apa yang dilakukan

| Lapisan | Fungsi |
|---|---|
| 1. **Paus Hyperliquid** (inti) | Ambil leaderboard, saring dompet (PnL minggu, PnL bulan, nilai akun), tandai (bukan buang) dompet yang mirip bot market-maker, polling `clearinghouseState` tiap N detik, bandingkan posisi dan keluarkan event **OPEN / INCREASE / REDUCE / CLOSE / FLIP** berisi koin, sisi, ukuran, notional USD, entry, leverage, harga likuidasi, uPnL. Ada **konsensus paus**: total long vs short per koin. |
| 2. **Radar sinyal pra-listing** | Pantau repo GitHub (default `BitGo/BitGoJS`, folder `modules/statics/src/`) untuk PR/commit yang menambah definisi koin/token; ekstrak ticker, nama, kontrak, chain. Plus daftar wallet market-maker EVM: token baru yang mereka sentuh memicu sinyal (Etherscan V2). |
| 3. **Pembeli awal** | Untuk token EVM (kontrak + chain): ambil transfer paling awal, peringkat pembeli menurut % suplai dan kecepatan beli, telusuri **satu lompatan** sumber dana ("dana masuk -> jadi TOKEN dalam 35 dtk"), kelompokkan dompet yang didanai sumber yang sama. |
| 4. **Bedah wallet** | Kartu cerita satu dompet: sumber dana -> beli -> pegang -> jual, dengan angka. Teks berbasis template (tanpa LLM). |

Alert **Telegram** untuk event di atas ambang notional (dengan dedupe dan batas laju).

## Struktur

```
sonar.py                 titik masuk (server web + worker)
config.example.json      salin ke config.json
sonar/
  config.py net.py db.py fmt.py texts.py services.py app.py fixtures.py demo.py
  clients/   hyperliquid.py github.py etherscan.py telegram.py ws.py     (1 modul per sumber data)
  analysis/  positions.py github_extract.py early_buyers.py wallet_story.py
  workers/   hl.py hl_ws.py github.py(+MM) tokens.py alerts.py base.py
  web/       server.py (http.server, API JSON + file statis)
static/      index.html style.css app.js                           (SPA, routing hash)
tests/       test_*.py + fixtures/ (JSON bentuk API asli)
tools/make_fixtures.py   pembuat fixture deterministik
deploy/onchain-sonar.service  unit systemd (user)
docs/        screenshot
```

## Pasang dan jalankan

Kebutuhan: Python 3.11+ (cek `python3 --version`). Tidak ada `pip install`.

```bash
cd onchain-sonar
cp config.example.json config.json     # lalu isi kunci yang diperlukan (semuanya opsional)
python3 sonar.py                       # dashboard: http://localhost:8787
```

Coba tanpa jaringan (data contoh dari fixture, worker dimatikan):

```bash
python3 sonar.py --demo
```

Opsi: `--port 9000`, `--host 127.0.0.1`, `--config /path/config.json`, `--no-workers`, `-v`.
Server **hanya mendengarkan localhost** secara default (tanpa autentikasi, jangan diekspos ke internet).
Permintaan POST/PATCH/DELETE wajib `Content-Type: application/json` dan header `Origin`/`Host` dicek (anti-CSRF/DNS rebinding).

### Konfigurasi (`config.json`)

| Kunci | Keterangan |
|---|---|
| `idr_rate` | Kurs USD -> IDR (default 18254) |
| `telegram.bot_token`, `chat_id` | Buat bot lewat @BotFather; chat id dari `getUpdates`. Kosong = alert mati. |
| `telegram.min_notional_usd` | Ambang alert event Hyperliquid (default 500000) |
| `telegram.max_per_minute` | Batas pesan per menit (sisanya ditunda, tidak dibuang) |
| `github.token` | Opsional, tapi sangat disarankan: tanpa token hanya 60 request/jam. Token fine-grained **tanpa izin apa pun** (data publik) cukup. |
| `github.repos` | `[{ "repo": "owner/nama", "paths": ["folder/"] }]` |
| `etherscan.api_key` | Wajib untuk lapisan 2 (wallet MM), 3 dan 4. Etherscan V2: satu kunci untuk banyak chain. |
| `etherscan.chain_ids` | Chain yang dipantau untuk wallet MM, mis. `[1, 8453, 42161]` |
| `hyperliquid.*` | Ambang filter (`week_pnl_min`, `month_pnl_min`, `account_value_min`), `max_watched`, `poll_seconds`, `min_event_notional_usd`, `mm_turnover_ratio`, `mm_min_positions` |
| `hyperliquid.realtime` | `true` = aktifkan WebSocket `wss://api.hyperliquid.xyz/ws` (`userFills`) sebagai pemicu rekonsiliasi cepat (default `false`; butuh restart). `ws_max_users` membatasi dompet yang di-subscribe (default 10). |
| `mm_wallets` | `[{ "address": "0x..", "label": "MM-1" }]` |
| `early_buyers.*` | `top_n`, `min_pct_supply`, `max_pages`, `funding_window_seconds` |
| `prices` | Harga native untuk estimasi USD di Bedah (dipakai bila harga Hyperliquid belum ada) |

Semua bisa diubah dari halaman **Pengaturan**. `config.json` disimpan dengan izin 600 dan rahasia tidak pernah dikirim balik utuh ke browser.

### Skor kualitas paus dan uji balik

- **Skor kualitas (0-100)**: worker `hl-quality` mengambil riwayat fill (`userFills`, maks. ~2000 terbaru) tiap paus, mengelompokkan
  fill penutup menjadi trade, lalu menghitung win rate, profit factor tangguh (tanpa satu trade untung terbesar), porsi hari untung,
  porsi untung terbesar, dan drawdown. Grade A >= 75, B >= 60, C >= 45, D di bawahnya; `?` bila < 5 trade. Konsensus paus ditimbang skor ini.
  `telegram.min_quality` > 0 membatasi alert ke paus berskor tinggi.
- **Uji balik** (halaman *Uji Balik*): tiap event OPEN/INCREASE/FLIP menyimpan harga tengah saat terdeteksi, lalu worker `hl-outcome`
  mengisi hasil searah paus pada +1 jam, +24 jam, +7 hari (tanpa biaya/slippage/leverage). Berguna untuk menguji apakah skor memang
  memprediksi hasil. Hasil lalu tidak menjamin masa depan, dan sampel kecil (N<30) jangan disimpulkan.

### Pelacakan dev dan wallet terkait (anti-pecah-wallet)

- Setelah token dipindai, deployer dicari lewat Etherscan `getcontractcreation`. Lalu **klaster wallet dev** dibangun dari grafik transfer token:
  penerima token dari anggota klaster (>= `dev.min_link_pct` suplai) ikut masuk (hop 1, 2, 3...), penerima mint selain deployer jadi akar,
  dan pembeli awal yang didanai anggota klaster ditandai `funded` (kemungkinan orang dalam). Penerima berupa kontrak (cek `eth_getCode`)
  atau yang menerima dari >= 3 pengirim dianggap pool: transfer ke sana = jual (transfer pertama deployer ke pool = likuiditas awal, bukan jual).
- Worker `dev-track` memperbarui klaster tiap `dev.poll_seconds`; klaster **tumbuh sendiri** saat dev memecah wallet lagi. Alert Telegram/feed bila
  klaster menjual, memindahkan, memecah, atau menarik token dari pool melebihi `dev.min_exit_pct` suplai. Ada skor risiko 0-100 (alokasi dev,
  porsi keluar, jumlah wallet, pembeli terhubung dev).
- **Dev dipantau** (halaman Pembeli Awal): wallet dev pilihan Anda; deploy kontrak baru mereka otomatis dipindai dan memunculkan sinyal.
- Keterbatasan: hanya EVM; mixer/bridge/kontrak perantara memutus jejak; CEX tak bisa dibedakan dari wallet baru; saldo awal dihitung dari
  transfer yang terambil. Heuristik, bukan jaminan atau saran finansial.

### Listing Hyperliquid dan radar meme EVM

- **Listing Hyperliquid** (worker `hl-listing`, tiap `hyperliquid.listing_poll_seconds`): membandingkan `meta` (dex utama + semua dex HIP-3 dari
  `perpDexs`) dan `spotMeta` dengan keadaan sebelumnya. Putaran pertama = baseline. Berikutnya muncul sinyal untuk **perp baru**, **delisting**,
  dan **token spot baru** (HIP-1, sering meme coin). Sinyal ikut ke feed dan Telegram (`telegram.kirim_sinyal`).
- **Radar meme EVM** (worker `meme-radar`, halaman *Radar Meme*): pool baru dari GeckoTerminal (`memes.networks`, default `bsc,base`) dengan metrik
  (likuiditas, FDV, volume, transaksi 1 jam) dan **tanda risiko**: tanpa penjual (kemungkinan honeypot), likuiditas tipis, FDV jauh di atas likuiditas,
  sangat baru, likuiditas mencurigakan (jutaan dolar tapi nyaris tanpa aktivitas = biasanya reserve palsu/spam), dan risiko dev tinggi.
  Pool yang likuid dan ramai memicu sinyal; token terbaik dipindai otomatis (pembeli awal + klaster dev, butuh API key Etherscan; pool
  mencurigakan dilewati). Atur ambang di Pengaturan.
- Sebagian besar meme coin berakhir rug dan bot lebih cepat dari kita: tanda risiko adalah filter, bukan sinyal beli, dan bukan saran finansial.

### Solana

- **Pindai token** (halaman *Solana*, atau tombol Pindai di Radar Meme): otoritas mint dan freeze (aktif = risiko), konsentrasi pemegang per pemilik
  (top-5/top-10, dengan dan tanpa pool), pembuat token (penanda tangan transaksi pembuatan mint) dan saldonya, lalu skor risiko 0-100.
  Saldo pembuat dipantau ulang; turun >= `dev.min_exit_pct` suplai memicu alert "pembuat menjual/memindahkan".
- **Wallet Solana dipantau**: tambah wallet pilihan Anda (mis. dari GMGN/Solscan). Tiap swap beli/jual baru menjadi event + alert Telegram
  (`solana.min_alert_usd`); nilai dihitung dari selisih saldo SOL/WSOL/USDC/USDT pada transaksi. Putaran pertama = baseline.
- **Radar meme** ikut memantau pool Solana (pump.fun, PumpSwap, Raydium, dst.) dan memindai otomatis token terbaik (`solana.auto_scan`).
- **RPC dengan failover**: isi `solana.rpc_urls` (Pengaturan, satu URL per baris, urutan = prioritas) dengan beberapa RPC pribadi gratis, mis.
  Helius (`https://mainnet.helius-rpc.com/?api-key=...`), QuickNode, Alchemy (`https://solana-mainnet.g.alchemy.com/v2/...`). Saat satu endpoint
  kena batas laju (HTTP/JSON 429, kode QuickNode -32007), gagal, atau kuncinya ditolak, panggilan **langsung dialihkan** ke endpoint berikutnya
  dan endpoint itu masuk cooldown (30 dtk, naik dua kali lipat tiap kegagalan beruntun, maks. 10 menit; kunci ditolak: 5 menit). Sukses mereset
  kesehatannya. Strategi `failover` (urutan prioritas) atau `round_robin` (bagi beban antar endpoint sehat). RPC publik `solana.rpc_url`
  selalu menjadi cadangan terakhir. Bila semua sedang cooldown, tetap dicoba yang paling cepat pulih. Kesehatan tiap endpoint tampil di
  Pengaturan; URL (yang memuat token) disimpan sebagai rahasia dan tidak pernah dikirim balik utuh maupun muncul di pesan galat.
- **Beberapa API key Etherscan**: `etherscan.api_keys` (tambahan selain `api_key`) dirotasi round-robin (tiap key punya batas laju sendiri, jadi
  laju naik sebanding jumlah key), key yang kena batas dilewati sementara, key yang tidak valid dilewati lama.
- **Deteksi bundle/sniper**: dari <= `solana.bundle_max_txs` transaksi awal token, pembeli (penanda tangan yang saldo tokennya naik) pada slot
  peluncuran (<= `solana.bundle_slot_window` slot) = bundle, beberapa slot sesudahnya (<= `solana.sniper_window`) = sniper. Pendana (pengirim SOL
  pertama) wallet bundle terbesar ditelusuri: pendana sama, atau pendana = pembuat, berarti kemungkinan satu pelaku (pecah wallet). Klaster dev
  (pembuat + wallet bundle terhubung, maks. `solana.cluster_max_wallets`) dipantau saldonya; total turun >= `dev.min_exit_pct` suplai memicu alert.
  Butuh puluhan panggilan RPC per token, jadi pakai RPC pribadi. Data awal yang gagal diambil menghasilkan tanda `bundle_partial`, bukan error.
- Keterbatasan: wallet yang didanai lewat CEX/mixer atau pendana berbeda-beda tidak terhubung; wallet lama (> 1000 tx) tidak bisa dilacak
  pendananya; pembuat token lama (> 3000 transaksi) bisa tidak ditemukan; swap multi-token tidak diberi nilai USD. Heuristik, bukan jaminan atau
  saran finansial.

### Jalan otomatis (systemd user service)

```bash
mkdir -p ~/.config/systemd/user
cp deploy/onchain-sonar.service ~/.config/systemd/user/
# sesuaikan path jika proyek tidak di ~/onchain-sonar (WorkingDirectory & ExecStart)
systemctl --user daemon-reload
systemctl --user enable --now onchain-sonar
loginctl enable-linger "$USER"          # tetap jalan setelah logout
journalctl --user -u onchain-sonar -f      # lihat log
```

### Windows: jalan otomatis, backup, dan pemantauan kesehatan
- **Auto-start:** `powershell -ExecutionPolicy Bypass -File tools\install-autostart.ps1` memasang tugas terjadwal `OnchainSonar` (saat login, tersembunyi, dinyalakan ulang bila crash; tanpa hak admin). Cabut dengan `tools\uninstall-autostart.ps1`. Log berputar di `logs\sonar.log` (5 MB x 3).
- **Backup:** worker `backup` membuat salinan `backups\sonar-YYYYMMDD-HHMM.db.gz` sekali sehari (setelah jam `backup.hour`, menyimpan `backup.keep` terbaru), diperiksa dengan `quick_check`. Manual: `python sonar.py --backup`. `config.json` (berisi key) tidak ikut dibackup. Untuk perlindungan dari kerusakan disk, arahkan `backup.dir` ke drive lain.
- **Kesehatan:** worker `health` mengirim Telegram bila Sonar sempat mati lebih dari `health.offline_gap_min` menit (dikabarkan setelah hidup lagi, bukan saat mati) dan bila sebuah worker gagal `health.worker_fails` kali beruntun.
- **Satu instance:** menjalankan Sonar kedua saat yang pertama hidup akan keluar dengan tenang (mencegah alert ganda dan Telegram "409 Conflict").

### Tes

```bash
python3 -m unittest            # semua tes offline (fixture), tanpa jaringan
python3 tools/make_fixtures.py # (opsional) bangun ulang fixture
```

## Cara kerja singkat

- **Diff posisi**: snapshot pertama tiap dompet hanya jadi baseline (tanpa event). Perubahan ukuran di bawah `size_change_pct` atau notional di bawah `min_event_notional_usd` diabaikan. FLIP = notional posisi lama ditutup + posisi baru dibuka.
- **Seed diam-diam**: snapshot pertama tiap dompet (saat start, atau saat dompet baru ditambahkan) hanya menyimpan posisi yang sudah ada, tanpa event/alert OPEN palsu. Restart aman karena posisi tersimpan di SQLite.
- **Real-time opsional**: klien WebSocket RFC 6455 minimal (stdlib, `sonar/clients/ws.py`). Fill baru dari `userFills` hanya memicu pengambilan `clearinghouseState` segera; REST tetap sumber kebenaran dan polling berkala tetap jalan sebagai rekonsiliasi/cadangan. Snapshot awal diabaikan.
- **Telegram per posisi**: satu pesan per (dompet, koin); INCREASE/REDUCE/CLOSE mengedit pesan itu (`editMessageText`) dan menambah baris riwayat; OPEN/FLIP membuat pesan baru. Bila edit gagal, dikirim pesan baru.
- **Flag bot/MM**: volume bulanan / nilai akun >= `mm_turnover_ratio`, atau >= `mm_min_positions` posisi sekaligus. Dompet tetap tampil dan masuk daftar; konsensus di Beranda mengecualikan bot.
- **Skor pembeli awal** = `%suplai / (1 + detik_sejak_likuiditas/600)`. Pool/router/deployer (alamat yang mengirim token ke >= 3 penerima) dikecualikan.
- **Sumber dana**: transfer native atau stablecoin masuk *terakhir* sebelum pembelian pertama dalam jendela waktu. Satu lompatan saja.
- **Klaster**: dompet dengan sumber dana yang sama (>= 2). Klaster >= 8 dompet diberi label "kemungkinan CEX/hub".
- **Sinyal GitHub**: patch baris tambahan diurai dengan regex fungsi pabrik `(uuid, name, fullName, decimals, alamat, ...)`; bila hanya judul PR/commit yang cocok, keyakinan = `rendah`. Run pertama mengabaikan item lebih tua dari `github.lookback_days`.
- Setiap worker berjalan di thread sendiri dengan retry, backoff, dan penanganan error; kegagalan satu dompet/sumber tidak menjatuhkan server.

## Halaman Intel, Terminal, dan AI thesis

- **Intel**: *case file* per token (skor risiko, bukti bertingkat, grafik harga TradingView Lightweight Charts, peta gelembung wallet, linimasa). Peta pemegang lengkap (hingga 300 terbesar) memakai Helius DAS `getTokenAccounts` (kunci diambil dari URL RPC Helius; cache 6 jam; hanya bila akun token <= 5000).
- **Terminal (Hyperliquid)**: grafik, funding, OI, **peta likuidasi dari paus yang dipantau** (bukan seluruh pasar), dan **heatmap order book yang direkam Sonar sendiri** (`terminal.heat_coins`, 1 snapshot/menit, disimpan 7 hari). Hyperliquid tidak punya riwayat order book, jadi heatmap kosong di awal; `l2Book` hanya 20 level per sisi.
- **Dashboard yang bisa diatur**: tombol *Customize* (Beranda, Intel, Terminal) untuk memilih panel, menyeret urutan, dan mengubah lebar. Disimpan di `localStorage` per browser.
- **AI thesis (OpenAI, opsional)**: mati secara default. Isi kunci di Pengaturan, lalu aktifkan. Hanya **fakta agregat** yang dikirim (tanpa alamat wallet, label, nama token, atau kunci); tombol *Pratinjau* menampilkan isi persisnya dan bisa dipakai sebelum AI diaktifkan. Ada cache 30 menit dan batas panggilan harian. Hasilnya observasi, bukan saran beli/jual, dan bisa keliru.
- Pustaka grafik di-*vendor* di `static/vendor/lightweight-charts/` (verifikasi hash dijelaskan di README di sana; tes mematok SHA-256-nya).

Sumber data tambahan yang diverifikasi dari dokumentasi/respons nyata: Hyperliquid `candleSnapshot`, `l2Book` (+`nSigFigs`), `fundingHistory`, `metaAndAssetCtxs`; GeckoTerminal `ohlcv`; Helius DAS `getTokenAccounts` dan riwayat transaksi SWAP; MadeOnSol `kol/leaderboard`; GMGN OpenAPI (dari kode CLI resmi). **Belum diuji dengan kunci sungguhan:** OpenAI, GMGN.

## Keterbatasan (baca ini)

- **Survivorship bias leaderboard**: leaderboard hanya menampilkan yang *sudah* untung. Banyak yang beruntung, ber-leverage tinggi lalu hangus, atau tidak bisa diulang. Mengikuti PnL masa lalu bukan jaminan.
- **Dompet MM / hedging**: sebuah posisi bisa hanya satu sisi dari hedge (spot, bursa lain, atau dompet lain), jadi "long BTC" belum tentu bullish. Heuristik bot kasar dan bisa salah dua arah.
- **Latensi**: polling per N detik; paus bisa membuka dan menutup di antaranya. Event baru terlihat setelah posisi berubah, harga bisa sudah bergerak. Etherscan/GitHub juga punya batas laju dan jeda indeks.
- **Pembeli awal**: "pembeli" diturunkan dari transfer token, bukan dari decoding swap. Pembelian lewat kontrak/aggregator, bundler, atau banyak dompet bisa meleset. Hanya `max_pages` x 1000 transfer paling awal yang dipindai. Sumber dana yang berupa CEX membuat klaster palsu.
- **Bedah**: hasil jual yang diterima sebagai ETH native lewat router (internal tx) tidak terlihat; harga native diasumsikan.
- Sinyal GitHub/MM adalah petunjuk, **bukan** konfirmasi listing.
- WebSocket: klien diuji hanya terhadap server tiruan lokal; belum dicoba ke server Hyperliquid sungguhan (format subscribe dari ingatan, batas ~10 user unik belum diverifikasi).
- Tidak ada autentikasi; hanya untuk localhost.
- **Bukan saran finansial.** Trading derivatif ber-leverage berisiko kehilangan seluruh modal.

## Sumber API dan status verifikasi

| API | Status |
|---|---|
| Hyperliquid `POST /info` `clearinghouseState` | bentuk respons dicocokkan dengan contoh di docs Chainstack/Hyperliquid (field `marginSummary`, `assetPositions[].position.*`, `liquidationPx` bisa `null`) |
| Hyperliquid `allMids` | dari dokumentasi/ingatan, fixture mengikuti `{"BTC":"..."}` (tidak dibuka ulang) |
| Leaderboard `stats-data.hyperliquid.xyz/Mainnet/leaderboard` | endpoint tidak resmi; bentuk (`leaderboardRows`, `windowPerformances` pasangan `[window, {pnl,roi,vlm}]`) dari dokumentasi pustaka pihak ketiga (eth_defi). Bisa berubah tanpa pemberitahuan. |
| Etherscan V2 `tokentx` | URL, parameter, dan contoh respons dari docs resmi |
| Etherscan V2 `txlist`, `tokensupply` | bentuk dari ingatan/docs umum; tidak dibuka ulang |
| GitHub REST (pulls, pull files, commits) | endpoint dan field dari docs GitHub; ETag/`If-None-Match` didukung |
| BitGoJS statics | folder `modules/statics/src/` terverifikasi (PR #6566 mengubah `modules/statics/src/ofc.ts`); nama fungsi pabrik per jaringan di `coins/` **belum terverifikasi**, parser dibuat longgar |
| Telegram `sendMessage` / `editMessageText` | docs Bot API |
| Hyperliquid WebSocket `userFills` | **belum diverifikasi** terhadap docs/server asli (lihat keterbatasan) |

Cek log (`-v`) saat pertama kali memakai kunci sungguhan; bila bentuk respons berbeda, perbaiki parser di `sonar/clients/`.
