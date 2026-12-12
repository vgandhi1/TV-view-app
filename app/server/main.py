"""FastAPI server for the Raspberry Pi Smart TV Ambient Dashboard."""

from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import APP_DIR, settings
from .services.events import get_weekend_events
from .services.kitchen import get_kitchen
from .services.markets import get_markets
from .services.news import build_ticker_items, get_news
from .services.parcels import carrier_tracking_url, get_parcels, normalize_status
from .services.smarthome import get_smarthome
from .services.tasks import get_tasks_summary
from .services.weather import get_weather
from .storage import DEFAULT_VISIBLE_WIDGETS, store

STATIC_DIR = APP_DIR / "static"

app = FastAPI(
    title="Raspberry Pi Smart TV Dashboard",
    version="1.0.0",
    description="Self-hosted 10-foot ambient Smart TV dashboard API & companion server.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Server-Sent Events (SSE) broadcaster for instant phone-to-TV updates
# ---------------------------------------------------------------------------
class EventBroker:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[str]] = set()

    def subscribe(self) -> asyncio.Queue[str]:
        q: asyncio.Queue[str] = asyncio.Queue(maxsize=32)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[str]) -> None:
        self._subscribers.discard(q)

    async def publish(self, event_type: str = "refresh", detail: dict[str, Any] | None = None) -> None:
        payload = json.dumps({"type": event_type, "detail": detail or {}, "ts": datetime.now().isoformat()})
        for q in list(self._subscribers):
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                pass


broker = EventBroker()


# ---------------------------------------------------------------------------
# Dayparting Engine (Morning 6-10, Afternoon 10-18, Evening/Night 18-6)
# ---------------------------------------------------------------------------
def compute_daypart(override: str = "auto") -> dict[str, Any]:
    try:
        tz = ZoneInfo(settings.tz)
        now = datetime.now(tz)
    except ZoneInfoNotFoundError:
        now = datetime.now()

    hour = now.hour
    if override in ("morning", "afternoon", "evening"):
        mode = override
    elif settings.morning_start_hour <= hour < settings.afternoon_start_hour:
        mode = "morning"
    elif settings.afternoon_start_hour <= hour < settings.evening_start_hour:
        mode = "afternoon"
    else:
        mode = "evening"

    meta = {
        "morning": {
            "label": "Morning Focus",
            "subtitle": "Weather, Commute & Daily Plan",
            "greeting": "Good Morning",
            "oled_dim": False,
        },
        "afternoon": {
            "label": "Afternoon Pulse",
            "subtitle": "Deliveries, Chores & Dinner Prep",
            "greeting": "Good Afternoon",
            "oled_dim": False,
        },
        "evening": {
            "label": "Evening Ambient",
            "subtitle": "OLED Dim • Tomorrow's Forecast & Wind-Down",
            "greeting": "Good Evening",
            "oled_dim": True,
        },
    }[mode]

    return {
        "mode": mode,
        "override": override,
        "hour": hour,
        "local_iso": now.isoformat(),
        **meta,
    }


