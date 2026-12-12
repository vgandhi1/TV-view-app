"""Thread-safe persistent JSON store for household dashboard state."""

from __future__ import annotations

import copy
import json
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .config import settings


DEFAULT_VISIBLE_WIDGETS: dict[str, bool] = {
    "markets": True,
    "weekend_events": True,
    "tasks": True,
    "parcels": True,
    "dinner": True,
    "calendar": True,
    "weather": True,
    "news": True,
    "smarthome": True,
    "ticker": True,
}


def _seed_state() -> dict[str, Any]:
    """Rich default household state so the dashboard looks great immediately on first boot."""
    now = datetime.now()
    today_str = now.strftime("%A")
    tomorrow_str = (now + timedelta(days=1)).strftime("%A")
    day3_str = (now + timedelta(days=2)).strftime("%A")

    return {
        "preferences": {
            "household_name": settings.household_name,
            "city_name": settings.city_name,
            "zip_code": settings.zip_code,
            "latitude": settings.latitude,
            "longitude": settings.longitude,
            "temp_unit": settings.temp_unit,
            "clock_format": settings.clock_format,
            "daypart_override": "auto",  # auto | morning | afternoon | evening
            "screensaver_active": False,
            "screensaver_idle_minutes": settings.screensaver_idle_minutes,
            "pixel_shift_enabled": True,
            "pixel_shift_interval_sec": settings.pixel_shift_interval_sec,
            "pixel_shift_max_px": settings.pixel_shift_max_px,
            "local_news_enabled": True,
            "news_rss_feeds": list(settings.news_rss_feeds),
            "watchlist": list(settings.market_watchlist),
            "visible_widgets": dict(DEFAULT_VISIBLE_WIDGETS),
        },
        "members": [
            {"id": "alex", "name": "Alex", "color": "#38bdf8"},
            {"id": "jordan", "name": "Jordan", "color": "#a78bfa"},
            {"id": "sam", "name": "Sam", "color": "#34d399"},
            {"id": "family", "name": "Household", "color": "#fbbf24"},
        ],
        "tasks": [
            {
                "id": "t-1",
                "title": "Pack lunches & refill water bottles",
                "assignee": "Alex",
                "color": "#38bdf8",
                "due": "8:00 AM",
                "completed": True,
                "category": "daily",
                "source": "local",
            },
            {
                "id": "t-2",
                "title": "Walk Maple before afternoon rain",
                "assignee": "Jordan",
                "color": "#a78bfa",
                "due": "12:30 PM",
                "completed": True,
                "category": "daily",
                "source": "local",
            },
            {
                "id": "t-3",
                "title": "Unload dishwasher & prep veggies",
                "assignee": "Sam",
                "color": "#34d399",
                "due": "5:15 PM",
                "completed": False,
                "category": "daily",
                "source": "local",
            },
            {
                "id": "t-4",
                "title": "Take recycling bins to the curb",
                "assignee": "Household",
                "color": "#fbbf24",
                "due": "7:30 PM",
                "completed": False,
                "category": "daily",
                "source": "local",
            },
            {
                "id": "t-5",
                "title": "Pick up dry cleaning on Main St",
                "assignee": "Alex",
                "color": "#38bdf8",
                "due": "5:45 PM",
                "completed": False,
                "category": "daily",
                "source": "local",
            },
            {
                "id": "w-1",
                "title": "Run dishwasher overnight eco cycle",
                "assignee": "Household",
                "color": "#fbbf24",
                "due": "9:30 PM",
                "completed": True,
                "category": "winddown",
                "source": "local",
            },
            {
                "id": "w-2",
                "title": "Verify patio door & garage locked",
                "assignee": "Alex",
                "color": "#38bdf8",
                "due": "10:00 PM",
                "completed": False,
                "category": "winddown",
                "source": "local",
            },
            {
                "id": "w-3",
                "title": "Set coffee maker for 6:45 AM",
                "assignee": "Jordan",
                "color": "#a78bfa",
                "due": "10:15 PM",
                "completed": False,
                "category": "winddown",
                "source": "local",
            },
        ],
        "parcels": [
            {
                "id": "p-1",
                "title": "Raspberry Pi 5 Active Cooler & Case",
                "carrier": "Amazon",
                "tracking_number": "TBA318492014820",
                "status": "out_for_delivery",
                "status_label": "Out for Delivery",
                "eta": "Today by 4:00 PM",
                "last_location": "Local Delivery Station — 4 stops away",
                "progress": 88,
                "tracking_url": "https://www.amazon.com/gp/your-account/order-history",
            },
            {
                "id": "p-2",
                "title": "Espresso Whole Bean Subscription",
                "carrier": "UPS",
                "tracking_number": "1Z999AA10123456784",
                "status": "in_transit",
                "status_label": "In Transit",
                "eta": "Tomorrow by 7:00 PM",
                "last_location": "Regional Hub — Departed Facility",
                "progress": 56,
                "tracking_url": "https://www.ups.com/track?tracknum=1Z999AA10123456784",
            },
            {
                "id": "p-3",
                "title": "Replacement HEPA Air Filters (2-Pack)",
                "carrier": "USPS",
                "tracking_number": "9400111899562543123456",
                "status": "in_transit",
                "status_label": "Arriving Soon",
                "eta": "Thu, Dec 14",
                "last_location": "Distribution Center — Sorted",
                "progress": 38,
                "tracking_url": "https://tools.usps.com/go/TrackConfirmAction?tLabels=9400111899562543123456",
            },
        ],
        "calendar": [
            {
                "id": "c-1",
                "time": "09:00 AM",
                "end_time": "09:45 AM",
                "title": "Product Architecture Standup",
                "location": "Home Office / Meet",
                "color": "#38bdf8",
            },
            {
                "id": "c-2",
                "time": "03:30 PM",
                "end_time": "04:45 PM",
                "title": "Soccer Practice — Westside Field",
                "location": "14 min drive",
                "color": "#34d399",
            },
            {
                "id": "c-3",
                "time": "06:30 PM",
                "end_time": "07:30 PM",
                "title": "Family Dinner & Movie Night Pick",
                "location": "Kitchen / Living Room",
                "color": "#a78bfa",
            },
        ],
        "commute": [
            {
                "id": "r-1",
                "label": "Downtown Pittsburgh",
                "mode": "drive",
                "minutes": 24,
                "normal_minutes": 22,
                "status": "light",
                "detail": "Clear via I-376 E (Parkway West)",
            },
            {
                "id": "r-2",
                "label": "Moon Area / PIT Airport",
                "mode": "drive",
                "minutes": 11,
                "normal_minutes": 11,
                "status": "on_time",
                "detail": "Smooth via University Blvd",
            },
        ],
        "weekend_events": [],
        "custom_widgets": [],
        "kitchen": {
            "meals": [
                {
                    "id": "m-1",
                    "day": today_str,
                    "is_today": True,
                    "title": "Lemon Herb Salmon & Roasted Broccoli",
                    "prep_time": "25 min",
                    "calories": "540 kcal",
                    "recipe_url": "https://www.budgetbytes.com/sheet-pan-lemon-garlic-salmon/",
                    "notes": "Thaw salmon fillets by 4:30 PM",
                },
                {
                    "id": "m-2",
                    "day": tomorrow_str,
                    "is_today": False,
                    "title": "Sheet-Pan Chicken Fajitas & Guac",
                    "prep_time": "30 min",
                    "calories": "610 kcal",
                    "recipe_url": "https://www.budgetbytes.com/oven-fajitas/",
                    "notes": "Use bell peppers & cilantro",
                },
                {
                    "id": "m-3",
                    "day": day3_str,
                    "is_today": False,
                    "title": "Creamy Tuscan White Bean Soup",
                    "prep_time": "35 min",
                    "calories": "460 kcal",
                    "recipe_url": "https://www.budgetbytes.com/tuscan-white-bean-pasta/",
                    "notes": "Serve with sourdough loaf",
                },
            ],
            "expiring": [
                {"id": "e-1", "name": "Organic Baby Spinach", "days_left": 1, "qty": "1 bag"},
                {"id": "e-2", "name": "Fresh Cilantro Bunch", "days_left": 2, "qty": "1 bunch"},
                {"id": "e-3", "name": "Greek Yogurt", "days_left": 3, "qty": "16 oz"},
            ],
            "timers": [],
        },
        "smarthome": {
            "indoor_temp_f": 70.5,
            "indoor_humidity": 44,
            "energy_kw": 2.4,
            "solar_kw": 3.8,
            "co2_ppm": 580,
            "pm25": 6.2,
            "front_door_locked": True,
            "back_door_locked": True,
            "garage_closed": True,
            "alarm_mode": "Armed Home",
            "energy_history": [1.8, 2.1, 2.6, 3.1, 2.9, 2.5, 2.2, 2.4],
        },
    }


