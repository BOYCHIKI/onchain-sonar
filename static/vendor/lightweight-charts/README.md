# TradingView Lightweight Charts (vendored)

- Paket: `lightweight-charts@5.3.0` (https://www.npmjs.com/package/lightweight-charts), lisensi Apache-2.0 (lihat `LICENSE`).
- Sumber: tarball resmi registry npm, `dist/lightweight-charts.standalone.production.js`.
- Integritas tarball (SHA-512, dari metadata registry npm) diverifikasi sebelum ekstraksi:
  `sha512-w16fu2/FteUkIJdgc9G2tOCKs1fwFSqnqF8+kMgHGv0uGIfcfpEJhziSaQbML1yrkbeg4nQXV3msjmhBzhLNhw==`
- Disimpan lokal (bukan CDN) agar Sonar tidak memuat skrip pihak ketiga setiap kali dibuka. `tests/test_static.py` mematok SHA-256 berkas ini.
- Atribusi: grafik menampilkan logo TradingView dan Sonar menautkan https://www.tradingview.com/lightweight-charts/ di bawah grafik, sesuai persyaratan lisensi.
- Memperbarui: unduh tarball versi baru, verifikasi hash dari registry, ganti berkas, lalu perbarui SHA-256 di tes.