def _list_local_photos() -> list[dict[str, str]]:
    exts = {".jpg", ".jpeg", ".png", ".webp"}
    photos: list[dict[str, str]] = []
    if settings.photos_dir.exists():
        for p in sorted(settings.photos_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in exts:
                photos.append({"name": p.name, "url": f"/photos/{p.name}"})
    return photos


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------
class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    assignee: str = "Household"
    due: str = "Today"
    category: str = "daily"


class TaskToggle(BaseModel):
    completed: bool | None = None


class ParcelCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    carrier: str = "USPS"
    tracking_number: str = ""
    status: str = "in_transit"
    eta: str = "In Transit"
    last_location: str = "Carrier facility"
    tracking_url: str = ""


class ParcelUpdate(BaseModel):
    status: str
    last_location: str | None = None
    eta: str | None = None


class MealUpdate(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    prep_time: str = "30 min"
    recipe_url: str = ""
    notes: str = ""


class PantryItemCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    days_left: int = Field(1, ge=0, le=60)
    qty: str = "1"


class TimerCreate(BaseModel):
    label: str = "Cooking Timer"
    minutes: float = Field(..., gt=0, le=360)


class CalendarCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    time: str
    end_time: str = ""
    location: str = ""
    color: str = "#38bdf8"


class SmartHomeUpdate(BaseModel):
    indoor_temp_f: float | None = None
    indoor_humidity: int | None = None
    energy_kw: float | None = None
    solar_kw: float | None = None
    co2_ppm: float | None = None
    pm25: float | None = None
    front_door_locked: bool | None = None
    back_door_locked: bool | None = None
    garage_closed: bool | None = None
    alarm_mode: str | None = None


class WeekendEventCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    when: str = "This Weekend"
    venue: str = ""
    category: str = "Weekend"
    url: str = ""


class CustomWidgetCreate(BaseModel):
    type: str = "note"  # note | countdown | qr | embed
    title: str = Field(..., min_length=1, max_length=100)
    column: str = "left"  # left | center | right
    content: str = ""
    target_date: str = ""
    url: str = ""


class LocationLookup(BaseModel):
    query: str = Field(..., min_length=2, max_length=120)


class PreferencesUpdate(BaseModel):
    household_name: str | None = None
    city_name: str | None = None
    zip_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    temp_unit: str | None = None
    clock_format: str | None = None
    daypart_override: str | None = None
    screensaver_active: bool | None = None
    screensaver_idle_minutes: int | None = None
    pixel_shift_enabled: bool | None = None
    pixel_shift_interval_sec: int | None = None
    pixel_shift_max_px: int | None = None
    local_news_enabled: bool | None = None
    news_rss_feeds: list[str] | None = None
    watchlist: list[str] | None = None
    visible_widgets: dict[str, bool] | None = None


# ---------------------------------------------------------------------------
# Core Dashboard & Realtime Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "tv-dashboard-ui",
        "time": datetime.now().isoformat(),
        "integrations": settings.to_public_dict()["integrations"],
    }


@app.get("/api/dashboard")
async def get_dashboard_payload(request: Request, refresh: bool = False) -> dict[str, Any]:
    prefs = store.get_preferences()
    daypart = compute_daypart(prefs.get("daypart_override", "auto"))
    city_name = str(prefs.get("city_name", settings.city_name))
    zip_code = str(prefs.get("zip_code", settings.zip_code))

    weather, news, parcels, tasks, smarthome, kitchen, markets, weekend_events = await asyncio.gather(
        get_weather(prefs, force_refresh=refresh),
        get_news(
            prefs.get("news_rss_feeds", settings.news_rss_feeds),
            city_name=city_name,
            zip_code=zip_code,
            local_news_enabled=bool(prefs.get("local_news_enabled", True)),
            force_refresh=refresh,
        ),
        get_parcels(),
        get_tasks_summary(),
        get_smarthome(prefs.get("temp_unit", "fahrenheit")),
        get_kitchen(),
        get_markets(prefs.get("watchlist", settings.market_watchlist), force_refresh=refresh),
        get_weekend_events(
            city_name,
            zip_code,
            custom_events=store.list_weekend_events(),
            force_refresh=refresh,
        ),
    )

    commute = store.get_commute()
    calendar = store.list_calendar()
    ticker = build_ticker_items(weather, commute, parcels["items"], news["articles"], markets)

    # Determine reachable base URL for phone companion QR handoff (Caddy proxy aware)
    forwarded_host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(",")[0].strip()
    forwarded_proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "http").split(",")[0].strip()
    if forwarded_host and not forwarded_host.startswith(("127.0.0.1", "localhost")):
        base_url = f"{forwarded_proto}://{forwarded_host}"
    else:
        base_url = settings.public_base_url

    return {
        "meta": {
            "household_name": prefs.get("household_name", settings.household_name),
            "city_name": city_name,
            "zip_code": zip_code,
            "manage_url": f"{base_url}/manage",
            "public_base_url": base_url,
            "tz": settings.tz,
            "clock_format": prefs.get("clock_format", "12h"),
            "visible_widgets": prefs.get("visible_widgets", DEFAULT_VISIBLE_WIDGETS),
            "pixel_shift": {
                "enabled": prefs.get("pixel_shift_enabled", True),
                "interval_sec": prefs.get("pixel_shift_interval_sec", 180),
                "max_px": prefs.get("pixel_shift_max_px", 4),
            },
            "screensaver": {
                "active": bool(prefs.get("screensaver_active", False)),
                "idle_minutes": prefs.get("screensaver_idle_minutes", 30),
                "photos": _list_local_photos(),
            },
            "integrations": settings.to_public_dict()["integrations"],
        },
        "daypart": daypart,
        "weather": weather,
        "commute": commute,
        "tasks": tasks,
        "parcels": parcels,
        "calendar": calendar,
        "kitchen": kitchen,
        "news": news,
        "markets": markets,
        "weekend_events": weekend_events,
        "custom_widgets": store.list_custom_widgets(),
        "smarthome": smarthome,
        "ticker": ticker,
    }


