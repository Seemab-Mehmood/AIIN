@echo off
cd /d "%~dp0"
set "PY=%USERPROFILE%\.aiin_venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%~dp0.venv\Scripts\python.exe"
echo ========================================================================
echo  AIIN + AIIN Clinical — Instant Public HTTPS Go-Live Launcher
echo ========================================================================
echo 1. Starting local AIIN FastAPI server on port 8080...
start "AIIN Local Server" cmd /k "cd /d \"%~dp0\" && \"%PY%\" -u -m uvicorn backend.main:app --host 0.0.0.0 --port 8080 --proxy-headers --forwarded-allow-ips=*"
timeout /t 4 /nobreak >nul
echo 2. Opening public HTTPS tunnel (copy the https://*.lhr.life URL shown below)...
ssh -o StrictHostKeyChecking=no -o ServerAliveInterval=30 -R 80:127.0.0.1:8080 nokey@localhost.run
pause
