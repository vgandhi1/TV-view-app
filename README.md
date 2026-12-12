# Raspberry Pi Smart TV Ambient Dashboard

A self-hosted, 10-foot Smart TV household command center built from [`raspberry_pi_smart_tv_dashboard_blueprint.md`](./raspberry_pi_smart_tv_dashboard_blueprint.md), designed for **1920×1080 & 4K TVs** running on a **Raspberry Pi 4 (2GB/4GB/8GB) or Pi 5** (ARM64) via Docker, Caddy, and Chromium Kiosk Mode.

---

## Features

### Top Highlights Strip (Toggleable)
- **📈 Markets & Finance:** Live Yahoo Finance quotes and daily `%` changes for major indices (`S&P 500`, `NASDAQ`, `DOW`) plus your customizable stock/crypto watchlist (`NVDA`, `AAPL`, `MSFT`, `BTC-USD`, etc.).
- **🎉 Local Weekend Events:** Auto-discovers upcoming weekend events near your chosen city (defaults to **Moon Township, PA 15108 / Pittsburgh**), with 1-click **+ Pin** suggestions and custom event support in `/manage`.

### Core 10-Foot Glanceable Widgets (12-Column CSS Grid, Zero Scrollbars)
- **Top Bar:** Live clock, date, daypart pill, `⛶ Fullscreen` toggle, hyper-local weather, indoor temperature/humidity, security/delivery alert badge, and **`⚙ Controls & Phone`** (scannable QR code + slide-over settings/URL drawer).
- **Left Column:** **Daily Tasks & Family Chores** color-coded by household member with completion progress bar + **Evening Wind-Down Checklist** (local persistence + optional **Vikunja** / **Todoist** sync).
- **Center Column:**
  - **Live Parcel Tracker:** Amazon, UPS, USPS, FedEx, DHL with progress bars, glowing **"Out for Delivery"** alerts, per-parcel tracking QR codes, optional **Ship24**, and `POST /api/parcels/webhook`.
  - **Kitchen "What's for Dinner?" & Today's Agenda:** Tonight's meal with recipe QR code (local or **Mealie**), expiring pantry alerts, live ticking **Cooking Timers**, and daily calendar agenda.
  - **Hyper-Local Weather & Commute:** Free **Open-Meteo** API (no API key required) or optional OpenWeatherMap, **4-hour rain probability graph**, UV index, tomorrow's outlook, and live commute times.
- **Right Column:**
  - **Local City News:** Auto-fetches local RSS news for any city or US ZIP code you enter in `/manage` (defaults to **Moon Township, PA 15108**), with a scannable **QR code next to every headline**.
  - **Home & Energy Pulse:** Solar vs. home load kW sparkline, Indoor Air Quality ($CO_2$ / PM2.5), and **Security Check** badge (supports **Home Assistant** REST API or local state).
- **Bottom Ticker:** Smooth scrolling marquee for market quotes, weather alerts, traffic, deliveries, and local news.

### Customization & OLED Protection
- **Show / Hide Any Widget + Add Custom Widgets:** Toggle any of the 10 built-in widgets ON/OFF live from `/manage` (remaining panels auto-reflow cleanly), or add custom **Note**, **Countdown**, **QR Quick-Link**, and **Web/Chart Embed** widgets into any column.
- **Context-Aware Dayparting:** Auto-switches themes and priority layout for **Morning** (bright high-contrast), **Afternoon** (slate), and **Evening/Night** (true-black OLED dimmed).
- **OLED Burn-In Protection:** Subtle periodic **Pixel Shift** (`±4px`) + **Ambient Screensaver** cycling local photos from `./data/photos/` (or a drifting Ambient Earth clock).

---

## Hardware Compatibility

Runs smoothly on **Raspberry Pi 4 (2GB, 4GB, or 8GB RAM)** and **Raspberry Pi 5** using **Raspberry Pi OS (64-bit) with Desktop**:
- `dashboard-web` (`python:3.12-slim` ARM64) + `caddy` (`caddy:2-alpine` ARM64) use **~60–80 MB RAM total**.
- Chromium Kiosk Mode uses ~300–500 MB RAM — leaving **7+ GB RAM free** on a Raspberry Pi 4 8GB!

