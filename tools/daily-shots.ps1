# Tangkapan layar harian (tema terang) untuk laporan: halaman utama + pop-up penting. Hasil: daily\<tanggal>\*.png
# Pakai:  powershell -File tools\daily-shots.ps1            (Sonar harus berjalan di 127.0.0.1:8787)
param([string]$Base = "http://127.0.0.1:8787", [string]$OutDir = "")
$e = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
if (-not $OutDir) { $OutDir = Join-Path "daily" (Get-Date -Format "yyyy-MM-dd") }
New-Item -ItemType Directory -Force $OutDir | Out-Null
$OutDir = (Resolve-Path $OutDir).Path
$prof = Join-Path $env:TEMP "sonar-shots-profile"   # profil terpisah supaya tidak bentrok dengan Edge yang sedang terbuka
$q = "?theme=light&lang=en"
$shots = @(
  @("00-daily-ranking-card", "static/daily.html", 1080, 1280),
  @("01-home", "$q#/beranda", 1440, 1010),
  @("02-narratives-list", "$q&sheet=narr#/beranda", 1280, 820),
  @("03-narratives-detail", "$q&sheet=narr&item=1#/beranda", 1280, 820),
  @("04-command-center-list", "$q&sheet=cmd#/beranda", 1280, 820),
  @("05-command-center-detail", "$q&sheet=cmd&item=0#/beranda", 1280, 820),
  @("06-confluence-list", "$q&sheet=conf#/beranda", 1280, 820),
  @("07-confluence-detail", "$q&sheet=conf&item=0#/beranda", 1280, 820),
  @("08-signals-and-results", "$q#/sinyal", 1280, 1100),
  @("09-signal-detail", "$q&sheet=sig#/sinyal", 1280, 820),
  @("10-whales", "$q#/paus", 1280, 1000),
  @("11-whale-detail", "$q&sheet=whale#/paus", 1280, 820),
  @("12-terminal-btc", "$q#/terminal/BTC", 1440, 1200)
)
foreach ($s in $shots) {
  $out = Join-Path $OutDir ($s[0] + ".png")
  & $e --headless=new "--user-data-dir=$prof" --disable-gpu --hide-scrollbars --force-device-scale-factor=1.5 --window-size="$($s[2]),$($s[3])" --run-all-compositor-stages-before-draw --virtual-time-budget=25000 "--screenshot=$out" ($Base + "/" + $s[1]) 2>$null | Out-Null
  if (Test-Path $out) { "{0}: {1} bytes" -f $s[0], (Get-Item $out).Length } else { "{0}: GAGAL" -f $s[0] }
}
