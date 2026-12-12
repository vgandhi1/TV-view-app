#!/usr/bin/env bash
# ==============================================================================
# Phase 5 (Method 1): Direct HDMI Chromium Kiosk Mode Setup on Raspberry Pi
# Hides cursor via unclutter, creates autostart kiosk entry, disables blanking.
# ==============================================================================
set -euo pipefail

DASHBOARD_URL="${1:-http://localhost}"

echo "==> [1/4] Installing unclutter (hides idle mouse cursor)..."
sudo apt update && sudo apt install -y unclutter

echo "==> [2/4] Detecting Chromium binary..."
CHROMIUM_BIN="$(command -v chromium-browser || command -v chromium || echo chromium-browser)"
echo "    Using: $CHROMIUM_BIN"

echo "==> [3/4] Creating ~/.config/autostart/kiosk.desktop & unclutter autostart..."
mkdir -p "$HOME/.config/autostart"

cat > "$HOME/.config/autostart/kiosk.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=TV Dashboard Kiosk
Exec=$CHROMIUM_BIN --noerrdialogs --disable-infobars --kiosk $DASHBOARD_URL --incognito --disable-translate --no-first-run --fast --fast-start --disable-features=TranslateUI --autoplay-policy=no-user-gesture-required
X-GNOME-Autostart-enabled=true
EOF

cat > "$HOME/.config/autostart/unclutter.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Hide Idle Cursor
Exec=unclutter -idle 2 -root
X-GNOME-Autostart-enabled=true
EOF

echo "==> [4/4] Disabling screen blanking..."
if command -v raspi-config >/dev/null 2>&1; then
  sudo raspi-config nonint do_blanking 1 || true
  echo "    Disabled screen blanking via raspi-config."
else
  echo "    raspi-config not found; disable screen blanking in your desktop settings."
fi

echo ""
echo "Kiosk setup complete! Reboot your Raspberry Pi to launch straight into the TV dashboard:"
echo "  sudo reboot"
