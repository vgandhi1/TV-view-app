# Raspberry Pi Smart TV Ambient Dashboard

A self-hosted, 10-foot Smart TV household command center built from [`raspberry_pi_smart_tv_dashboard_blueprint.md`](./raspberry_pi_smart_tv_dashboard_blueprint.md), designed for **1920×1080 & 4K TVs** running on a **Raspberry Pi 4 or Pi 5** (ARM64) via Docker + Chromium Kiosk Mode.

---

## Features Implemented

### Core 10-Foot Glanceable Widgets (12-Column CSS Grid, Zero Scrollbars)
- **Top Bar (~10% height):** Live clock, date, daypart indicator pill, hyper-local current weather, indoor temperature/humidity, priority alert/security badge, and a scannable **Phone Companion QR Code** (`/manage`).
- **Left Column (~35% width):** **Daily Tasks & Family Chores** color-coded by household member with a visual completion progress bar, plus **Evening Wind-Down Checklist** in night mode. Supports local storage + optional **Vikunja** / **Todoist** two-way polling.
- **Center Column (~40% width):**
  - **Hyper-Local Weather & Commute:** Live **Open-Meteo** API (free, no API key required) or optional OpenWeatherMap, **4-hour rain probability bar chart**, UV index, tomorrow's outlook, and live commute/transit times.
  - **Live Parcel Tracker:** Tracks Amazon, UPS, USPS, FedEx, and DHL deliveries with progress bars, glowing **"Out for Delivery"** alerts, per-parcel **QR code handoff**, optional **Ship24** sync, and webhook ingestion (`POST /api/parcels/webhook`).
  - **Kitchen "What's for Dinner?" & Calendar Agenda:** Tonight's meal with recipe QR code (local or **Mealie**), expiring pantry alerts, live ticking **Cooking Timers** (`POST /api/timers`), and today's calendar agenda.
- **Right Column (~25% width):**
  - **Local & Curated News Feed:** Live RSS 2.0 & Atom XML aggregator with a scannable **QR code next to every headline** ("Send-to-Phone" handoff).
  - **Smart Home & Energy Pulse:** Live solar vs. home power kW with SVG sparkline, Indoor Air Quality ($CO_2$ / PM2.5), and **Security Check** badge (supports **Home Assistant** REST API or local state).
- **Bottom Ticker (~5% height):** Smooth GPU-accelerated scrolling marquee for weather advisories, transit updates, "Out for Delivery" alerts, and top headlines.

### Innovative Next-Level Features
- **Context-Aware Dayparting:**
  - **Morning (6 AM – 10 AM):** Bright, high-contrast daylight theme prioritizing Weather, Commute, Calendar, and Tasks.
  - **Afternoon (10 AM – 6 PM):** Sleek slate theme emphasizing Live Parcel Deliveries, Chores, and Dinner Prep.
  - **Evening / Night (6 PM – 6 AM):** True-black OLED-friendly dimmed theme highlighting Tomorrow's Forecast, Security Check, and Wind-Down Checklist.
- **OLED Burn-In Protection:** Automatic subtle **Pixel Shift** (`±4px` every 3 minutes) + **Ambient Screensaver** displaying your family photos from `./data/photos/` (or a drifting Ambient Earth clock if no photos are added yet).
- **Real-Time Phone Companion (`/manage`):** Scan the QR code on the TV to check off chores, add packages, start cooking timers, switch themes, or toggle the screensaver—updates push to the TV immediately over Server-Sent Events (`/api/events`).

---

## Deploying to Your Raspberry Pi

### 1. Copy the Project to Your Pi
```bash
scp -r TV-view-app pi@tvdashboard.local:~/tv-dashboard
ssh pi@tvdashboard.local
cd ~/tv-dashboard
```

### 2. Provision Docker, Caddy & Launch the Dashboard (Phases 1 & 2)
```bash
chmod +x scripts/*.sh
./scripts/setup-pi.sh
```
This launches both the FastAPI app and a **Caddy** reverse proxy (`caddy:2-alpine`) so your dashboard is immediately available on a clean URL with no port number:
- **TV View:** `http://tvdashboard.local` (or `http://<raspberry-pi-ip>`)
- **Phone Companion:** `http://tvdashboard.local/manage`

#### Using a Custom Domain with Automatic HTTPS (Caddy)
Edit `.env` to set your domain, city, latitude/longitude, timezone, RSS feeds, and optional API keys:
```env
DASHBOARD_DOMAIN=tv.yourdomain.com
PUBLIC_BASE_URL=https://tv.yourdomain.com
```
Then apply changes (Caddy will automatically provision and renew TLS certificates):
```bash
docker compose up -d
```
For local-only HTTPS on `.local` / `.home.arpa`, set `DASHBOARD_DOMAIN=tvdashboard.local` and uncomment `tls internal` in [`caddy/Caddyfile`](./caddy/Caddyfile).

To also launch the optional **Vikunja** (`:3456`) and **Mealie** (`:9925`) companion containers:
```bash
docker compose --profile full up -d
```

### 3. Configure Direct HDMI Kiosk Mode (Phase 5 — Method 1)
```bash
./scripts/setup-kiosk.sh
sudo reboot
```

### 4. Optional: HDMI-CEC Automatic TV On/Off Schedule (Phase 5 — Method 2)
```bash
# Default: TV ON at 7:00 AM, STANDBY at 11:00 PM
./scripts/setup-cec-schedule.sh 7 23
```

---

## Local Development & Testing (macOS / Linux)

```bash
cd app
uv venv && source .venv/bin/activate
uv pip install -e ".[dev]"
pytest
uvicorn server.main:app --host 0.0.0.0 --port 3000
```
Open:
- **TV Dashboard:** `http://localhost:3000`
- **Phone Companion:** `http://localhost:3000/manage`

### Keyboard Shortcuts on the TV View
- `F` — Toggle **True Fullscreen** (hides browser URL bar & tabs)
- `M` — Preview **Morning Focus** (Bright)
- `A` — Preview **Afternoon Pulse** (Slate)
- `E` — Preview **Evening Ambient** (OLED True Black)
- `0` — Return to **Auto Dayparting**
- `S` — Toggle **Ambient Screensaver**
- `R` — Force refresh weather & RSS feeds
