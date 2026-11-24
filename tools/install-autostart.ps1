# Memasang Onchain Sonar agar menyala otomatis setiap kamu login Windows dan dinyalakan ulang bila crash.
# Tanpa hak administrator (tugas milik pengguna ini). Cabut dengan: tools\uninstall-autostart.ps1
# Pakai:  powershell -ExecutionPolicy Bypass -File tools\install-autostart.ps1
param([string]$TaskName = "OnchainSonar")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = (Get-Command python -ErrorAction Stop).Source
if ($py -like "*WindowsApps*") { throw "python mengarah ke stub Microsoft Store ($py). Pasang Python sungguhan atau ubah PATH." }
New-Item -ItemType Directory -Force (Join-Path $root "logs") | Out-Null
# -u: keluaran tanpa buffer; stdout/stderr awal masuk logs\stdout.log, log utama berputar sendiri di logs\sonar.log
$cmd = "`$env:PYTHONUTF8='1'; `$env:SONAR_SERVICE='1'; Set-Location -LiteralPath '$root'; & '$py' -u sonar.py *>> 'logs\stdout.log'; exit `$LASTEXITCODE"
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -Command `"$cmd`"" -WorkingDirectory $root
$logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
# Penjaga: tiap 2 menit coba jalankan lagi. MultipleInstances=IgnoreNew + penjaga instance ganda di sonar.py membuatnya aman bila server masih hidup.
$guard = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 2) -RepetitionDuration (New-TimeSpan -Days 3650)
$trigger = @($logon, $guard)
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force `
    -Description "Onchain Sonar: dashboard smart-money lokal (http://127.0.0.1:8787)" | Out-Null
Write-Host "Terpasang: tugas '$TaskName' (jalan saat login). Mulai sekarang:  Start-ScheduledTask -TaskName $TaskName"
