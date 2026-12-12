"""Tasks & Family Chores aggregator: local persistent store + optional Vikunja / Todoist sync."""

from __future__ import annotations

import time
from typing import Any

import httpx

from ..config import settings
from ..storage import store

_EXT_CACHE: tuple[float, list[dict[str, Any]]] | None = None
_EXT_TTL_SEC = 60  # Poll every 60s as recommended in the blueprint


async def _fetch_vikunja_tasks() -> list[dict[str, Any]]:
    if not (settings.vikunja_url and settings.vikunja_token):
        return []
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                f"{settings.vikunja_url}/api/v1/tasks/all",
                headers={"Authorization": f"Bearer {settings.vikunja_token}"},
                params={"per_page": 15},
            )
            resp.raise_for_status()
            rows = resp.json()
        return [
            {
                "id": f"vk-{row['id']}",
                "title": row.get("title", "Untitled Task"),
                "assignee": "Vikunja",
                "color": "#38bdf8",
                "due": (row.get("due_date") or "")[:10] or "Today",
                "completed": bool(row.get("done", False)),
                "category": "daily",
                "source": "vikunja",
            }
            for row in rows
            if isinstance(row, dict)
        ]
    except Exception:
        return []


async def _fetch_todoist_tasks() -> list[dict[str, Any]]:
    if not settings.todoist_api_token:
        return []
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                "https://api.todoist.com/rest/v2/tasks",
                headers={"Authorization": f"Bearer {settings.todoist_api_token}"},
            )
            resp.raise_for_status()
            rows = resp.json()
        return [
            {
                "id": f"td-{row['id']}",
                "title": row.get("content", "Untitled Task"),
                "assignee": "Todoist",
                "color": "#f43f5e",
                "due": (row.get("due") or {}).get("string", "Today"),
                "completed": bool(row.get("is_completed", False)),
                "category": "daily",
                "source": "todoist",
            }
            for row in rows[:15]
            if isinstance(row, dict)
        ]
    except Exception:
        return []


async def get_tasks_summary() -> dict[str, Any]:
    global _EXT_CACHE
    local_tasks = store.list_tasks()

    ext_tasks: list[dict[str, Any]] = []
    if settings.vikunja_url or settings.todoist_api_token:
        now = time.time()
        if _EXT_CACHE and (now - _EXT_CACHE[0] < _EXT_TTL_SEC):
            ext_tasks = _EXT_CACHE[1]
        else:
            ext_tasks = (await _fetch_vikunja_tasks()) + (await _fetch_todoist_tasks())
            _EXT_CACHE = (now, ext_tasks)

    all_tasks = local_tasks + ext_tasks
    daily = [t for t in all_tasks if t.get("category", "daily") != "winddown"]
    winddown = [t for t in all_tasks if t.get("category") == "winddown"]

    total_daily = len(daily)
    done_daily = sum(1 for t in daily if t.get("completed"))
    pct_daily = round((done_daily / total_daily) * 100) if total_daily else 100

    total_winddown = len(winddown)
    done_winddown = sum(1 for t in winddown if t.get("completed"))

    return {
        "daily": daily,
        "winddown": winddown,
        "stats": {
            "total": total_daily,
            "completed": done_daily,
            "percent": pct_daily,
            "winddown_total": total_winddown,
            "winddown_completed": done_winddown,
        },
        "members": store.snapshot().get("members", []),
    }