---

## Deploying to Your Raspberry Pi

### 1. Clone From GitHub Onto Your Raspberry Pi
SSH into your Pi (`ssh pi@tvdashboard.local`) and run:
```bash
git clone https://github.com/vgandhi1/TV-view-app.git ~/tv-dashboard
cd ~/tv-dashboard
chmod +x scripts/*.sh
```

### 2. Provision Docker, Caddy & Launch the Dashboard (Phases 1 & 2)
```bash
./scripts/setup-pi.sh
```
This installs Docker (if needed), creates `.env` from `.env.example`, and launches both the FastAPI app and the **Caddy** reverse proxy on port `80` (no `:3000` port number needed).

To also launch the optional **Vikunja** (`:3456`) and **Mealie** (`:9925`) companion containers:
```bash
docker compose --profile full up -d
```

### 3. Configure Direct HDMI Kiosk Mode (Phase 5 — Method 1)
```bash
./scripts/setup-kiosk.sh
sudo reboot
```
On reboot, your Pi boots straight into fullscreen borderless Chromium pointing to `http://localhost` with the mouse cursor hidden (`unclutter`) and screen blanking disabled.

### 4. Optional: HDMI-CEC Automatic TV Power Schedule (Phase 5 — Method 2)
```bash
# Default: TV ON at 7:00 AM, STANDBY at 11:00 PM
./scripts/setup-cec-schedule.sh 7 23
```

---

## How It Works Without a Custom Domain

You do **not** need to buy or configure a domain name. By default, Caddy listens on `:80` (`DASHBOARD_DOMAIN=:80`) and works over your home Wi-Fi automatically:

| Where You Open It | URL to Use | Notes |
| :--- | :--- | :--- |
| **TV plugged into the Pi via HDMI** | `http://localhost` | Opened automatically by `./scripts/setup-kiosk.sh`. |
| **Phone / Laptop on the same Wi-Fi** | `http://tvdashboard.local` & `http://tvdashboard.local/manage` | Works automatically via mDNS when Pi hostname is set to `tvdashboard` in Raspberry Pi Imager. |
| **Any Smart TV / Fire TV / Kiosk App** | `http://<your-pi-ip>` (e.g. `http://192.168.1.50`) | Always works even on TVs that don't support `.local` hostnames. Check your Pi's IP with `hostname -I`. |

### Optional: Using Your Own Domain With Automatic HTTPS (Caddy)
If you later decide to point a custom domain to the Pi, edit `.env`:
```env
DASHBOARD_DOMAIN=tv.yourdomain.com
PUBLIC_BASE_URL=https://tv.yourdomain.com
```
Then run `docker compose up -d` — Caddy automatically provisions and renews Let's Encrypt HTTPS certificates. (For local `.local` HTTPS, set `DASHBOARD_DOMAIN=tvdashboard.local` and uncomment `tls internal` in [`caddy/Caddyfile`](./caddy/Caddyfile).)

---

## Local Development & Testing (macOS / Linux)

```bash
cd app
uv venv && source .venv/bin/activate
uv pip install -e ".[dev]"
pytest
uvicorn server.main:app --host 0.0.0.0 --port 3000
```
Open in a normal browser tab:
- **TV Dashboard:** `http://localhost:3000`
- **Phone Companion / Controls:** `http://localhost:3000/manage`

### Keyboard Shortcuts on the TV View
- `F` — Toggle **True Fullscreen** (hides browser URL bar & tabs; press `Esc` or `F` to return)
- `C` — Open / Close **In-App Controls & URL Drawer**
- `M` — Preview **Morning Focus** (Bright)
- `A` — Preview **Afternoon Pulse** (Slate)
- `E` — Preview **Evening Ambient** (OLED True Black)
- `0` — Return to **Auto Dayparting**
- `S` — Toggle **Ambient Screensaver**
- `R` — Force refresh weather, markets, events & RSS feeds
