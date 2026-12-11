@echo off
title Clinic Booking - Server and Cloudflare
cd /d "%~dp0"

echo ========================================
echo       CLINIC BOOKING SYSTEM
echo ========================================

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    python -m venv .venv
)

echo Starting Flask server...
start "Clinic Flask" cmd /k "cd /d ""%~dp0"" && call .venv\Scripts\activate.bat && set FLASK_DEBUG=0 && python backend\app.py"

echo Waiting for Flask...
:WAIT
powershell -NoProfile -Command "try { (Invoke-WebRequest -UseBasicParsing http://127.0.0.1:5000 -TimeoutSec 2).StatusCode; exit 0 } catch { exit 1 }" >nul 2>&1
if errorlevel 1 (
    timeout /t 2 /nobreak >nul
    goto WAIT
)

echo Flask is ready!
echo Starting Cloudflare Quick Tunnel...

".\cloudflared.exe" tunnel --url http://127.0.0.1:5000

echo.
echo Cloudflare Tunnel stopped.
pause