@app.get("/api/events")
async def sse_events(request: Request) -> StreamingResponse:
    """Server-Sent Events stream so the TV updates immediately on companion changes."""
    queue = broker.subscribe()

    async def event_generator():
        try:
            yield f"data: {json.dumps({'type': 'connected'})}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=25.0)
                    yield f"data: {msg}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            broker.unsubscribe(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )


# ---------------------------------------------------------------------------
# Tasks & Family Chores CRUD
# ---------------------------------------------------------------------------
@app.get("/api/tasks")
async def list_tasks() -> dict[str, Any]:
    return await get_tasks_summary()


@app.post("/api/tasks", status_code=201)
async def create_task(body: TaskCreate) -> dict[str, Any]:
    task = store.add_task(body.title, body.assignee, body.due, body.category)
    await broker.publish("tasks_updated", {"id": task["id"]})
    return task


@app.patch("/api/tasks/{task_id}")
async def toggle_task(task_id: str, body: TaskToggle) -> dict[str, Any]:
    updated = store.toggle_task(task_id, body.completed)
    if not updated:
        raise HTTPException(status_code=404, detail="Task not found")
    await broker.publish("tasks_updated", {"id": task_id})
    return updated


@app.delete("/api/tasks/{task_id}")
async def delete_task(task_id: str) -> dict[str, Any]:
    if not store.delete_task(task_id):
        raise HTTPException(status_code=404, detail="Task not found")
    await broker.publish("tasks_updated", {"id": task_id})
    return {"deleted": True, "id": task_id}


# ---------------------------------------------------------------------------
# Parcel Tracking CRUD & Webhook
# ---------------------------------------------------------------------------
@app.get("/api/parcels")
async def list_parcels() -> dict[str, Any]:
    return await get_parcels()


@app.post("/api/parcels", status_code=201)
async def create_parcel(body: ParcelCreate) -> dict[str, Any]:
    st_code, st_label, progress = normalize_status(body.status)
    url = body.tracking_url.strip() or carrier_tracking_url(body.carrier, body.tracking_number)
    parcel = store.add_parcel(
        {
            "title": body.title,
            "carrier": body.carrier,
            "tracking_number": body.tracking_number,
            "status": st_code,
            "status_label": st_label,
            "eta": body.eta,
            "last_location": body.last_location,
            "progress": progress,
            "tracking_url": url,
        }
    )
    await broker.publish("parcels_updated", {"id": parcel["id"]})
    return parcel


@app.post("/api/parcels/webhook", status_code=201)
async def parcel_webhook(body: ParcelCreate) -> dict[str, Any]:
    """Webhook endpoint for automated email-forwarding parsers or Home Assistant automations."""
    return await create_parcel(body)


