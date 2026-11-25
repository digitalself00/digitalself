#!/usr/bin/env bash
# ========================================================
# DigitalSelf Build & Container Deployment Script
# Builds Frontend, Backend Application, and Worker Containers
# ========================================================

set -euo pipefail

echo "=========================================================="
echo " Starting DigitalSelf Production Build"
echo "=========================================================="

# 1. Verify Environment File
if [ ! -f ".env" ]; then
    echo "[!] Warning: .env file not found. Creating from .env.example if available..."
    if [ -f ".env.example" ]; then
        cp .env.example .env
        echo "[+] Created .env from .env.example."
    fi
fi

# 2. Build Frontend Assets
echo "[1/3] Building React + Vite Frontend Bundle..."
if [ -d "src/fe-react" ]; then
    cd src/fe-react
    npm install
    npm run build
    cd ../..
    echo "[+] Frontend build completed successfully."
else
    echo "[!] Warning: src/fe-react directory not found. Skipping local npm build."
fi

# 3. Build Unified App Docker Image
echo "[2/3] Building Unified App Container (Dockerfile)..."
docker build -t digitalself-app:latest -f Dockerfile .
echo "[+] Unified app container built: digitalself-app:latest"

# 4. Build Background Worker Docker Image
echo "[3/3] Building PostgreSQL Background Worker Container (Dockerfile.worker)..."
docker build -t digitalself-worker:latest -f Dockerfile.worker .
echo "[+] Worker container built: digitalself-worker:latest"

echo "=========================================================="
echo " Build Completed Successfully!"
echo "=========================================================="
echo "To run the entire system with PGVector database:"
echo "  docker compose up -d"
echo ""
echo "To view worker logs:"
echo "  docker compose logs -f worker"
echo ""
echo "To view app logs:"
echo "  docker compose logs -f backend"
echo "=========================================================="
