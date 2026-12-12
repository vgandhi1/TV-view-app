#!/usr/bin/env bash
# ==============================================================================
# Phase 5 (Method 2): HDMI-CEC Automatic TV Power Schedule
# Installs cec-utils and configures cron to turn TV ON at 7:00 AM and STANDBY at 11:00 PM.
# Usage: ./scripts/setup-cec-schedule.sh [ON_HOUR=7] [OFF_HOUR=23]
# ==============================================================================
set -euo pipefail

ON_HOUR="${1:-7}"
OFF_HOUR="${2:-23}"

echo "==> [1/2] Installing cec-utils..."
sudo apt update && sudo apt install -y cec-utils

echo "==> [2/2] Installing HDMI-CEC cron schedule (ON at ${ON_HOUR}:00, STANDBY at ${OFF_HOUR}:00)..."
TMP_CRON="$(mktemp)"
crontab -l 2>/dev/null | grep -v "tv-dashboard-cec" > "$TMP_CRON" || true

cat >> "$TMP_CRON" <<EOF
0 ${ON_HOUR} * * * echo "on 0" | /usr/bin/cec-client -s -d 1 >/dev/null 2>&1 # tv-dashboard-cec-on
0 ${OFF_HOUR} * * * echo "standby 0" | /usr/bin/cec-client -s -d 1 >/dev/null 2>&1 # tv-dashboard-cec-off
EOF

crontab "$TMP_CRON"
rm -f "$TMP_CRON"

echo "HDMI-CEC schedule installed! Verify with: crontab -l"
echo "Test manually:"
echo '  Turn TV On:       echo "on 0" | cec-client -s -d 1'
echo '  TV Standby:       echo "standby 0" | cec-client -s -d 1'
