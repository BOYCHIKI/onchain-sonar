import hashlib
import re
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "static"
LWC = STATIC / "vendor" / "lightweight-charts" / "lightweight-charts.standalone.production.js"
LWC_SHA256 = "338a625ece52c5b85fb026e222dad5d0f365f745060afbfae96bda91636142e9"


class StaticAssetTests(unittest.TestCase):
    def test_vendored_chart_library_is_untampered_and_licensed(self):
        self.assertEqual(hashlib.sha256(LWC.read_bytes()).hexdigest(), LWC_SHA256)
        lic = (LWC.parent / "LICENSE").read_text(encoding="utf8")
        self.assertIn("Apache License", lic)
        self.assertIn("5.3.0", (LWC.parent / "README.md").read_text(encoding="utf8"))

    def test_scripts_load_in_dependency_order_and_files_exist(self):
        html = (STATIC / "index.html").read_text(encoding="utf8")
        srcs = re.findall(r'<script src="/static/([^"]+)"', html)
        self.assertEqual([s.split("/")[-1] for s in srcs],
                         ["i18n.js", "logo.js", "lightweight-charts.standalone.production.js", "workspace.js", "chart.js", "ai.js", "terminal.js", "ticker.js", "intel.js", "notes.js", "sheet.js", "profile.js", "app.js"])
        for s in srcs:
            self.assertTrue((STATIC / s).is_file(), s)
        self.assertNotRegex(html, r'<script[^>]+src="https?://')             # tidak ada skrip pihak ketiga yang dimuat dari internet
        self.assertIn('id="sidemin"', html)
        self.assertIn('id="ticker"', html)
        self.assertLess(html.index("/static/style.css"), html.index("/static/pro.css"))                 # tema pro menimpa style.css, bukan sebaliknya
        self.assertTrue((STATIC / "pro.css").is_file())
        self.assertLess(html.index("/static/pro.css"), html.index("/static/glass.css"))                # glass-lite dimuat terakhir
        self.assertLess(html.index("/static/glass.css"), html.index("/static/liquid.css"))              # tema terang liquid-glass menimpa glass-lite
        self.assertTrue((STATIC / "silk.svg").is_file())
        glass = (STATIC / "glass.css").read_text(encoding="utf8")
        self.assertIn("prefers-reduced-transparency", glass)                                           # fallback solid
        self.assertLessEqual(len(re.findall(r"[{;]backdrop-filter:blur\(\d+px", re.sub(r"::backdrop\{[^}]*\}", "", glass))), 3)            # blur hanya di sidebar, ticker, kartu ringkasan (performa)

    def test_chart_and_workspace_expose_expected_entry_points(self):
        self.assertIn("function workspace(", (STATIC / "workspace.js").read_text(encoding="utf8"))
        self.assertIn("function proChart(", (STATIC / "chart.js").read_text(encoding="utf8"))
        self.assertIn("atribusi", (LWC.parent / "README.md").read_text(encoding="utf8").lower())
        # setiap kunci i18n pada panel dwibahasa harus ada di kedua bahasa
        for f in ("workspace.js", "chart.js", "ai.js", "terminal.js", "intel.js"):
            src = (STATIC / f).read_text(encoding="utf8")
            blocks = re.findall(r"Object\.assign\(I18N\.(id|en), \{(.*?)\n\}\);", src, re.S)
            keys = {lang: set(re.findall(r'"([a-z0-9_.]+)":', body)) for lang, body in blocks}
            if keys:
                self.assertEqual(keys.get("id"), keys.get("en"), f)

    def test_server_accepts_bursts_of_connections(self):
        from sonar.web.server import SonarServer
        self.assertGreaterEqual(SonarServer.request_queue_size, 64)        # bawaan 5 membuat halaman kosong saat banyak berkas dimuat bersamaan


if __name__ == "__main__":
    unittest.main()
