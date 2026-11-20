import re
import unittest

from sonar import tgformat as F

HL = {"kind": "HL", "type": "OPEN", "side": "LONG", "coin": "BTC", "address": "0x" + "ab" * 20, "notional": 2_690_000, "entry_px": 62130.0, "leverage": 3,
      "liq_px": 343200.0, "upnl": 1280.0, "ts": 1_700_000_000}


def sig(source, **d):
    return {"kind": "SIGNAL", "type": source.upper(), "coin": d.get("ticker"), "title": d.pop("title", "judul"), "detail": {"source": source, **d}}


MEME = sig("meme_new", ticker="WASTED", contract="H4GGN4eSdvHMVaBJHDPgX3UST3WEkmHnrrd7teFhtqYF", chain="101", confidence="sedang",
           url="https://dexscreener.com/solana/3UX2c5PR", liquidity=27915.0, fdv=250000.0, buys=53, sells=20, flags=["very_new", "no_sells"])


class WhaleTests(unittest.TestCase):
    def test_numbers_are_readable_no_scientific_notation(self):
        for lang in ("id", "en"):
            t = F.render(HL, "Whale A", 18254, None, {"score": 82, "grade": "A"}, lang)
            self.assertNotRegex(t, r"\de[+-]\d")
            self.assertIn("$62,130", t)
            self.assertIn("$343,200", t)
            self.assertIn("+$1.28K", t)
            self.assertIn("82/100 (A)", t)
        self.assertEqual(F.price(0.000123456789), "$0.0001235")
        self.assertEqual(F.price(None), "—")
        self.assertEqual(F.price(1.5), "$1.50")

    def test_language_switch(self):
        self.assertIn("PAUS · BUKA LONG BTC", F.render(HL, "", 1, lang="id"))
        self.assertIn("WHALE · OPEN LONG BTC", F.render(HL, "", 1, lang="en"))
        self.assertNotIn("NFA", F.render(HL, "", 1, lang="id"))                        # alert paus: tanpa disclaimer
        self.assertIn("<code>0x" + "ab" * 20 + "</code>", F.render(HL, "", 1, lang="id"))   # alamat penuh, sekali ketuk salin
        self.assertIn("PAUS", F.render(HL, "", 1, lang="xx"))                          # bahasa tak dikenal -> Indonesia

    def test_history_and_side_color(self):
        h = [F.history_line(HL, "en"), F.history_line({**HL, "type": "REDUCE"}, "en")]
        t = F.render({**HL, "side": "SHORT"}, "", 1, h, None, "en")
        self.assertIn("🔴", t)
        self.assertIn("Position history", t)
        self.assertEqual(t.count("• "), 2)
        self.assertNotIn("Position history", F.render(HL, "", 1, [h[0]], None, "en"))   # satu entri saja: tanpa bagian riwayat

    def test_header_icon_follows_exposure(self):
        self.assertTrue(F.render({**HL, "type": "INCREASE", "side": "SHORT"}, "", 1, lang="en").startswith("🔴"))
        self.assertTrue(F.render({**HL, "type": "CLOSE"}, "", 1, lang="en").startswith("🟡"))
        self.assertEqual(F.price(61930), "$61,930")
        self.assertEqual(F.price(343200), "$343,200")

    def test_wallet_label_and_link(self):
        t = F.render(HL, "Smart #1", 1, lang="en")
        self.assertIn("<b>Smart #1</b>", t)
        self.assertIn('href="https://hypurrscan.io/address/0x', t)