class DashboardStore:
    """Thread-safe JSON persistence layer with atomic file writes."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path or (settings.data_dir / "state.json")
        self._lock = threading.RLock()
        self._state: dict[str, Any] = {}
        self._load()

    def _load(self) -> None:
        with self._lock:
            if self._path.exists():
                try:
                    raw = json.loads(self._path.read_text(encoding="utf-8"))
                    seed = _seed_state()
                    # Merge top-level keys so upgrades never break existing state.json
                    for key, val in seed.items():
                        if key not in raw:
                            raw[key] = val
                    for pref_key, pref_val in seed["preferences"].items():
                        raw["preferences"].setdefault(pref_key, pref_val)
                    if isinstance(raw["preferences"].get("visible_widgets"), dict):
                        for wk, wv in DEFAULT_VISIBLE_WIDGETS.items():
                            raw["preferences"]["visible_widgets"].setdefault(wk, wv)
                    self._state = raw
                    return
                except (json.JSONDecodeError, OSError):
                    pass
            self._state = _seed_state()
            self._save_unlocked()

    def _save_unlocked(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._state, indent=2), encoding="utf-8")
        tmp.replace(self._path)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._state)

    def get_preferences(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._state["preferences"])

    def update_preferences(self, updates: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            allowed = set(self._state["preferences"].keys())
            for k, v in updates.items():
                if k in allowed and v is not None:
                    if k == "visible_widgets" and isinstance(v, dict):
                        cur = dict(self._state["preferences"].get("visible_widgets", DEFAULT_VISIBLE_WIDGETS))
                        for wk, wv in v.items():
                            if wk in DEFAULT_VISIBLE_WIDGETS:
                                cur[wk] = bool(wv)
                        self._state["preferences"]["visible_widgets"] = cur
                    else:
                        self._state["preferences"][k] = v
            self._save_unlocked()
            return copy.deepcopy(self._state["preferences"])

    # --- Tasks ---
    def list_tasks(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._state["tasks"])

    def add_task(
        self,
        title: str,
        assignee: str = "Household",
        due: str = "Today",
        category: str = "daily",
    ) -> dict[str, Any]:
        with self._lock:
            color_map = {m["name"].lower(): m["color"] for m in self._state["members"]}
            color = color_map.get(assignee.lower(), "#38bdf8")
            task = {
                "id": f"t-{uuid.uuid4().hex[:8]}",
                "title": title.strip(),
                "assignee": assignee.strip() or "Household",
                "color": color,
                "due": due.strip() or "Today",
                "completed": False,
                "category": category if category in ("daily", "winddown") else "daily",
                "source": "local",
            }
            self._state["tasks"].insert(0, task)
            self._save_unlocked()
            return copy.deepcopy(task)

    def toggle_task(self, task_id: str, completed: bool | None = None) -> dict[str, Any] | None:
        with self._lock:
            for task in self._state["tasks"]:
                if task["id"] == task_id:
                    task["completed"] = (not task["completed"]) if completed is None else bool(completed)
                    self._save_unlocked()
                    return copy.deepcopy(task)
            return None

    def delete_task(self, task_id: str) -> bool:
        with self._lock:
            before = len(self._state["tasks"])
            self._state["tasks"] = [t for t in self._state["tasks"] if t["id"] != task_id]
            changed = len(self._state["tasks"]) != before
            if changed:
                self._save_unlocked()
            return changed

    # --- Parcels ---
    def list_parcels(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._state["parcels"])

    def add_parcel(self, parcel: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            item = {
                "id": f"p-{uuid.uuid4().hex[:8]}",
                "title": parcel["title"].strip(),
                "carrier": parcel.get("carrier", "USPS").strip(),
                "tracking_number": parcel.get("tracking_number", "").strip(),
                "status": parcel.get("status", "in_transit"),
                "status_label": parcel.get("status_label", "In Transit"),
                "eta": parcel.get("eta", "TBD"),
                "last_location": parcel.get("last_location", "Carrier received info"),
                "progress": int(parcel.get("progress", 35)),
                "tracking_url": parcel.get("tracking_url", ""),
            }
            self._state["parcels"].insert(0, item)
            self._save_unlocked()
            return copy.deepcopy(item)

    def update_parcel_status(
        self,
        parcel_id: str,
        status: str,
        status_label: str,
        progress: int,
        last_location: str | None = None,
        eta: str | None = None,
    ) -> dict[str, Any] | None:
        with self._lock:
            for parcel in self._state["parcels"]:
                if parcel["id"] == parcel_id:
                    parcel["status"] = status
                    parcel["status_label"] = status_label
                    parcel["progress"] = max(0, min(100, int(progress)))
                    if last_location is not None:
                        parcel["last_location"] = last_location
                    if eta is not None:
                        parcel["eta"] = eta
                    self._save_unlocked()
                    return copy.deepcopy(parcel)
            return None

    def delete_parcel(self, parcel_id: str) -> bool:
        with self._lock:
            before = len(self._state["parcels"])
            self._state["parcels"] = [p for p in self._state["parcels"] if p["id"] != parcel_id]
            changed = len(self._state["parcels"]) != before
            if changed:
                self._save_unlocked()
            return changed

    # --- Kitchen: Meals, Pantry, Timers ---
    def get_kitchen(self) -> dict[str, Any]:
        with self._lock:
            now_ts = time.time()
            # Prune timers that finished more than 5 minutes ago
            timers = self._state["kitchen"]["timers"]
            active_timers = [t for t in timers if t["ends_at"] > now_ts - 300]
            if len(active_timers) != len(timers):
                self._state["kitchen"]["timers"] = active_timers
                self._save_unlocked()
            return copy.deepcopy(self._state["kitchen"])

    def set_today_meal(
        self, title: str, prep_time: str = "30 min", recipe_url: str = "", notes: str = ""
    ) -> dict[str, Any]:
        with self._lock:
            meals = self._state["kitchen"]["meals"]
            for m in meals:
                if m.get("is_today"):
                    m["title"] = title.strip()
                    m["prep_time"] = prep_time.strip() or "30 min"
                    if recipe_url:
                        m["recipe_url"] = recipe_url.strip()
                    m["notes"] = notes.strip()
                    self._save_unlocked()
                    return copy.deepcopy(m)
            new_meal = {
                "id": f"m-{uuid.uuid4().hex[:8]}",
                "day": datetime.now().strftime("%A"),
                "is_today": True,
                "title": title.strip(),
                "prep_time": prep_time.strip() or "30 min",
                "calories": "",
                "recipe_url": recipe_url.strip(),
                "notes": notes.strip(),
            }
            meals.insert(0, new_meal)
            self._save_unlocked()
            return copy.deepcopy(new_meal)

    def add_expiring_item(self, name: str, days_left: int, qty: str = "1") -> dict[str, Any]:
        with self._lock:
            item = {
                "id": f"e-{uuid.uuid4().hex[:8]}",
                "name": name.strip(),
                "days_left": max(0, int(days_left)),
                "qty": qty.strip() or "1",
            }
            self._state["kitchen"]["expiring"].insert(0, item)
            self._save_unlocked()
            return copy.deepcopy(item)

    def delete_expiring_item(self, item_id: str) -> bool:
        with self._lock:
            before = len(self._state["kitchen"]["expiring"])
            self._state["kitchen"]["expiring"] = [
                i for i in self._state["kitchen"]["expiring"] if i["id"] != item_id
            ]
            changed = len(self._state["kitchen"]["expiring"]) != before
            if changed:
                self._save_unlocked()
            return changed

    def add_timer(self, label: str, duration_seconds: int) -> dict[str, Any]:
        with self._lock:
            now_ts = time.time()
            dur = max(10, int(duration_seconds))
            timer = {
                "id": f"tm-{uuid.uuid4().hex[:8]}",
                "label": label.strip() or "Kitchen Timer",
                "duration_seconds": dur,
                "started_at": now_ts,
                "ends_at": now_ts + dur,
            }
            self._state["kitchen"]["timers"].append(timer)
            self._save_unlocked()
            return copy.deepcopy(timer)

    def delete_timer(self, timer_id: str) -> bool:
        with self._lock:
            before = len(self._state["kitchen"]["timers"])
            self._state["kitchen"]["timers"] = [
                t for t in self._state["kitchen"]["timers"] if t["id"] != timer_id
            ]
            changed = len(self._state["kitchen"]["timers"]) != before
            if changed:
                self._save_unlocked()
            return changed

    # --- Calendar ---
    def list_calendar(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._state["calendar"])

    def add_calendar_event(
        self, title: str, event_time: str, end_time: str = "", location: str = "", color: str = "#38bdf8"
    ) -> dict[str, Any]:
        with self._lock:
            ev = {
                "id": f"c-{uuid.uuid4().hex[:8]}",
                "time": event_time.strip(),
                "end_time": end_time.strip(),
                "title": title.strip(),
                "location": location.strip(),
                "color": color,
            }
            self._state["calendar"].append(ev)
            self._save_unlocked()
            return copy.deepcopy(ev)

    def delete_calendar_event(self, event_id: str) -> bool:
        with self._lock:
            before = len(self._state["calendar"])
            self._state["calendar"] = [c for c in self._state["calendar"] if c["id"] != event_id]
            changed = len(self._state["calendar"]) != before
            if changed:
                self._save_unlocked()
            return changed

    # --- Smart Home ---
    def get_smarthome(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._state["smarthome"])

    def update_smarthome(self, updates: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            for k, v in updates.items():
                if k in self._state["smarthome"] and v is not None:
                    self._state["smarthome"][k] = v
            if "energy_kw" in updates and updates["energy_kw"] is not None:
                hist = self._state["smarthome"].setdefault("energy_history", [])
                hist.append(round(float(updates["energy_kw"]), 2))
                self._state["smarthome"]["energy_history"] = hist[-12:]
            self._save_unlocked()
            return copy.deepcopy(self._state["smarthome"])

    # --- Commute ---
    def get_commute(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._state["commute"])

    # --- Custom Weekend Events ---
    def list_weekend_events(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._state.get("weekend_events", []))

    def add_weekend_event(
        self, title: str, when: str, venue: str = "", category: str = "Weekend", url: str = ""
    ) -> dict[str, Any]:
        with self._lock:
            ev = {
                "id": f"we-{uuid.uuid4().hex[:8]}",
                "title": title.strip(),
                "when": when.strip() or "This Weekend",
                "venue": venue.strip() or self._state["preferences"].get("city_name", "Local"),
                "category": category.strip() or "Weekend",
                "url": url.strip(),
                "source": "custom",
            }
            self._state.setdefault("weekend_events", []).insert(0, ev)
            self._save_unlocked()
            return copy.deepcopy(ev)

    def delete_weekend_event(self, event_id: str) -> bool:
        with self._lock:
            events = self._state.get("weekend_events", [])
            before = len(events)
            self._state["weekend_events"] = [e for e in events if e["id"] != event_id]
            changed = len(self._state["weekend_events"]) != before
            if changed:
                self._save_unlocked()
            return changed

    # --- Custom User Widgets ---
    def list_custom_widgets(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._state.get("custom_widgets", []))

    def add_custom_widget(
        self,
        widget_type: str,
        title: str,
        column: str = "left",
        content: str = "",
        target_date: str = "",
        url: str = "",
    ) -> dict[str, Any]:
        with self._lock:
            wtype = widget_type if widget_type in ("note", "countdown", "qr", "embed") else "note"
            col = column if column in ("left", "center", "right") else "left"
            widget = {
                "id": f"cw-{uuid.uuid4().hex[:8]}",
                "type": wtype,
                "title": title.strip(),
                "column": col,
                "content": content.strip(),
                "target_date": target_date.strip(),
                "url": url.strip(),
            }
            self._state.setdefault("custom_widgets", []).append(widget)
            self._save_unlocked()
            return copy.deepcopy(widget)

    def delete_custom_widget(self, widget_id: str) -> bool:
        with self._lock:
            widgets = self._state.get("custom_widgets", [])
            before = len(widgets)
            self._state["custom_widgets"] = [w for w in widgets if w["id"] != widget_id]
            changed = len(self._state["custom_widgets"]) != before
            if changed:
                self._save_unlocked()
            return changed


store = DashboardStore()