@app.patch("/api/parcels/{parcel_id}")
async def update_parcel(parcel_id: str, body: ParcelUpdate) -> dict[str, Any]:
    st_code, st_label, progress = normalize_status(body.status)
    updated = store.update_parcel_status(
        parcel_id, st_code, st_label, progress, body.last_location, body.eta
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Parcel not found")
    await broker.publish("parcels_updated", {"id": parcel_id})
    return updated


@app.delete("/api/parcels/{parcel_id}")
async def delete_parcel(parcel_id: str) -> dict[str, Any]:
    if not store.delete_parcel(parcel_id):
        raise HTTPException(status_code=404, detail="Parcel not found")
    await broker.publish("parcels_updated", {"id": parcel_id})
    return {"deleted": True, "id": parcel_id}


# ---------------------------------------------------------------------------
# Kitchen: Meals, Expiring Pantry & Cooking Timers
# ---------------------------------------------------------------------------
@app.get("/api/kitchen")
async def kitchen_state() -> dict[str, Any]:
    return await get_kitchen()


@app.put("/api/kitchen/today")
async def update_today_meal(body: MealUpdate) -> dict[str, Any]:
    meal = store.set_today_meal(body.title, body.prep_time, body.recipe_url, body.notes)
    await broker.publish("kitchen_updated")
    return meal


@app.post("/api/kitchen/pantry", status_code=201)
async def create_pantry_item(body: PantryItemCreate) -> dict[str, Any]:
    item = store.add_expiring_item(body.name, body.days_left, body.qty)
    await broker.publish("kitchen_updated")
    return item


@app.delete("/api/kitchen/pantry/{item_id}")
async def delete_pantry_item(item_id: str) -> dict[str, Any]:
    if not store.delete_expiring_item(item_id):
        raise HTTPException(status_code=404, detail="Pantry item not found")
    await broker.publish("kitchen_updated")
    return {"deleted": True, "id": item_id}


@app.post("/api/timers", status_code=201)
async def create_timer(body: TimerCreate) -> dict[str, Any]:
    timer = store.add_timer(body.label, int(round(body.minutes * 60)))
    await broker.publish("timers_updated", {"id": timer["id"]})
    return timer


@app.delete("/api/timers/{timer_id}")
async def delete_timer(timer_id: str) -> dict[str, Any]:
    if not store.delete_timer(timer_id):
        raise HTTPException(status_code=404, detail="Timer not found")
    await broker.publish("timers_updated", {"id": timer_id})
    return {"deleted": True, "id": timer_id}


# ---------------------------------------------------------------------------
# Calendar & Smart Home Updates
# ---------------------------------------------------------------------------
@app.post("/api/calendar", status_code=201)
async def create_calendar_event(body: CalendarCreate) -> dict[str, Any]:
    ev = store.add_calendar_event(body.title, body.time, body.end_time, body.location, body.color)
    await broker.publish("calendar_updated")
    return ev


@app.delete("/api/calendar/{event_id}")
async def delete_calendar_event(event_id: str) -> dict[str, Any]:
    if not store.delete_calendar_event(event_id):
        raise HTTPException(status_code=404, detail="Event not found")
    await broker.publish("calendar_updated")
    return {"deleted": True, "id": event_id}


@app.patch("/api/smarthome")
async def patch_smarthome(body: SmartHomeUpdate) -> dict[str, Any]:
    updated = store.update_smarthome(body.model_dump(exclude_none=True))
    await broker.publish("smarthome_updated")
    return updated


# ---------------------------------------------------------------------------
# Preferences, Dayparting & Ambient Photos
# ---------------------------------------------------------------------------
@app.get("/api/settings")
async def get_settings() -> dict[str, Any]:
    return {
        "preferences": store.get_preferences(),
        "server": settings.to_public_dict(),
    }


@app.patch("/api/settings")
async def patch_settings(body: PreferencesUpdate) -> dict[str, Any]:
    updated = store.update_preferences(body.model_dump(exclude_none=True))
    await broker.publish("settings_updated")
    return updated


@app.post("/api/location/lookup")
async def lookup_location(body: LocationLookup) -> dict[str, Any]:
    """Geocode a US ZIP code or City/State name into lat/lon and update weather + local news."""
    q = body.query.strip()
    zip_match = re.search(r"\b(\d{5})\b", q)
    zip_code = zip_match.group(1) if zip_match else ""

    # Built-in instant match for Moon Township, PA 15108
    if zip_code == "15108" or "moon township" in q.lower():
        return {
            "city_name": "Moon Township, PA",
            "zip_code": "15108",
            "latitude": 40.5176,
            "longitude": -80.2145,
        }

    # Try US ZIP lookup via Zippopotam.us if a 5-digit ZIP is supplied
    if zip_code:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                r = await client.get(f"https://api.zippopotam.us/us/{zip_code}")
                if r.status_code == 200:
                    data = r.json()
                    place = (data.get("places") or [{}])[0]
                    city = place.get("place name", q)
                    state = place.get("state abbreviation", "")
                    return {
                        "city_name": f"{city}, {state}".strip(", "),
                        "zip_code": zip_code,
                        "latitude": round(float(place.get("latitude", 40.5176)), 4),
                        "longitude": round(float(place.get("longitude", -80.2145)), 4),
                    }
        except Exception:
            pass

    # Fallback: Open-Meteo free Geocoding API for any city worldwide
    clean_city = re.sub(r"\b\d{5}\b", "", q).split(",")[0].strip()
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": clean_city or q, "count": 1, "language": "en", "format": "json"},
            )
            r.raise_for_status()
            res = (r.json().get("results") or [None])[0]
            if res:
                admin = res.get("admin1", "")
                label = f"{res['name']}, {admin}" if admin else res["name"]
                return {
                    "city_name": label,
                    "zip_code": zip_code,
                    "latitude": round(float(res["latitude"]), 4),
                    "longitude": round(float(res["longitude"]), 4),
                }
    except Exception:
        pass

    raise HTTPException(status_code=404, detail=f"Could not locate '{q}'. Try a US ZIP code or City name.")