class SignalTests(unittest.TestCase):
    def test_meme_signal_has_structured_facts_and_human_flags(self):
        t = F.render(MEME, lang="en")
        self.assertIn("NEW MEME RADAR · WASTED", t)
        self.assertIn("Solana", t)
        self.assertIn("$27.91K", t)
        self.assertIn("53 buys / 🔴 20 sells", t)
        self.assertIn("Very new", t)
        self.assertIn("No sellers (honeypot?)", t)
        self.assertNotIn("very_new", t)                                                # kode mentah tidak bocor ke pesan
        self.assertIn("<code>H4GGN4eSdvHMVaBJHDPgX3UST3WEkmHnrrd7teFhtqYF</code>", t)  # kontrak penuh, mudah disalin
        self.assertIn('<a href="https://dexscreener.com/solana/3UX2c5PR">DexScreener</a>', t)
        self.assertIn("https://solscan.io/token/H4GGN4", t)
        self.assertIn(">Solscan</a>", t)
        self.assertIn("Medium", t)

    def test_meme_without_flags_says_so_and_old_events_fall_back_to_title(self):
        self.assertIn("no flags", F.render({**MEME, "detail": {**MEME["detail"], "flags": []}}, lang="en"))
        old = sig("meme_new", ticker="X", title="Meme baru X: lama", contract="0x" + "1" * 40, chain="56")   # event lama tanpa liquidity
        t = F.render(old, lang="id")
        self.assertIn("Meme baru X: lama", t)
        self.assertIn("https://bscscan.com/token/0x", t)

    def test_hyperliquid_listing_delist_spot(self):
        t = F.render(sig("hl_listing", ticker="NEWPERP", max_leverage=12, dex="xyz", url="https://app.hyperliquid.xyz/trade/NEWPERP"), lang="en")
        self.assertIn("NEW PERP · NEWPERP", t)
        self.assertIn("Max leverage <b>12x</b>", t)
        self.assertIn("HIP-3 dex <b>xyz</b>", t)
        self.assertIn(">Hyperliquid</a>", t)
        self.assertIn("being delisted", F.render(sig("hl_delist", ticker="DELME"), lang="en"))
        sp = F.render(sig("hl_spot", ticker="MEMEX", canonical=False, contract="0x" + "ab" * 20, confidence="sedang"), lang="en")
        self.assertIn("NEW SPOT TOKEN · MEMEX", sp)
        self.assertIn("user-created", sp)

    def test_github_signal_keeps_title(self):
        t = F.render(sig("github_pr", ticker="NEWT", title="BitGo/BitGoJS: PR menambah NEWT", url="https://github.com/BitGo/BitGoJS/pull/1"), lang="id")
        self.assertIn("SINYAL PRA-LISTING · GITHUB PR", t)
        self.assertIn("BitGo/BitGoJS: PR menambah NEWT", t)
        self.assertIn(">GitHub</a>", t)


