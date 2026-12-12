"""Configuration management combining .env variables and runtime overrides."""

from __future__ import annotations

import os
import socket
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

# Load .env from workspace root or app parent if present
_SERVER_DIR = Path(__file__).resolve().parent
APP_DIR = _SERVER_DIR.parent
ROOT_DIR = APP_DIR.parent

for candidate in (ROOT_DIR / ".env", APP_DIR / ".env"):
    if candidate.exists():
        load_dotenv(candidate)
        break


def _detect_lan_ip() -> str:
    """Best-effort local LAN IP detection for mobile QR handoff URLs."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.2)
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        return "localhost"


def _parse_float(value: str | None, default: float) -> float:
    try:
        return float(value) if value not in (None, "") else default
    except ValueError:
        return default


def _parse_int(value: str | None, default: int) -> int:
    try:
        return int(value) if value not in (None, "") else default
    except ValueError:
        return default


def _parse_csv(value: str | None, default: list[str]) -> list[str]:
    if not value:
        return list(default)
    items = [item.strip() for item in value.split(",") if item.strip()]
    return items or list(default)


DEFAULT_RSS_FEEDS = [
    "https://feeds.npr.org/1001/rss.xml",
    "https://hnrss.org/frontpage?count=8",
]

DEFAULT_MARKET_WATCHLIST = [
    "^GSPC",
    "^IXIC",
    "^DJI",
    "NVDA",
    "AAPL",
    "MSFT",
    "BTC-USD",
]


class Settings:
    """Runtime settings backed by environment variables."""

    def __init__(self) -> None:
        self.data_dir = Path(os.getenv("DATA_DIR", str(ROOT_DIR / "data")))
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.photos_dir = self.data_dir / "photos"
        self.photos_dir.mkdir(parents=True, exist_ok=True)

        self.port = _parse_int(os.getenv("PORT"), 3000)
        self.tz = os.getenv("TZ", "America/New_York")
        self.household_name = os.getenv("HOUSEHOLD_NAME", "Home Command")
        self.city_name = os.getenv("CITY_NAME", "Moon Township, PA")
        self.zip_code = os.getenv("ZIP_CODE", "15108")
        self.latitude = _parse_float(os.getenv("LATITUDE"), 40.5176)
        self.longitude = _parse_float(os.getenv("LONGITUDE"), -80.2145)
        self.temp_unit = os.getenv("TEMP_UNIT", "fahrenheit").lower()
        self.clock_format = os.getenv("CLOCK_FORMAT", "12h").lower()

        self.openweather_api_key = os.getenv("OPENWEATHER_API_KEY", "").strip()
        self.news_rss_feeds = _parse_csv(os.getenv("NEWS_RSS_FEEDS"), DEFAULT_RSS_FEEDS)
        self.market_watchlist = _parse_csv(os.getenv("MARKET_WATCHLIST"), DEFAULT_MARKET_WATCHLIST)

        self.parcel_api_key = os.getenv("PARCEL_API_KEY", "").strip()
        self.parcel_provider = os.getenv("PARCEL_PROVIDER", "local").strip().lower()

        self.vikunja_url = os.getenv("VIKUNJA_URL", "").strip().rstrip("/")
        self.vikunja_token = os.getenv("VIKUNJA_TOKEN", "").strip()
        self.todoist_api_token = os.getenv("TODOIST_API_TOKEN", "").strip()

        self.home_assistant_url = os.getenv("HOME_ASSISTANT_URL", "").strip().rstrip("/")
        self.home_assistant_token = os.getenv("HOME_ASSISTANT_TOKEN", "").strip()
        self.ha_entities = {
            "indoor_temp": os.getenv("HA_INDOOR_TEMP_ENTITY", "sensor.living_room_temperature"),
            "energy_kw": os.getenv("HA_ENERGY_KW_ENTITY", "sensor.home_power_kw"),
            "solar_kw": os.getenv("HA_SOLAR_KW_ENTITY", "sensor.solar_power_kw"),
            "co2": os.getenv("HA_CO2_ENTITY", "sensor.living_room_co2"),
            "pm25": os.getenv("HA_PM25_ENTITY", "sensor.living_room_pm25"),
            "front_door": os.getenv("HA_FRONT_DOOR_LOCK_ENTITY", "lock.front_door"),
            "garage_door": os.getenv("HA_GARAGE_DOOR_ENTITY", "cover.garage_door"),
        }

        self.mealie_url = os.getenv("MEALIE_URL", "").strip().rstrip("/")
        self.mealie_token = os.getenv("MEALIE_TOKEN", "").strip()
        self.grocy_url = os.getenv("GROCY_URL", "").strip().rstrip("/")
        self.grocy_api_key = os.getenv("GROCY_API_KEY", "").strip()

        self.immich_url = os.getenv("IMMICH_URL", "").strip().rstrip("/")
        self.immich_api_key = os.getenv("IMMICH_API_KEY", "").strip()

        self.screensaver_idle_minutes = _parse_int(os.getenv("SCREENSAVER_IDLE_MINUTES"), 30)
        self.pixel_shift_interval_sec = _parse_int(os.getenv("PIXEL_SHIFT_INTERVAL_SEC"), 180)
        self.pixel_shift_max_px = _parse_int(os.getenv("PIXEL_SHIFT_MAX_PX"), 4)

        self.morning_start_hour = _parse_int(os.getenv("MORNING_START_HOUR"), 6)
        self.afternoon_start_hour = _parse_int(os.getenv("AFTERNOON_START_HOUR"), 10)
        self.evening_start_hour = _parse_int(os.getenv("EVENING_START_HOUR"), 18)
        self.night_start_hour = _parse_int(os.getenv("NIGHT_START_HOUR"), 23)

        self.dashboard_domain = os.getenv("DASHBOARD_DOMAIN", "").strip()
        self.http_port = _parse_int(os.getenv("HTTP_PORT"), 80)
        configured_url = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
        if configured_url:
            self.public_base_url = configured_url
        elif self.dashboard_domain and not self.dashboard_domain.startswith(":"):
            scheme = "http" if self.dashboard_domain.endswith(".local") else "https"
            self.public_base_url = f"{scheme}://{self.dashboard_domain}"
        elif self.dashboard_domain:
            # Behind Caddy on HTTP_PORT (default 80 -> clean URL with no port)
            port_suffix = "" if self.http_port == 80 else f":{self.http_port}"
            self.public_base_url = f"http://{_detect_lan_ip()}{port_suffix}"
        else:
            self.public_base_url = f"http://{_detect_lan_ip()}:{self.port}"

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "tz": self.tz,
            "household_name": self.household_name,
            "city_name": self.city_name,
            "zip_code": self.zip_code,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "temp_unit": self.temp_unit,
            "clock_format": self.clock_format,
            "news_rss_feeds": self.news_rss_feeds,
            "market_watchlist": self.market_watchlist,
            "screensaver_idle_minutes": self.screensaver_idle_minutes,
            "pixel_shift_interval_sec": self.pixel_shift_interval_sec,
            "pixel_shift_max_px": self.pixel_shift_max_px,
            "morning_start_hour": self.morning_start_hour,
            "afternoon_start_hour": self.afternoon_start_hour,
            "evening_start_hour": self.evening_start_hour,
            "night_start_hour": self.night_start_hour,
            "public_base_url": self.public_base_url,
            "integrations": {
                "weather": "openweathermap" if self.openweather_api_key else "open-meteo",
                "vikunja": bool(self.vikunja_url and self.vikunja_token),
                "todoist": bool(self.todoist_api_token),
                "ship24": bool(self.parcel_api_key and self.parcel_provider == "ship24"),
                "home_assistant": bool(self.home_assistant_url and self.home_assistant_token),
                "mealie": bool(self.mealie_url and self.mealie_token),
                "grocy": bool(self.grocy_url and self.grocy_api_key),
                "immich": bool(self.immich_url and self.immich_api_key),
            },
        }


settings = Settings()