@app.post("/api/weekend-events", status_code=201)
async def create_weekend_event(body: WeekendEventCreate) -> dict[str, Any]:
    ev = store.add_weekend_event(body.title, body.when, body.venue, body.category, body.url)
    await broker.publish("events_updated", {"id": ev["id"]})
    return ev


@app.delete("/api/weekend-events/{event_id}")
async def delete_weekend_event(event_id: str) -> dict[str, Any]:
    if not store.delete_weekend_event(event_id):
        raise HTTPException(status_code=404, detail="Weekend event not found")
    await broker.publish("events_updated", {"id": event_id})
    return {"deleted": True, "id": event_id}


@app.post("/api/widgets", status_code=201)
async def create_custom_widget(body: CustomWidgetCreate) -> dict[str, Any]:
    widget = store.add_custom_widget(
        body.type, body.title, body.column, body.content, body.target_date, body.url
    )
    await broker.publish("widgets_updated", {"id": widget["id"]})
    return widget


@app.delete("/api/widgets/{widget_id}")
async def delete_custom_widget(widget_id: str) -> dict[str, Any]:
    if not store.delete_custom_widget(widget_id):
        raise HTTPException(status_code=404, detail="Custom widget not found")
    await broker.publish("widgets_updated", {"id": widget_id})
    return {"deleted": True, "id": widget_id}


@app.get("/api/photos")
async def list_photos() -> dict[str, Any]:
    return {"photos": _list_local_photos()}


@app.get("/photos/{filename}")
async def serve_photo(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    target = (settings.photos_dir / safe_name).resolve()
    if not str(target).startswith(str(settings.photos_dir.resolve())) or not target.exists():
        raise HTTPException(status_code=404, detail="Photo not found")
    return FileResponse(target)


# ---------------------------------------------------------------------------
# Frontend Static Routes
# ---------------------------------------------------------------------------
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def serve_tv_dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/manage")
async def serve_companion_app() -> FileResponse:
    return FileResponse(STATIC_DIR / "manage.html")
