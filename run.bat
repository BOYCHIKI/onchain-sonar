@echo off
REM Onchain Sonar - launcher Windows
REM   run.bat          -> mode live (butuh config.json)
REM   run.bat --demo   -> mode demo dengan data contoh
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist config.json (
  if not "%1"=="--demo" (
    copy config.example.json config.json >nul
    echo config.json dibuat dari contoh. Isi token Telegram dulu bila perlu.
  )
)
where py >nul 2>nul
if %errorlevel%==0 (py -3 sonar.py %*) else (python sonar.py %*)
pause
