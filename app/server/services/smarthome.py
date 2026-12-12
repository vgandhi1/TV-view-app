"""Smart Home & Energy Pulse service (Home Assistant REST API + local state fallback)."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

from ..config import settings
from ..storage import store

_HA_CACHE: tuple[float, dict[str, Any]] | None = None
_HA_TTL_SEC = 30


async def _fetch_ha_entity(client: httpx.AsyncClient, entity_id: str) -> str | None:
    if not entity_id:
        return None
    try:
        resp = await client.get(
            f"{settings.home_assistant_url}/api/states/{entity_id}",
            headers={"Authorization": f"Bearer {settings.home_assistant_token}"},
        )
        resp.raise_for_status()
        return str(resp.json().get("state", ""))
    except Exception:
        return None


def _air_quality_label(co2: float, pm25: float) -> tuple[str, str]:
    if co2 <= 800 and pm25 <= 12:
        return ("Excellent", "good")
    if co2 <= 1100 and pm25 <= 35:
        return ("Moderate", "warn")
    return ("Ventilate", "alert")


async def get_smarthome(temp_unit: str = "fahrenheit") -> dict[str, Any]:
    global _HA_CACHE
    state = store.get_smarthome()
    source = "local"

    if settings.home_assistant_url and settings.home_assistant_token:
        now = time.time()
        if _HA_CACHE and (now - _HA_CACHE[0] < _HA_TTL_SEC):
            state.update(_HA_CACHE[1])
            source = "home-assistant"
        else:
            try:
                async with httpx.AsyncClient(timeout=4.0) as client:
                    keys = list(settings.ha_entities.keys())
                    vals = await asyncio.gather(
                        *[_fetch_ha_entity(client, settings.ha_entities[k]) for k in keys]
                    )
                ha_map = dict(zip(keys, vals))
                updates: dict[str, Any] = {}
                for field, target in (
                    ("indoor_temp", "indoor_temp_f"),
                    ("energy_kw", "energy_kw"),
                    ("solar_kw", "solar_kw"),
                    ("co2", "co2_ppm"),
                    ("pm25", "pm25"),
                ):
                    raw = ha_map.get(field)
                    if raw not in (None, "", "unknown", "unavailable"):
                        try:
                            updates[target] = float(raw)
                        except ValueError:
                            pass
                if ha_map.get("front_door") in ("locked", "unlocked"):
                    updates["front_door_locked"] = ha_map["front_door"] == "locked"
                if ha_map.get("garage_door") in ("closed", "open"):
                    updates["garage_closed"] = ha_map["garage_door"] == "closed"

                if updates:
                    _HA_CACHE = (now, updates)
                    state.update(updates)
                    source = "home-assistant"
            except Exception:
                pass

    temp_f = float(state.get("indoor_temp_f", 70.5))
    display_temp = round((temp_f - 32) * 5 / 9, 1) if temp_unit == "celsius" else round(temp_f, 1)
    unit_sym = "°C" if temp_unit == "celsius" else "°F"

    co2 = float(state.get("co2_ppm", 580))
    pm25 = float(state.get("pm25", 6.2))
    iaq_label, iaq_level = _air_quality_label(co2, pm25)

    all_secure = bool(
        state.get("front_door_locked", True)
        and state.get("back_door_locked", True)
        and state.get("garage_closed", True)
    )
    net_kw = round(float(state.get("solar_kw", 0)) - float(state.get("energy_kw", 0)), 2)

    return {
        **state,
        "source": source,
        "indoor_temp_display": display_temp,
        "temp_unit": unit_sym,
        "iaq_label": iaq_label,
        "iaq_level": iaq_level,
        "net_solar_kw": net_kw,
        "security_all_ok": all_secure,
        "security_summary": "All Doors Locked & Garage Closed" if all_secure else "Check Open Entry Point",
    }
