"""Parcel tracking aggregator: local store + optional Ship24 API + carrier QR URLs."""

from __future__ import annotations

import time
from typing import Any
from urllib.parse import quote_plus

import httpx

from ..config import settings
from ..storage import store

_SHIP24_CACHE: tuple[float, list[dict[str, Any]]] | None = None
_SHIP24_TTL_SEC = 600


def carrier_tracking_url(carrier: str, tracking_number: str) -> str:
    c = (carrier or "").lower()
    num = quote_plus((tracking_number or "").strip())
    if not num:
        return "https://www.17track.net/"
    if "ups" in c:
        return f"https://www.ups.com/track?tracknum={num}"
    if "usps" in c:
        return f"https://tools.usps.com/go/TrackConfirmAction?tLabels={num}"
    if "fedex" in c:
        return f"https://www.fedex.com/fedextrack/?trknbr={num}"
    if "dhl" in c:
        return f"https://www.dhl.com/en/express/tracking.html?AWB={num}"
    if "amazon" in c:
        return "https://www.amazon.com/gp/your-account/order-history"
    return f"https://t.17track.net/en#nums={num}"


def normalize_status(status: str) -> tuple[str, str, int]:
    s = (status or "in_transit").lower().replace(" ", "_")
    mapping = {
        "label_created": ("label_created", "Label Created", 15),
        "info_received": ("label_created", "Label Created", 15),
        "in_transit": ("in_transit", "In Transit", 55),
        "arriving_soon": ("in_transit", "Arriving Soon", 70),
        "out_for_delivery": ("out_for_delivery", "Out for Delivery", 90),
        "delivered": ("delivered", "Delivered", 100),
        "exception": ("exception", "Delivery Alert", 60),
    }
    return mapping.get(s, ("in_transit", "In Transit", 50))


async def _fetch_ship24_parcels() -> list[dict[str, Any]]:
    """Optional Ship24 integration when PARCEL_PROVIDER=ship24 and PARCEL_API_KEY is set."""
    global _SHIP24_CACHE
    if not (settings.parcel_api_key and settings.parcel_provider == "ship24"):
        return []

    now = time.time()
    if _SHIP24_CACHE and (now - _SHIP24_CACHE[0] < _SHIP24_TTL_SEC):
        return _SHIP24_CACHE[1]

    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(
                "https://api.ship24.com/public/v1/trackers",
                headers={"Authorization": f"Bearer {settings.parcel_api_key}"},
            )
            resp.raise_for_status()
            data = resp.json()

        parsed: list[dict[str, Any]] = []
        for item in (data.get("data", {}).get("trackers") or [])[:6]:
            num = item.get("trackingNumber", "")
            carrier = (item.get("courierCode") or ["Carrier"])[0].upper()
            st_code, st_label, progress = normalize_status(item.get("statusMilestone", "in_transit"))
            parsed.append(
                {
                    "id": f"s24-{item.get('trackerId', num)}",
                    "title": item.get("clientTrackerId") or f"{carrier} Package",
                    "carrier": carrier,
                    "tracking_number": num,
                    "status": st_code,
                    "status_label": st_label,
                    "eta": "See carrier",
                    "last_location": "Synced via Ship24",
                    "progress": progress,
                    "tracking_url": carrier_tracking_url(carrier, num),
                    "source": "ship24",
                }
            )
        _SHIP24_CACHE = (now, parsed)
        return parsed
    except Exception:
        return _SHIP24_CACHE[1] if _SHIP24_CACHE else []


async def get_parcels() -> dict[str, Any]:
    local_items = store.list_parcels()
    for p in local_items:
        if not p.get("tracking_url"):
            p["tracking_url"] = carrier_tracking_url(p.get("carrier", ""), p.get("tracking_number", ""))

    external = await _fetch_ship24_parcels()
    combined = local_items + external

    # Sort "out_for_delivery" to the top for immediate glanceability
    priority = {"out_for_delivery": 0, "exception": 1, "in_transit": 2, "label_created": 3, "delivered": 4}
    combined.sort(key=lambda item: priority.get(item.get("status", "in_transit"), 5))

    out_count = sum(1 for p in combined if p.get("status") == "out_for_delivery")
    return {
        "items": combined,
        "out_for_delivery_count": out_count,
        "total_active": sum(1 for p in combined if p.get("status") != "delivered"),
    }
