#!/usr/bin/env bash
# ==============================================================================
# Phase 1 & 2: Raspberry Pi Provisioning & Docker Dashboard Launch
# Run on Raspberry Pi OS (64-bit) with Desktop:
#   chmod +x scripts/setup-pi.sh && ./scripts/setup-pi.sh
# ==============================================================================
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

echo "==> [1/4] Updating Raspberry Pi OS packages..."
sudo apt update && sudo apt upgrade -y

echo "==> [2/4] Checking Docker & Docker Compose..."
if ! command -v docker >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com -o /tmp/get-docker.sh
  sudo sh /tmp/get-docker.sh
  rm -f /tmp/get-docker.sh
  sudo usermod -aG docker "$USER"
  echo "    Docker installed. Added $USER to the docker group."
else
  echo "    Docker already installed: $(docker --version)"
fi

echo "==> [3/4] Bootstrapping .env configuration..."
if [ ! -f .env ]; then
  cp .env.example .env
  echo "    Created .env from .env.example (edit .env to set your city, lat/lon & API keys)."
else
  echo "    Existing .env found — keeping your configuration."
fi

mkdir -p data/photos

echo "==> [4/4] Building & starting Smart TV Dashboard container..."
if groups "$USER" | grep -q '\bdocker\b'; then
  docker compose up -d --build
else
  sudo docker compose up -d --build
  echo "    Note: Log out and back in so you can run 'docker' without sudo."
fi

PI_HOST="$(hostname -I | awk '{print $1}')"
echo ""
echo "======================================================================"
echo " Raspberry Pi Smart TV Dashboard is LIVE (via Caddy Reverse Proxy)!"
echo "   TV View:          http://${PI_HOST:-tvdashboard.local}  (or http://tvdashboard.local)"
echo "   Phone Companion:  http://${PI_HOST:-tvdashboard.local}/manage"
echo "   Custom HTTPS URL: Set DASHBOARD_DOMAIN=tv.yourdomain.com in .env"
echo "   Optional stack:   docker compose --profile full up -d (Vikunja + Mealie)"
echo "======================================================================"
