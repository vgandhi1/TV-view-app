# 📺 Raspberry Pi Smart TV Dashboard: Architecture & Setup Blueprint

This guide provides a complete roadmap to building, hosting, and displaying a custom, self-hosted "ambient" Smart TV dashboard powered by a Raspberry Pi. 

Designed for 10-foot viewing (living room or kitchen TV), this dashboard acts as a central household command center—combining essential daily utilities with innovative, quality-of-life automations.

---

## 💡 1. Core & Innovative Feature Ideas

### The Essentials (High-Glanceability Widgets)
* **Hyper-Local Weather & Commute:** Current conditions, 4-hour rain probability graph, UV index, and live traffic/transit times to work or school.
* **Local & Curated News Ticker:** Auto-scrolling RSS feed pulling from local news outlets, tech blogs, or specific subreddits without clickbait.
* **Live Parcel Tracker:** Automatic tracking of incoming Amazon, USPS, UPS, and FedEx packages (via email parsing or APIs like 17TRACK/Ship24) showing delivery status and "Out for Delivery" alerts.
* **Daily Tasks & Family Chores:** Synced two-way with Google Tasks, Todoist, or a self-hosted **Vikunja** / **Grocy** instance, featuring a visual progress bar for daily household completion.

### 🌟 Innovative "Next-Level" Features
1. **Context-Aware "Dayparting" UI:** 
   * **Morning (6 AM – 10 AM):** High-contrast, bright mode focusing on weather, commute traffic, calendar events, and daily tasks.
   * **Afternoon (10 AM – 6 PM):** Focuses on package deliveries, chore lists, and dinner prep/meal plan reminders.
   * **Evening/Night (6 PM – 11 PM):** Automatically shifts to an OLED-friendly dark mode with dimmed brightness, displaying tomorrow's weather, relaxing ambient art/photos, and a wind-down checklist.
2. **QR Code "Send-to-Phone" Handoff:**
   * Since a TV isn't a touchscreen, place a tiny dynamic QR code next to news headlines, recipes, or parcel tracking numbers. Scanning it with your phone immediately opens the full article or tracking page on your mobile browser.
3. **Smart Home & Energy Pulse (Home Assistant Integration):**
   * Display live solar/energy usage, indoor air quality ($CO_2$ / PM2.5), or a "Security Check" badge at night showing if doors are locked and garage doors are closed.
4. **Screen Burn-In Protection ("Pixel Shift" & Ambient Screensaver):**
   * Periodically shifts UI elements by 2–5 pixels to protect OLED/LED TV panels, and cycles to a high-resolution family photo frame (via self-hosted **Immich**) or live Earth satellite view if no motion is detected in the room.
5. **Kitchen & Pantry "What's for Dinner?" Widget:**
   * Pulls a weekly meal plan and highlights ingredients expiring soon (using **Grocy** or **Mealie**), plus active cooking timers triggered via voice or phone.

---

## 🛠️ 2. Recommended Tech Stack

You have two paths depending on how much custom coding you want to do:

### Option A: The Low-Code / Modular Route (Fastest Setup)
* **Engine:** **MagicMirror²** or **Home Assistant (Kiosk Mode)**
* **Pros:** Thousands of pre-built community modules (MMM-Parcel, MMM-Todoist, MMM-Weather).
* **Cons:** Harder to customize into a sleek, modern, responsive grid layout.

### Option B: The Custom Web App Route (Best Aesthetics & Flexibility)
* **Frontend:** **React (Vite) + Tailwind CSS** or **SvelteKit** (Lightweight, smooth 60fps animations, easy CSS Grid layout for 1080p/4K TVs).
* **Backend / API Aggregator:** **Node.js (Express)** or **Python (FastAPI)** running locally on the Pi to fetch external APIs, cache data (preventing rate limits), and handle webhooks.
* **Deployment:** **Docker & Docker Compose** (keeps dependencies clean and allows easy updates).
* **TV Display Mode:** **Chromium Browser in Kiosk Mode** (or casting via a Chromecast/Fire TV stick pointing to `http://raspberrypi.local:3000`).

---

## ⚙️ 3. Step-by-Step Setup Instructions

### Phase 1: Prepare the Raspberry Pi
1. **OS Selection:** Flash **Raspberry Pi OS (64-bit) with Desktop** using the Raspberry Pi Imager (recommended for Raspberry Pi 4 or Pi 5 with at least 2GB–4GB RAM).
2. **Enable SSH & Set Hostname:** In the Imager settings, set the hostname to `tvdashboard` (accessible via `tvdashboard.local`) and enable SSH.
3. **Update the System:**
   ```bash
   sudo apt update && sudo apt upgrade -y
   ```
4. **Install Docker & Docker Compose:**
   ```bash
   curl -fsSL https://get.docker.com -o get-docker.sh
   sudo sh get-docker.sh
   sudo usermod -aG docker $USER
   # Log out and back in for group changes to take effect
   ```

---

### Phase 2: Project Architecture & Docker Setup
Create a directory for your self-hosted dashboard stack:
```bash
mkdir -p ~/tv-dashboard && cd ~/tv-dashboard
```

Create a `docker-compose.yml` file to run your custom web app alongside helpful self-hosted companion services (like **Mealie** for meal planning or **Vikunja** for chores):

