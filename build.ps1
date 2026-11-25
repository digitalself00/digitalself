# ========================================================
# DigitalSelf Build Script for Windows (PowerShell)
# Builds Frontend, Backend Application, and Worker Containers
# ========================================================

$ErrorActionPreference = "Stop"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host " Starting DigitalSelf Production Build" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Check .env file
if (-not (Test-Path ".env")) {
    Write-Host "[!] Warning: .env file not found." -ForegroundColor Yellow
}

# 2. Build Frontend
Write-Host "[1/3] Building React + Vite Frontend Bundle..." -ForegroundColor Green
if (Test-Path "src/fe-react") {
    Push-Location "src/fe-react"
    npm install
    npm run build
    Pop-Location
    Write-Host "[+] Frontend build completed successfully." -ForegroundColor Green
}

# 3. Build Unified App Docker Image
Write-Host "[2/3] Building Unified App Container (Dockerfile)..." -ForegroundColor Green
docker build -t digitalself-app:latest -f Dockerfile .
Write-Host "[+] Unified app container built: digitalself-app:latest" -ForegroundColor Green

# 4. Build Worker Docker Image
Write-Host "[3/3] Building PostgreSQL Background Worker Container (Dockerfile.worker)..." -ForegroundColor Green
docker build -t digitalself-worker:latest -f Dockerfile.worker .
Write-Host "[+] Worker container built: digitalself-worker:latest" -ForegroundColor Green

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host " Build Completed Successfully!" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "To run the entire system with PGVector database:"
Write-Host "  docker compose up -d"
Write-Host "To view worker logs:"
Write-Host "  docker compose logs -f worker"