class DevAndWalletTests(unittest.TestCase):
    def test_solana_dev_sell(self):
        ev = {"kind": "DEV", "type": "DEV_SELL", "coin": "VOYDISC", "detail": {"mint": "BkUwwdUYZrziuBM4H8AnBvKVB1sNBY6kjRjM5guupump", "chain": 101,
                                                                              "pct": 86.7, "left": 0.0, "wallets": 6}}
        t = F.render(ev, lang="en")
        self.assertIn("DEV ALERT · SELL · VOYDISC", t)
        self.assertIn("<b>86.70%</b> of supply", t)
        self.assertIn("Remaining <b>0.00%</b>", t)
        self.assertIn("6 wallets in the cluster", t)
        self.assertIn("https://solscan.io/token/BkUww", t)
        self.assertIn("ALERT DEV · PENJUALAN", F.render(ev, lang="id"))

    def test_dev_alert_has_token_context(self):
        ev = {"kind": "DEV", "type": "DEV_SELL", "coin": "TRAK", "address": "D" * 44, "ts": 1000,
              "detail": {"mint": "M" * 44, "chain": 101, "pct": 94.87, "left": 0.0, "wallets": 1}}
        t = F.render(ev, lang="en", extra={"tok": {"name": "Trak Coin", "age": 7200, "level": "high", "risk": 78.0}})
        self.assertIn("🪙 <b>Trak Coin</b> · age 2 h", t)
        self.assertIn("<code>" + "D" * 44 + "</code>", t)          # dompet dev tampil penuh
        self.assertIn("Risk: 🔴 <b>HIGH</b> (78/100)", t)
        self.assertIn("https://dexscreener.com/solana/" + "M" * 44, t)
        self.assertNotIn("in the cluster", t)                      # 1 wallet = bukan klaster
        self.assertNotIn("🪙", F.render(ev, lang="en"))            # tanpa konteks tetap valid

    def test_evm_dev_events_link_tx(self):
        ev = {"kind": "DEV", "type": "DEV_SPLIT", "coin": "RUGX", "detail": {"contract": "0x" + "c" * 40, "chain": 8453, "pct": 3.0, "hash": "0xabc"}}
        t = F.render(ev, lang="en")
        self.assertIn("SPLIT WALLETS", t)
        self.assertIn("https://basescan.org/tx/0xabc", t)
        self.assertIn("Base", t)

    def test_solana_wallet_swap(self):
        ev = {"kind": "SOLW", "type": "BUY", "coin": "SOLX", "notional": 1500.0, "address": "A" * 44,
              "detail": {"mint": "M" * 44, "sig": "S" * 88, "label": "smart #1"}}
        t = F.render(ev, lang="en")
        self.assertIn("🟢 <b>SOLANA WALLET · BUY SOLX</b>", t)
        self.assertIn("≈ <b>$1.50K</b>", t)
        self.assertIn("<b>smart #1</b>", t)
        self.assertIn("https://solscan.io/tx/" + "S" * 88, t)
        self.assertIn("🔴", F.render({**ev, "type": "SELL"}, lang="id"))
        self.assertIn("WALLET SOLANA", F.render(ev, lang="id"))


class SafetyTests(unittest.TestCase):
    def test_hostile_text_is_escaped_and_bad_urls_dropped(self):
        evil = sig("github_pr", ticker="<script>x</script>", title="<b>bold</b> & <i>x</i>", url="javascript:alert(1)", contract="0x" + "1" * 40, chain="1")
        t = F.render(evil, lang="en")
        self.assertNotIn("<script>", t)
        self.assertIn("&lt;script&gt;", t)
        self.assertNotIn("javascript:", t)
        self.assertIn("&lt;b&gt;bold&lt;/b&gt; &amp; ", t)
        w = F.render({**HL, "address": "0x" + "ab" * 20}, '<img src=x onerror=1>', 1, lang="en")
        self.assertNotIn("<img", w)
        self.assertEqual(F.link("ftp://x", "a"), "")
        self.assertIn('href="https://a.test/?q=1&amp;r=&quot;"', F.link('https://a.test/?q=1&r="', "L"))

    def test_only_telegram_allowed_tags_are_used(self):
        for ev in (HL, MEME, sig("hl_listing", ticker="N", max_leverage=5), {"kind": "SOLW", "type": "BUY", "coin": "X", "address": "a", "detail": {}},
                   {"kind": "DEV", "type": "DEV_SELL", "coin": "X", "detail": {"pct": 1.0}}):
            for lang in ("id", "en"):
                tags = set(re.findall(r"</?([a-z]+)", F.render(ev, "", 1, [], None, lang)))
                self.assertLessEqual(tags, {"b", "i", "a", "code"})

    def test_length_stays_under_telegram_limit(self):
        t = F.render(HL, "x" * 200, 1, [F.history_line(HL) for _ in range(30)], {"score": 1, "grade": "D"}, "en")
        self.assertLess(len(t), 4096)

    def test_sample_for_test_button(self):
        for lang in ("id", "en"):
            t = F.sample(lang)
            self.assertIn("85/100 (A)", t)
            self.assertLess(len(t), 4096)
        self.assertIn("This is what your alerts look like", F.sample("en"))


if __name__ == "__main__":
    unittest.main()
