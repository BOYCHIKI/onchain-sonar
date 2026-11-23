# Mencabut tugas auto-start Onchain Sonar (data dan konfigurasi tidak disentuh).
param([string]$TaskName = "OnchainSonar")
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Tugas '$TaskName' dicabut."
} else { Write-Host "Tugas '$TaskName' tidak ditemukan." }
