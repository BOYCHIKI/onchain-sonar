import unittest

from sonar.analysis import narratives


def mk(coin, chg, vol=1e8, fund=1e-5):
    return {"coin": coin, "chg24": chg, "vol24": vol, "funding": fund}


class NarrativeTests(unittest.TestCase):
    def test_groups_rank_and_leader(self):
        d = narratives.build([mk("TAO", 8.0), mk("WLD", 4.0), mk("kPEPE", -3.0), mk("DOGE", -1.0), mk("BTC", 1.0)])
        rows = {r["name"]: r for r in d["narratives"]}
        self.assertEqual(d["narratives"][0]["name"], "AI")                     # naik paling tinggi di urutan pertama
        self.assertEqual(rows["AI"]["leader"]["coin"], "TAO")
        self.assertEqual([x["coin"] for x in rows["AI"]["detail"]], ["TAO", "WLD"])      # rincian anggota untuk pop-up, terurut naik-turun
        self.assertEqual(rows["Meme"]["laggard"]["coin"], "kPEPE")
        self.assertEqual(rows["Meme"]["breadth"], 0.0)
        self.assertNotIn("Privacy", rows)                                      # kurang dari 2 koin tersedia: dilewati

    def test_volume_weighting_and_missing_data(self):
        d = narratives.build([mk("ZEC", 10.0, vol=1e10), mk("XMR", -10.0, vol=1e6), {"coin": "SOL", "chg24": None}])
        r = {x["name"]: x for x in d["narratives"]}["Privacy"]
        self.assertGreater(r["chg24"], 0)                                      # koin bervolume besar lebih berpengaruh
        self.assertEqual(narratives.build([])["narratives"], [])
        self.assertIn("bukan saran finansial", narratives.build([])["note"].lower())


if __name__ == "__main__":
    unittest.main()
