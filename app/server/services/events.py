"""Local Weekend Events service tailored to the user's selected city/ZIP (default Moon Township, PA)."""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote_plus

import httpx

from .news import parse_rss_xml

_EVENTS_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_CACHE_TTL_SEC = 1800  # 30 minutes


def _upcoming_weekend_labels() -> tuple[str, str, str]:
    now = datetime.now()
    days_to_fri = (4 - now.weekday()) % 7
    fri = now + timedelta(days=days_to_fri)
    sat = fri + timedelta(days=1)
    sun = fri + timedelta(days=2)
    return (
        fri.strftime("Fri %b %d"),
        sat.strftime("Sat %b %d"),
        sun.strftime("Sun %b %d"),
    )


def _curated_local_fallback(city: str, zip_code: str) -> list[dict[str, Any]]:
    """Curated weekend ideas tailored to Moon Township / Pittsburgh or generic city fallback."""
    fri, sat, sun = _upcoming_weekend_labels()
    city_l = f"{city} {zip_code}".lower()

    if "moon" in city_l or "15108" in city_l or "pittsburgh" in city_l or "coraopolis" in city_l:
        return [
            {
                "id": "we-moon-1",
                "title": "Moon Park Trail Walk & Community Pavilion",
                "when": f"{sat} • 10:00 AM",
                "venue": "Moon Park • Moon Twp (5 min)",
                "category": "Outdoors",
                "url": "https://www.moonparks.org/",
                "source": "suggested",
            },
            {
                "id": "we-moon-2",
                "title": "Phipps Conservatory Seasonal Flower & Light Show",
                "when": f"{sat} • 5:00 PM",
                "venue": "Oakland, Pittsburgh (24 min)",
                "category": "Family",
                "url": "https://www.phipps.conservatory.org/",
                "source": "suggested",
            },
            {
                "id": "we-moon-3",
                "title": "Strip District Farmers Market & Food Hall Crawl",
                "when": f"{sun} • 11:00 AM",
                "venue": "Penn Ave, Pittsburgh (22 min)",
                "category": "Food",
                "url": "https://www.visitpittsburgh.com/events-festivals/this-weekend/",
                "source": "suggested",
            },
            {
                "id": "we-moon-4",
                "title": "PPG Place Outdoor Skating Rink & Market Square",
                "when": f"{fri} • 6:30 PM",
                "venue": "Downtown Pittsburgh (20 min)",
                "category": "Seasonal",
                "url": "https://www.ppgplace.com/directory/the-rink/",
                "source": "suggested",
            },
            {
                "id": "we-moon-5",
                "title": "Settlers Cabin Park & Montour Trail Bike Loop",
                "when": f"{sun} • 2:00 PM",
                "venue": "Robinson / Coraopolis (10 min)",
                "category": "Outdoors",
                "url": "https://montourtrail.org/",
                "source": "suggested",
            },
            {
                "id": "we-moon-6",
                "title": "Carnegie Science Center & North Shore Walk",
                "when": f"{sat} • 1:00 PM",
                "venue": "North Shore, Pittsburgh (21 min)",
                "category": "Family",
                "url": "https://carnegiesciencecenter.org/",
                "source": "suggested",
            },
        ]

    return [
        {
            "id": "we-gen-1",
            "title": f"{city} Weekend Farmers Market & Local Makers",
            "when": f"{sat} • 9:30 AM",
            "venue": f"Downtown {city}",
            "category": "Community",
            "url": f"https://www.google.com/search?q={quote_plus(city + ' events this weekend')}",
            "source": "local",
        },
        {
            "id": "we-gen-2",
            "title": f"Live Music & Food Trucks Night in {city}",
            "when": f"{sat} • 6:00 PM",
            "venue": f"{city} Town Center",
            "category": "Music",
            "url": f"https://www.google.com/search?q={quote_plus(city + ' live music this weekend')}",
            "source": "local",
        },
        {
            "id": "we-gen-3",
            "title": f"Sunday Park Trail & Family Museum Day",
            "when": f"{sun} • 11:00 AM",
            "venue": f"{city} Metro Area",
            "category": "Family",
            "url": f"https://www.google.com/search?q={quote_plus(city + ' family weekend events')}",
            "source": "local",
        },
    ]


async def _fetch_live_weekend_rss(city: str, zip_code: str) -> list[dict[str, Any]]:
    """Query Google News RSS for upcoming weekend events near the selected city."""
    city_clean = city.strip() or "Moon Township, PA"
    # Broaden small suburbs like Moon Township to include nearby Pittsburgh metro events too
    extra = " OR Pittsburgh" if ("moon" in city_clean.lower() or zip_code == "15108") else ""
    query = quote_plus(f'("{city_clean}"{extra}) ("this weekend" OR "weekend events" OR "things to do" OR festival OR concert)')
    url = f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"

    try:
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
            resp = await client.get(url, headers={"User-Agent": "PiSmartTVDashboard/1.0"})
            resp.raise_for_status()
        parsed = parse_rss_xml(resp.text, url, max_items=5)
        fri, sat, _ = _upcoming_weekend_labels()
        events: list[dict[str, Any]] = []
        for idx, item in enumerate(parsed[:4]):
            # Strip trailing " - Publisher" from Google News titles for cleaner TV cards
            raw_title = item["title"]
            venue = item.get("source", city_clean)
            if " - " in raw_title:
                parts = raw_title.rsplit(" - ", 1)
                raw_title = parts[0].strip()
                venue = parts[1].strip()[:26]
            events.append(
                {
                    "id": f"we-rss-{idx}",
                    "title": raw_title,
                    "when": f"{sat} Weekend" if idx % 2 == 0 else f"{fri}–Sun",
                    "venue": venue,
                    "category": "Weekend",
                    "url": item["url"],
                    "source": "live-rss",
                }
            )
        return events
    except Exception:
        return []


async def get_weekend_events(
    city: str,
    zip_code: str = "",
    custom_events: list[dict[str, Any]] | None = None,
    force_refresh: bool = False,
) -> dict[str, Any]:
    cache_key = f"{city.lower()}|{zip_code}"
    now = time.time()
    discovered: list[dict[str, Any]] = []

    if not force_refresh and cache_key in _EVENTS_CACHE:
        ts, cached = _EVENTS_CACHE[cache_key]
        if now - ts < _CACHE_TTL_SEC:
            discovered = cached

    curated = _curated_local_fallback(city, zip_code)
    if not discovered:
        discovered = await _fetch_live_weekend_rss(city, zip_code)
        if discovered:
            _EVENTS_CACHE[cache_key] = (now, discovered)

    # Combine live RSS discoveries + curated local picks as selectable suggestions
    seen: set[str] = set()
    suggestions: list[dict[str, Any]] = []
    for item in (discovered + curated):
        key = item["title"].lower()
        if key not in seen:
            seen.add(key)
            suggestions.append(item)

    # User-pinned custom weekend events appear first on the TV!
    pinned = list(custom_events or [])
    pinned_titles = {p["title"].lower() for p in pinned}
    tv_items = pinned + [s for s in suggestions if s["title"].lower() not in pinned_titles]

    return {
        "city": city,
        "items": tv_items[:6],
        "suggestions": [s for s in suggestions if s["title"].lower() not in pinned_titles][:6],
        "source": "live-rss" if any(e.get("source") == "live-rss" for e in discovered) else "curated-local",
    }
