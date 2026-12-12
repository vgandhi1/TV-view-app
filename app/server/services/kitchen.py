"""Kitchen & Pantry 'What's for Dinner?' service (local store + optional Mealie / Grocy)."""

from __future__ import annotations

import time
from typing import Any

import httpx

from ..config import settings
from ..storage import store

_MEALIE_CACHE: tuple[float, list[dict[str, Any]]] | None = None
_MEALIE_TTL_SEC = 900


async def _fetch_mealie_plan() -> list[dict[str, Any]]:
    global _MEALIE_CACHE
    if not (settings.mealie_url and settings.mealie_token):
        return []
    now = time.time()
    if _MEALIE_CACHE and (now - _MEALIE_CACHE[0] < _MEALIE_TTL_SEC):
        return _MEALIE_CACHE[1]
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                f"{settings.mealie_url}/api/households/mealplans/today",
                headers={"Authorization": f"Bearer {settings.mealie_token}"},
            )
            resp.raise_for_status()
            rows = resp.json()
        meals = []
        for idx, row in enumerate(rows[:3]):
            recipe = row.get("recipe") or {}
            slug = recipe.get("slug", "")
            meals.append(
                {
                    "id": f"mealie-{row.get('id', idx)}",
                    "day": "Today",
                    "is_today": idx == 0,
                    "title": recipe.get("name") or row.get("title") or "Planned Meal",
                    "prep_time": recipe.get("totalTime") or "30 min",
                    "calories": "",
                    "recipe_url": f"{settings.mealie_url}/g/home/r/{slug}" if slug else settings.mealie_url,
                    "notes": row.get("text") or "",
                }
            )
        if meals:
            _MEALIE_CACHE = (now, meals)
        return meals
    except Exception:
        return _MEALIE_CACHE[1] if _MEALIE_CACHE else []


async def get_kitchen() -> dict[str, Any]:
    local = store.get_kitchen()
    mealie_meals = await _fetch_mealie_plan()
    meals = mealie_meals if mealie_meals else local.get("meals", [])

    now_ts = time.time()
    timers = []
    for t in local.get("timers", []):
        remaining = max(0, int(round(t["ends_at"] - now_ts)))
        timers.append(
            {
                **t,
                "remaining_seconds": remaining,
                "finished": remaining <= 0,
            }
        )

    expiring = sorted(local.get("expiring", []), key=lambda x: int(x.get("days_left", 99)))
    today_meal = next((m for m in meals if m.get("is_today")), meals[0] if meals else None)

    return {
        "source": "mealie" if mealie_meals else "local",
        "today_meal": today_meal,
        "meals": meals,
        "expiring": expiring,
        "timers": timers,
    }