```yaml
version: '3.8'

services:
  dashboard-web:
    build: ./app
    container_name: tv-dashboard-ui
    restart: unless-stopped
    ports:
      - "3000:3000"
    environment:
      - TZ=America/New_York
      - OPENWEATHER_API_KEY=your_api_key_here
      - PARCEL_API_KEY=your_tracking_key_here
    volumes:
      - ./data:/app/data

  # Optional: Self-hosted To-Do & Chore Backend
  vikunja:
    image: vikunja/vikunja:latest
    container_name: tv-chores-api
    restart: unless-stopped
    ports:
      - "3456:3456"
    volumes:
      - ./vikunja-files:/app/vikunja/files
```

---

### Phase 3: Designing the TV UI (10-Foot Interface Rules)
When building your frontend (`./app`), follow these strict TV design guidelines:
* **Resolution:** Target `1920x1080` (1080p) with `overflow: hidden` so scrollbars never appear.
* **Typography:** Minimum font size of `18px` for secondary labels and `28px–48px` for primary info (tasks, weather, headlines). Use clean sans-serif fonts like *Inter* or *Plus Jakarta Sans*.
* **Layout Grid (12-Column CSS Grid):**
  * **Top Bar (10% height):** Clock, Date, Current Weather, Indoor Temp, and Active Alerts.
  * **Left Column (35% width):** Daily Tasks & Family Chores (color-coded by person).
  * **Center Column (40% width):** Live Parcel Tracking cards + Calendar Agenda / Meal Plan.
  * **Right Column (25% width):** Local News Feed with QR codes + Smart Home Status.
  * **Bottom Ticker (5% height):** Smooth scrolling local transit/weather alerts.

---

### Phase 4: Connecting Data Sources (APIs & Self-Hosted Feeds)
| Widget | Recommended Data Source / API | Notes |
| :--- | :--- | :--- |
| **Weather** | **Open-Meteo API** or **OpenWeatherMap** | Open-Meteo is completely free, requires no API key, and offers hyper-local hourly forecasts. |
| **Local News** | **RSS-to-JSON** (e.g., `rss-parser` in Node.js) | Pull XML/RSS feeds directly from local news websites (e.g., local CBS/NBC affiliates, local subreddits via `.rss`). |
| **Parcel Tracking** | **Ship24 API**, **17TRACK**, or **Home Assistant `mail_and_packages`** | *Pro Tip:* Forward shipping confirmation emails to a dedicated Gmail account and parse tracking numbers automatically. |
| **Tasks & Chores** | **Todoist API**, **Google Tasks**, or **Vikunja API** | Use webhooks or poll every 60 seconds so checking off a chore on your phone updates the TV almost instantly. |

---

### Phase 5: Configuring the TV Display (Kiosk Mode)

You have two ways to display the dashboard on your TV:

#### Method 1: Direct HDMI Connection (Pi plugged directly into the TV)
Configure the Raspberry Pi to boot straight into fullscreen Chromium without showing a desktop, cursor, or screen sleep:

1. **Install Unclutter (hides the mouse cursor):**
   ```bash
   sudo apt install -y unclutter
   ```
2. **Create an Autostart Script:**
   ```bash
   mkdir -p ~/.config/autostart
   nano ~/.config/autostart/kiosk.desktop
   ```
3. **Add the following configuration:**
   ```ini
   [Desktop Entry]
   Type=Application
   Name=TV Dashboard Kiosk
   Exec=chromium-browser --noerrdialogs --disable-infobars --kiosk http://localhost:3000 --incognito --disable-translate --no-first-run --fast --fast-start --disable-features=TranslateUI
   X-GNOME-Autostart-enabled=true
   ```
4. **Disable Screen Blanking:**
   Run `sudo raspi-config` $\rightarrow$ **Display Options** $\rightarrow$ **Screen Blanking** $\rightarrow$ Select **No**.

#### Method 2: Wireless TV Display (Pi tucked away in a closet/rack)
If your Raspberry Pi is stored away from your TV:
* **Smart TV Browser / Downloader App:** Open your TV's built-in web browser (or install *Fully Kiosk Browser* on Android/Google TV / Fire TV) and bookmark `http://tvdashboard.local:3000`.
* **HDMI-CEC Automation:** If wired via HDMI, install `cec-utils` (`sudo apt install cec-utils`) on the Pi so a cron job can automatically turn the TV on at 7:00 AM and power it off at 11:00 PM:
  ```bash
  # Turn TV On
  echo "on 0" | cec-client -s -d 1
  # Put TV in Standby
  echo "standby 0" | cec-client -s -d 1
  ```

---

## 🚀 4. Recommended Build Roadmap
1. **Week 1:** Set up Raspberry Pi, install Docker, and launch a basic web page displaying the clock, Open-Meteo weather, and local RSS news.
2. **Week 2:** Connect your task manager (Todoist/Google Tasks/Vikunja) and style the 1080p grid layout for readability from your couch.
3. **Week 3:** Integrate parcel tracking and add the QR-code handoff feature.
4. **Week 4:** Add Dayparting (auto dark mode at night), OLED pixel-shifting, and HDMI-CEC auto-power scheduling.