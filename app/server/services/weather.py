"""Hyper-local weather (Open-Meteo + optional OpenWeatherMap), 4-hour rain graph, UV & commute."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

import httpx

from ..config import settings

WMO_CODES: dict[int, tuple[str, str]] = {
    0: ("Clear Sky", "sun"),
    1: ("Mainly Clear", "sun-cloud"),
    2: ("Partly Cloudy", "sun-cloud"),
    3: ("Overcast", "cloud"),
    45: ("Foggy", "fog"),
    48: ("Rime Fog", "fog"),
    51: ("Light Drizzle", "rain"),
    53: ("Drizzle", "rain"),
    55: ("Heavy Drizzle", "rain"),
    61: ("Light Rain", "rain"),
    63: ("Rain", "rain"),
    65: ("Heavy Rain", "rain-heavy"),
    71: ("Light Snow", "snow"),
    73: ("Snow", "snow"),
    75: ("Heavy Snow", "snow"),
    80: ("Rain Showers", "rain"),
    81: ("Moderate Showers", "rain-heavy"),
    82: ("Heavy Showers", "rain-heavy"),
    95: ("Thunderstorm", "storm"),
    96: ("Thunderstorm & Hail", "storm"),
    99: ("Severe Thunderstorm", "storm"),
}

_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_SEC = 600  # 10 minutes


def _uv_level(uv: float) -> str:
    if uv < 3:
        return "Low"
    if uv < 6:
        return "Moderate"
    if uv < 8:
        return "High"
    if uv < 11:
        return "Very High"
    return "Extreme"


def _format_hour(iso_str: str, clock_format: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_str)
        if clock_format == "24h":
            return dt.strftime("%H:00")
        hour = dt.hour % 12 or 12
        suffix = "AM" if dt.hour < 12 else "PM"
        return f"{hour}{suffix}"
    except ValueError:
        return iso_str[-5:]


def _fallback_weather(city: str, unit: str, clock_format: str) -> dict[str, Any]:
    """Deterministic graceful fallback when running offline."""
    now_h = datetime.now().hour
    is_c = unit == "celsius"
    temp = 19 if is_c else 66
    feels = 18 if is_c else 65
    high = 22 if is_c else 72
    low = 13 if is_c else 55
    unit_sym = "°C" if is_c else "°F"

    hourly = []
    probs = [10, 20, 45, 30]
    deltas = [0, 1, 2, 1]
    for i in range(4):
        h = (now_h + i + 1) % 24
        if clock_format == "24h":
            label = f"{h:02d}:00"
        else:
            label = f"{h % 12 or 12}{'AM' if h < 12 else 'PM'}"
        hourly.append(
            {
                "label": label,
                "rain_prob": probs[i],
                "temp": temp + deltas[i],
                "icon": "rain" if probs[i] >= 40 else "sun-cloud",
            }
        )

    return {
        "source": "offline-fallback",
        "city": city,
        "unit": unit_sym,
        "temp": temp,
        "feels_like": feels,
        "condition": "Partly Cloudy",
        "icon": "sun-cloud",
        "high": high,
        "low": low,
        "humidity": 52,
        "wind_speed": 8,
        "wind_unit": "km/h" if is_c else "mph",
        "uv_index": 4.2,
        "uv_level": "Moderate",
        "rain_next_4h": hourly,
        "tomorrow": {
            "condition": "Mostly Sunny",
            "icon": "sun",
            "high": high + 2,
            "low": low + 1,
            "rain_prob": 15,
        },
        "alert": None,
        "updated_at": datetime.now().isoformat(),
    }


async def _fetch_open_meteo(
    lat: float, lon: float, city: str, unit: str, clock_format: str
) -> dict[str, Any]:
    is_c = unit == "celsius"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m,uv_index",
        "hourly": "temperature_2m,precipitation_probability,weather_code",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,uv_index_max",
        "temperature_unit": "celsius" if is_c else "fahrenheit",
        "wind_speed_unit": "kmh" if is_c else "mph",
        "timezone": "auto",
        "forecast_days": 2,
    }
    async with httpx.AsyncClient(timeout=6.0) as client:
        resp = await client.get("https://api.open-meteo.com/v1/forecast", params=params)
        resp.raise_for_status()
        data = resp.json()

    cur = data.get("current", {})
    hourly = data.get("hourly", {})
    daily = data.get("daily", {})

    wmo = int(cur.get("weather_code", 0))
    cond, icon = WMO_CODES.get(wmo, ("Clear", "sun"))
    uv = float(cur.get("uv_index") or (daily.get("uv_index_max") or [0])[0] or 0)

    # Extract next 4 hours starting after current timestamp
    times = hourly.get("time", [])
    temps = hourly.get("temperature_2m", [])
    probs = hourly.get("precipitation_probability", [])
    codes = hourly.get("weather_code", [])
    cur_time = cur.get("time", "")
    start_idx = 0
    for idx, t_str in enumerate(times):
        if t_str > cur_time:
            start_idx = idx
            break

    rain_next_4h = []
    for i in range(start_idx, min(start_idx + 4, len(times))):
        h_code = int(codes[i]) if i < len(codes) else 0
        _, h_icon = WMO_CODES.get(h_code, ("Clear", "sun"))
        rain_next_4h.append(
            {
                "label": _format_hour(times[i], clock_format),
                "rain_prob": int(probs[i]) if i < len(probs) and probs[i] is not None else 0,
                "temp": round(float(temps[i])) if i < len(temps) else round(float(cur.get("temperature_2m", 0))),
                "icon": h_icon,
            }
        )

    d_codes = daily.get("weather_code", [0, 0])
    d_max = daily.get("temperature_2m_max", [0, 0])
    d_min = daily.get("temperature_2m_min", [0, 0])
    d_rain = daily.get("precipitation_probability_max", [0, 0])

    tmrw_code = int(d_codes[1]) if len(d_codes) > 1 else wmo
    tmrw_cond, tmrw_icon = WMO_CODES.get(tmrw_code, ("Mostly Clear", "sun-cloud"))

    max_4h_rain = max((h["rain_prob"] for h in rain_next_4h), default=0)
    alert = None
    if max_4h_rain >= 65:
        alert = f"Rain likely within 4 hours ({max_4h_rain}% chance) — bring an umbrella"
    elif uv >= 8:
        alert = f"High UV Index ({uv:.1f}) — sun protection recommended"

    return {
        "source": "open-meteo",
        "city": city,
        "unit": "°C" if is_c else "°F",
        "temp": round(float(cur.get("temperature_2m", 0))),
        "feels_like": round(float(cur.get("apparent_temperature", cur.get("temperature_2m", 0)))),
        "condition": cond,
        "icon": icon,
        "high": round(float(d_max[0])) if d_max else round(float(cur.get("temperature_2m", 0))),
        "low": round(float(d_min[0])) if d_min else round(float(cur.get("temperature_2m", 0))),
        "humidity": int(cur.get("relative_humidity_2m", 50)),
        "wind_speed": round(float(cur.get("wind_speed_10m", 0))),
        "wind_unit": "km/h" if is_c else "mph",
        "uv_index": round(uv, 1),
        "uv_level": _uv_level(uv),
        "rain_next_4h": rain_next_4h,
        "tomorrow": {
            "condition": tmrw_cond,
            "icon": tmrw_icon,
            "high": round(float(d_max[1])) if len(d_max) > 1 else round(float(d_max[0])),
            "low": round(float(d_min[1])) if len(d_min) > 1 else round(float(d_min[0])),
            "rain_prob": int(d_rain[1]) if len(d_rain) > 1 and d_rain[1] is not None else 0,
        },
        "alert": alert,
        "updated_at": datetime.now().isoformat(),
    }


async def _fetch_openweathermap(
    lat: float, lon: float, city: str, unit: str, clock_format: str
) -> dict[str, Any]:
    """Optional OpenWeatherMap support when OPENWEATHER_API_KEY is configured."""
    is_c = unit == "celsius"
    owm_units = "metric" if is_c else "imperial"
    params = {"lat": lat, "lon": lon, "appid": settings.openweather_api_key, "units": owm_units}
    async with httpx.AsyncClient(timeout=6.0) as client:
        cur_resp = await client.get("https://api.openweathermap.org/data/2.5/weather", params=params)
        cur_resp.raise_for_status()
        cur = cur_resp.json()
        fc_resp = await client.get("https://api.openweathermap.org/data/2.5/forecast", params={**params, "cnt": 8})
        fc_resp.raise_for_status()
        fc = fc_resp.json()

    weather_main = (cur.get("weather") or [{}])[0]
    desc = str(weather_main.get("description", "Clear")).title()
    main_cat = str(weather_main.get("main", "Clear")).lower()
    icon_map = {
        "clear": "sun",
        "clouds": "sun-cloud",
        "rain": "rain",
        "drizzle": "rain",
        "thunderstorm": "storm",
        "snow": "snow",
        "mist": "fog",
        "fog": "fog",
    }
    icon = icon_map.get(main_cat, "sun-cloud")
    hourly = []
    for item in (fc.get("list") or [])[:4]:
        dt_txt = item.get("dt_txt", "").replace(" ", "T")
        hourly.append(
            {
                "label": _format_hour(dt_txt, clock_format),
                "rain_prob": round(float(item.get("pop", 0)) * 100),
                "temp": round(float(item.get("main", {}).get("temp", 0))),
                "icon": icon_map.get(str((item.get("weather") or [{}])[0].get("main", "")).lower(), "sun-cloud"),
            }
        )

    return {
        "source": "openweathermap",
        "city": cur.get("name") or city,
        "unit": "°C" if is_c else "°F",
        "temp": round(float(cur.get("main", {}).get("temp", 0))),
        "feels_like": round(float(cur.get("main", {}).get("feels_like", 0))),
        "condition": desc,
        "icon": icon,
        "high": round(float(cur.get("main", {}).get("temp_max", 0))),
        "low": round(float(cur.get("main", {}).get("temp_min", 0))),
        "humidity": int(cur.get("main", {}).get("humidity", 50)),
        "wind_speed": round(float(cur.get("wind", {}).get("speed", 0))),
        "wind_unit": "m/s" if is_c else "mph",
        "uv_index": 3.0,
        "uv_level": "Moderate",
        "rain_next_4h": hourly,
        "tomorrow": {
            "condition": desc,
            "icon": icon,
            "high": round(float(cur.get("main", {}).get("temp_max", 0))),
            "low": round(float(cur.get("main", {}).get("temp_min", 0))),
            "rain_prob": max((h["rain_prob"] for h in hourly), default=0),
        },
        "alert": None,
        "updated_at": datetime.now().isoformat(),
    }


async def get_weather(prefs: dict[str, Any], force_refresh: bool = False) -> dict[str, Any]:
    lat = float(prefs.get("latitude", settings.latitude))
    lon = float(prefs.get("longitude", settings.longitude))
    city = str(prefs.get("city_name", settings.city_name))
    unit = str(prefs.get("temp_unit", settings.temp_unit))
    clock_format = str(prefs.get("clock_format", settings.clock_format))

    cache_key = f"{lat:.3f}:{lon:.3f}:{unit}:{clock_format}"
    now = time.time()
    if not force_refresh and cache_key in _CACHE:
        cached_at, payload = _CACHE[cache_key]
        if now - cached_at < _CACHE_TTL_SEC:
            return payload

    try:
        if settings.openweather_api_key:
            payload = await _fetch_openweathermap(lat, lon, city, unit, clock_format)
        else:
            payload = await _fetch_open_meteo(lat, lon, city, unit, clock_format)
        _CACHE[cache_key] = (now, payload)
        return payload
    except Exception:
        if cache_key in _CACHE:
            return _CACHE[cache_key][1]
        return _fallback_weather(city, unit, clock_format)
