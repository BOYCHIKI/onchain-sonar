# Panduan mengisi konfigurasi Onchain Sonar

Dua cara mengisi. **Cara A (disarankan)**: lewat halaman **Pengaturan** di dashboard (http://localhost:8787), langsung berlaku tanpa restart.
**Cara B**: edit `config.json` di VS Code, lalu **restart** server (tutup jendela `run.bat`, jalankan lagi).
Jangan pernah membagikan isi `config.json` (berisi kunci rahasia) ke siapa pun, dan jangan menempelkannya di chat.

## Urutan pengisian (dari yang paling berdampak)

| # | Apa | Wajib? | Untuk apa |
|---|---|---|---|
| 1 | RPC Solana (1-3 penyedia) | Sangat disarankan | Pindai token Solana, bundle, pantau wallet. Tanpa ini RPC publik terus kena 429 |
| 2 | API key Etherscan | Disarankan | Pembeli awal, klaster dev, auto-scan meme BNB/Base |
| 3 | Bot Telegram | Disarankan | Alert di ponsel |
| 4 | Daftar wallet (Solana, dev EVM) | Menentukan kualitas | Pantauan pilihan Anda |
| 5 | Token GitHub | Opsional | Radar pra-listing lebih lancar (60 -> 5.000 request/jam) |

Tidak perlu kunci untuk: Hyperliquid, GeckoTerminal (radar meme + listing).

---

## 1. RPC Solana (Helius, QuickNode, Alchemy)

Daftar gratis di satu atau lebih penyedia, lalu salin **URL RPC HTTPS mainnet**-nya.

- **Helius**: dashboard.helius.dev -> daftar -> *API Keys* -> salin URL Mainnet, bentuknya
  `https://mainnet.helius-rpc.com/?api-key=KUNCI_ANDA`
- **QuickNode**: quicknode.com -> *Create Endpoint* -> pilih **Solana** -> **Mainnet** -> salin *HTTP Provider URL*, bentuknya
  `https://nama-anda.solana-mainnet.quiknode.pro/TOKEN_ANDA/`
- **Alchemy**: dashboard.alchemy.com -> *Create new app* -> network **Solana Mainnet** -> salin *HTTPS* URL, bentuknya
  `https://solana-mainnet.g.alchemy.com/v2/KUNCI_ANDA`

**Isi di dashboard:** Pengaturan -> kartu **Solana** -> kotak *Endpoint RPC Solana*, **satu URL per baris**. Urutan = prioritas
(taruh yang paling longgar kuotanya di atas). Pilih strategi:
- `Failover`: selalu pakai urutan prioritas; pindah otomatis saat kena batas.
- `Round-robin`: bagi beban rata ke semua endpoint (memakai kuota gratis ketiganya sekaligus).

Lalu klik **Simpan semua**. Di bawah kotak itu ada **Kesehatan endpoint**: hijau = siap, oranye = sedang cooldown (kena batas).

**Isi di `config.json`** (Cara B):

```json
"solana": {
  "rpc_urls": [
    "https://mainnet.helius-rpc.com/?api-key=KUNCI_HELIUS",
    "https://nama-anda.solana-mainnet.quiknode.pro/TOKEN_QUICKNODE/",
    "https://solana-mainnet.g.alchemy.com/v2/KUNCI_ALCHEMY"
  ],
  "rpc_strategy": "failover"
}
```

Setelah disimpan, URL tampil tertutup (`https://host/********`). Itu normal; biarkan baris itu apa adanya saat menyimpan lagi.

## 2. API key Etherscan

1. etherscan.io -> daftar/masuk -> menu *API Keys* (https://etherscan.io/myapikey) -> **Add** -> salin key.
2. Satu key berlaku untuk semua chain EVM (BNB, Base, Ethereum, dst.) lewat Etherscan V2.
3. Dashboard: Pengaturan -> kartu **GitHub & Etherscan** -> kolom *Etherscan API key*.
4. Mau lebih cepat? Buat 2-3 akun/key lagi, tempel di kotak *API key Etherscan tambahan* (satu per baris). Sistem merotasi dan
   melewati key yang kena batas.

`config.json`:

```json
"etherscan": { "api_key": "KEY_UTAMA", "api_keys": ["KEY_2", "KEY_3"], "chain_ids": [1, 8453, 56] }
```

## 3. Bot Telegram

1. Buka Telegram, cari **@BotFather**, kirim `/newbot`, ikuti langkahnya, salin **token** (bentuk `123456:ABC...`).
2. Buka chat dengan bot baru Anda dan kirim pesan apa saja (mis. "halo").
3. Di browser buka `https://api.telegram.org/bot<TOKEN_ANDA>/getUpdates` (ganti `<TOKEN_ANDA>`), cari `"chat":{"id":123456789,...}`.
   Angka itu adalah **Chat ID**.
4. Dashboard: Pengaturan -> kartu **Telegram** -> isi *Bot token* dan *Chat ID* -> **Simpan semua** -> klik **Tes Telegram**.
5. Atur ambang alert (nilai notional minimum, skor paus minimum, jual dev, swap wallet Solana) agar tidak kebanjiran pesan.

`config.json`:

```json
"telegram": { "bot_token": "123456:ABC...", "chat_id": "123456789", "min_notional_usd": 500000, "min_quality": 0 }
```

## 4. Daftar wallet pilihan Anda (paling menentukan kualitas)

Mulai kecil: 5-15 wallet yang track record-nya Anda percaya. Ini tidak diisi di `config.json`, tetapi lewat halaman:

- **Wallet Solana "pintar"**: halaman **Solana** -> *Wallet Solana dipantau*. Cari dari GMGN, Solscan, atau Dune. Setiap swap beli/jual baru muncul
  sebagai event dan alert. Putaran pertama hanya baseline (riwayat lama tidak diumumkan).
- **Wallet dev EVM**: halaman **Pembeli Awal** -> *Dev dipantau*. Kontrak baru yang mereka deploy otomatis dipindai.
- **Paus Hyperliquid tambahan** (opsional): Pengaturan -> *Dompet Hyperliquid dipantau*.

## 5. Token GitHub (opsional)

github.com/settings/tokens -> *Fine-grained token* -> **tanpa izin apa pun** (data publik) -> salin ->
Pengaturan -> *GitHub token*.

---

## Cek bahwa semuanya bekerja

- Pengaturan -> **Kesehatan endpoint** hijau (Solana) dan chip key Etherscan hijau.
- Halaman **Solana**: tempel satu alamat mint -> **Pindai** -> dalam beberapa detik muncul skor risiko, pemegang, pembuat, dan kartu **Bundle & sniper**.
- Halaman **Radar Meme**: pool BNB/Base/Solana terisi tiap ~2 menit; token terbaik dipindai otomatis.
- **Tes Telegram** mengirim pesan ke ponsel.

## Masalah umum

| Gejala | Penyebab / solusi |
|---|---|
| Level risiko "belum jelas", tanda `no_holder_data` | RPC kena batas (429). Tambah endpoint di langkah 1 |
| Pemindaian EVM berstatus error | API key Etherscan kosong/salah |
| Tidak ada pesan Telegram | Token/Chat ID salah, atau ambang terlalu tinggi; coba *Tes Telegram* |
| Setelah edit `config.json` tidak berubah | Restart server (Cara B butuh restart) |

> Semua keluaran adalah heuristik dari data publik, bukan saran finansial. Sebagian besar meme coin berakhir rug.
