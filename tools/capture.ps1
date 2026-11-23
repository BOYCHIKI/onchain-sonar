# Tangkapan layar panel Sonar lewat Edge headless (dua langkah: ukur tinggi panel, lalu potret 2x).
# Pakai:  powershell -File tools\capture.ps1 -Name home -Url "http://127.0.0.1:8787/?theme=dark&lang=en&cap=cmd#/beranda" -Width 1100 -OutDir shots
# Mode ?cap=<id> hanya menampilkan satu panel; tambahkan &gen=1 (thesis), &hh=1 &hc=300 (heatmap), &ch=300 (chart) bila perlu.
param([string]$Name, [string]$Url, [int]$Width = 1100, [string]$OutDir = "shots")
$e = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
New-Item -ItemType Directory -Force $OutDir | Out-Null
$h = 0
for ($i = 1; $i -le 4 -and $h -lt 80; $i++) {
  $dom = & $e --headless=new --disable-gpu --hide-scrollbars --window-size="$Width,2400" --virtual-time-budget=20000 --dump-dom $Url 2>$null | Out-String
  if ($dom -match 'data-caph="(\d+)"') { $h = [int]$Matches[1] }
}
if ($h -lt 80) { "FAILED height for $Name"; return }
$out = Join-Path $OutDir "$Name.png"
& $e --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=2 --window-size="$Width,$($h + 28)" --run-all-compositor-stages-before-draw --virtual-time-budget=20000 "--screenshot=$out" $Url 2>$null | Out-Null
"$Name : ${Width}x$($h + 28)  $((Get-Item $out).Length) bytes"
