# One-click launcher for AutoFlow AI (FastAPI Backend + Streamlit Dashboard)
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvPython = Join-Path $ProjectRoot "venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Error "Virtual environment not found at $VenvPython"
    exit 1
}

Write-Host "Starting AutoFlow AI FastAPI Backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$ProjectRoot'; & '$VenvPython' -m uvicorn app.main:app --reload"

Start-Sleep -Seconds 2

Write-Host "Starting AutoFlow AI Streamlit Dashboard on http://localhost:8501 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$ProjectRoot'; & '$VenvPython' -m streamlit run dashboard\app.py"
