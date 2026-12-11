$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$LocalVenvPython = Join-Path $env:USERPROFILE ".aiin_venv\Scripts\python.exe"
$ProjectVenvPython = Join-Path $Root ".venv\Scripts\python.exe"

$VenvPython = if (Test-Path $LocalVenvPython) { $LocalVenvPython } else { $ProjectVenvPython }

if (-not (Test-Path $VenvPython)) {
    Write-Error "Virtual environment not found. Create %USERPROFILE%\.aiin_venv or .venv with requirements.txt."
    exit 1
}

Write-Host "Starting AIIN & AIIN Clinical (MedGemma) on http://127.0.0.1:8080 ..." -ForegroundColor Red
Set-Location $Root
& $VenvPython -u -m uvicorn backend.main:app --host 0.0.0.0 --port 8080 --proxy-headers --forwarded-allow-ips="*"
