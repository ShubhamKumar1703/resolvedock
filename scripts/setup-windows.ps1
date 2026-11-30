<#
.SYNOPSIS
    Sets up the ResolveDock local development environment on Windows.
.DESCRIPTION
    Creates the Python 3.12 virtual environment, installs backend dependencies,
    installs frontend npm dependencies, and initializes .env files from examples
    if they do not already exist.
#>

$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RootDir "backend"
$FrontendDir = Join-Path $RootDir "frontend"

Write-Host "=== ResolveDock Windows Setup ===" -ForegroundColor Cyan

# Verify prerequisites
Write-Host "`n[1/4] Checking prerequisites..." -ForegroundColor Yellow
py -3.12 --version
node --version
npm --version
git --version

# Backend setup
Write-Host "`n[2/4] Setting up Python 3.12 backend..." -ForegroundColor Yellow
Push-Location $BackendDir
try {
    if (-not (Test-Path ".venv")) {
        py -3.12 -m venv .venv
    }
    & ".\.venv\Scripts\python.exe" -m pip install --upgrade pip
    & ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt

    if (-not (Test-Path ".env")) {
        Copy-Item ".env.example" ".env"
        Write-Host "Created backend\.env from .env.example" -ForegroundColor Green
    }
} finally {
    Pop-Location
}

# Frontend setup
Write-Host "`n[3/4] Setting up Next.js frontend..." -ForegroundColor Yellow
Push-Location $FrontendDir
try {
    npm install
    if (-not (Test-Path ".env.local")) {
        Copy-Item ".env.example" ".env.local"
        Write-Host "Created frontend\.env.local from .env.example" -ForegroundColor Green
    }
} finally {
    Pop-Location
}

Write-Host "`n[4/4] Setup complete!" -ForegroundColor Green
Write-Host "Next steps:"
Write-Host "  Backend : cd backend; .\.venv\Scripts\Activate.ps1; uvicorn app.main:app --reload --port 8000"
Write-Host "  Frontend: cd frontend; npm run dev"
