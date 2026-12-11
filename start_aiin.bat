@echo off
cd /d "%~dp0"
set "PY=%USERPROFILE%\.aiin_venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%~dp0.venv\Scripts\python.exe"
echo Starting AIIN ^& AIIN Clinical (MedGemma) on http://127.0.0.1:8080 ...
"%PY%" -u -m uvicorn backend.main:app --host 0.0.0.0 --port 8080 --proxy-headers --forwarded-allow-ips=*
pause
