# Highlight Onchain Sonar (siap posting)

Aturan emas sebelum posting: **jangan** sertakan kunci/URL RPC/token bot/chat ID, alamat wallet pribadi Anda, atau nama token nyata sebagai
"rug"/"scam" (bisa dianggap menuduh). Tidak ada klaim untung. Beri label "bukan saran finansial". Kalau memasang screenshot, ambil dari
**mode demo** (`py -3 sonar.py --demo --port 8788`, data fiktif) dan tulis "data demo".

---

## 1) Postingan singkat (X/Threads, <= 280 karakter)

Bikin radar smart money pribadi: pantau paus Hyperliquid, listing perp baru, meme coin BNB/Base/Solana, dev yang pecah wallet, sampai deteksi bundle di Solana. Semua data publik, jalan di laptop sendiri. Bukan saran finansial. #onchain #crypto #solana #hyperliquid

## 2) Thread (7 postingan)

1/ Saya bikin **Onchain Sonar**: dashboard smart money pribadi yang jalan di laptop sendiri. Tanpa langganan mahal, semua dari data publik. Thread singkat apa isinya 🧵

2/ **Paus Hyperliquid.** Leaderboard disaring, dompet mirip bot/market-maker *ditandai* (bukan dibuang), lalu tiap perubahan posisi (buka/tambah/kurangi/tutup/balik arah) muncul sebagai event. Ada skor kualitas 0-100 supaya beruntung 1x tidak dihitung jago.

3/ **Uji balik.** Tiap kali paus masuk posisi, harga dicatat lalu dicek +1 jam, +24 jam, +7 hari. Jadi bisa dilihat jujur: apakah skor paus memang berguna, atau cuma kelihatan keren. (Sampel kecil = jangan buru-buru menyimpulkan.)

4/ **Pra-listing.** Detektor perp baru, delisting, dan token spot baru di Hyperliquid, plus sinyal definisi koin baru di repo custodian. Putaran pertama cuma baseline supaya riwayat lama tidak dianggap baru.

5/ **Radar meme BNB/Base/Solana.** Pool baru + tanda risiko otomatis: nol penjual (honeypot?), likuiditas tipis, FDV jauh di atas likuiditas, likuiditas yang mencurigakan. Tanda risiko = filter, bukan sinyal beli.

6/ **Dev yang pecah wallet.** Klaster wallet dev ditelusuri hop demi hop (EVM), dan di Solana: konsentrasi pemegang, saldo pembuat, serta **deteksi bundle/sniper** + pendana bersama. Kalau klaster mulai jual, ada alert.

7/ Tahan banting: beberapa RPC (Helius/QuickNode/Alchemy) dengan **failover otomatis** saat kena rate limit, kunci disimpan tertutup, 197 tes otomatis. Semua heuristik dari data publik, **bukan saran finansial**, dan sebagian besar meme coin tetap berakhir rug. DYOR.

## 3) Versi panjang (Telegram/LinkedIn)

**Onchain Sonar: radar smart money pribadi, dibuat dari nol**

Selama ini alat serupa mahal atau tertutup, jadi saya bangun sendiri versi yang jalan di laptop dan hanya memakai data publik:

- **Hyperliquid:** pantau paus, skor kualitas (win rate, profit factor tangguh, konsistensi, drawdown), dan uji balik hasil +1 jam/+24 jam/+7 hari.
- **Pra-listing:** perp baru, delisting, token spot baru, dan definisi koin baru di repo custodian.
- **Meme coin EVM & Solana:** radar pool baru dengan tanda risiko, pindai otomatis token terbaik.
- **Dev & bundle:** klaster wallet dev, deteksi bundle/sniper Solana, pendana bersama, dan alert saat klaster menjual.
- **Wallet pantauan:** swap beli/jual dari wallet pilihan masuk sebagai event dan alert Telegram.
- **Keandalan:** failover otomatis antar-RPC, rotasi API key, tema gelap/terang, dua bahasa (ID/EN).

Yang saya pelajari: data on-chain penuh jebakan (likuiditas palsu, RPC yang membatasi laju, riwayat fill yang terpotong), jadi setiap angka diberi
keterangan batasannya. Ini alat bantu riset, bukan mesin sinyal beli.

*Bukan saran finansial. Hasil masa lalu tidak menjamin masa depan.*

## 4) English (short)

Built an on-chain "smart money" radar that runs on public data only: Hyperliquid whale quality scores + backtest, new-listing detection, EVM & Solana meme radar with risk flags, dev wallet clusters, Solana bundle detection, and multi-RPC failover. Not financial advice. #onchain #solana #hyperliquid

## Saran gambar/screenshot (dari mode demo)
1. Beranda: feed event + konsensus paus berbobot skor.
2. Halaman Paus: kolom skor (A–D).
3. Uji Balik: tabel hasil per grade.
4. Radar Meme: kolom tanda risiko.
5. Halaman token Solana: kartu Bundle & sniper.
Tulis "data demo" di tiap gambar atau keterangan.

## Hashtag
`#onchain #crypto #hyperliquid #solana #memecoin #buildinpublic #python`
