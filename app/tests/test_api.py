"""Automated test suite for the Raspberry Pi Smart TV Dashboard backend."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server.main import app, compute_daypart
from server.services.news import build_local_news_feeds, parse_rss_xml
from server.services.parcels import carrier_tracking_url, normalize_status
from server.storage import DashboardStore


@pytest.fixture()
def isolated_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> DashboardStore:
    """Provide a clean temporary state.json for each test."""
    test_store = DashboardStore(tmp_path / "state.json")
    monkeypatch.setattr("server.main.store", test_store)
    monkeypatch.setattr("server.services.tasks.store", test_store)
    monkeypatch.setattr("server.services.parcels.store", test_store)
    monkeypatch.setattr("server.services.smarthome.store", test_store)
    monkeypatch.setattr("server.services.kitchen.store", test_store)
    return test_store


@pytest.fixture()
def client(isolated_store: DashboardStore) -> TestClient:
    return TestClient(app)


def test_health_and_static_pages(client: TestClient) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["service"] == "tv-dashboard-ui"

    tv_html = client.get("/")
    assert tv_html.status_code == 200
    assert "Smart TV Command Center" in tv_html.text

    manage_html = client.get("/manage")
    assert manage_html.status_code == 200
    assert "TV Dashboard Companion" in manage_html.text


def test_dashboard_payload_structure(client: TestClient) -> None:
    resp = client.get("/api/dashboard")
    assert resp.status_code == 200
    data = resp.json()

    for key in (
        "meta",
        "daypart",
        "weather",
        "commute",
        "tasks",
        "parcels",
        "calendar",
        "kitchen",
        "news",
        "markets",
        "weekend_events",
        "smarthome",
        "ticker",
    ):
        assert key in data, f"Missing top-level dashboard key: {key}"

    assert data["meta"]["city_name"] == "Moon Township, PA"
    assert data["meta"]["zip_code"] == "15108"
    assert len(data["markets"]["quotes"]) >= 5
    assert len(data["weekend_events"]["items"]) >= 3
    assert len(data["weather"]["rain_next_4h"]) == 4
    assert data["tasks"]["stats"]["total"] >= 1
    assert len(data["parcels"]["items"]) >= 1
    assert len(data["news"]["articles"]) >= 1
    assert len(data["ticker"]) >= 1


def test_tasks_crud_and_progress(client: TestClient) -> None:
    created = client.post(
        "/api/tasks",
        json={"title": "Water patio plants", "assignee": "Sam", "due": "6:00 PM", "category": "daily"},
    )
    assert created.status_code == 201
    task = created.json()
    assert task["completed"] is False

    toggled = client.patch(f"/api/tasks/{task['id']}", json={"completed": True})
    assert toggled.status_code == 200
    assert toggled.json()["completed"] is True

    deleted = client.delete(f"/api/tasks/{task['id']}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True


def test_parcels_webhook_and_status(client: TestClient) -> None:
    created = client.post(
        "/api/parcels/webhook",
        json={
            "title": "HDMI-CEC Micro Cable",
            "carrier": "UPS",
            "tracking_number": "1Z999888777",
            "status": "in_transit",
            "eta": "Friday",
        },
    )
    assert created.status_code == 201
    parcel = created.json()
    assert "ups.com/track" in parcel["tracking_url"]
    assert parcel["progress"] == 55

    updated = client.patch(
        f"/api/parcels/{parcel['id']}",
        json={"status": "out_for_delivery", "eta": "Today by 4 PM"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "out_for_delivery"
    assert updated.json()["progress"] == 90


def test_kitchen_meal_and_timer(client: TestClient) -> None:
    meal = client.put(
        "/api/kitchen/today",
        json={"title": "Thai Basil Tofu Bowls", "prep_time": "20 min", "notes": "Extra lime"},
    )
    assert meal.status_code == 200
    assert meal.json()["title"] == "Thai Basil Tofu Bowls"

    timer = client.post("/api/timers", json={"label": "Rice Cooker", "minutes": 15})
    assert timer.status_code == 201
    tid = timer.json()["id"]

    kitchen = client.get("/api/kitchen").json()
    assert any(t["id"] == tid and t["remaining_seconds"] > 800 for t in kitchen["timers"])

    assert client.delete(f"/api/timers/{tid}").status_code == 200


def test_smarthome_security_and_daypart_override(client: TestClient) -> None:
    sh = client.patch("/api/smarthome", json={"garage_closed": False, "energy_kw": 3.2})
    assert sh.status_code == 200

    dash = client.get("/api/dashboard").json()
    assert dash["smarthome"]["security_all_ok"] is False

    pref = client.patch("/api/settings", json={"daypart_override": "evening", "screensaver_active": True})
    assert pref.status_code == 200
    assert pref.json()["daypart_override"] == "evening"

    dash2 = client.get("/api/dashboard").json()
    assert dash2["daypart"]["mode"] == "evening"
    assert dash2["daypart"]["oled_dim"] is True
    assert dash2["meta"]["screensaver"]["active"] is True


def test_rss_and_atom_parsers() -> None:
    rss = """<?xml version="1.0"?>
    <rss version="2.0"><channel><title>Local Wire</title>
      <item><title>Bridge &amp; Transit Update</title><link>https://example.com/1</link><pubDate>Mon, 12 Dec</pubDate></item>
    </channel></rss>"""
    parsed_rss = parse_rss_xml(rss, "https://example.com/rss.xml")
    assert len(parsed_rss) == 1
    assert parsed_rss[0]["title"] == "Bridge & Transit Update"
    assert parsed_rss[0]["source"] == "Local Wire"

    atom = """<?xml version="1.0" encoding="utf-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom"><title>Tech Atom</title>
      <entry><title>Pi 5 Kiosk Tips</title><link rel="alternate" href="https://example.com/pi5"/><updated>2026-12-12</updated></entry>
    </feed>"""
    parsed_atom = parse_rss_xml(atom, "https://example.com/atom.xml")
    assert len(parsed_atom) == 1
    assert parsed_atom[0]["url"] == "https://example.com/pi5"


def test_daypart_and_carrier_helpers() -> None:
    assert compute_daypart("morning")["mode"] == "morning"
    assert compute_daypart("afternoon")["mode"] == "afternoon"
    assert compute_daypart("evening")["oled_dim"] is True
    assert "usps.com" in carrier_tracking_url("USPS", "9400111")
    assert normalize_status("out_for_delivery") == ("out_for_delivery", "Out for Delivery", 90)


def test_all_static_assets_served(client: TestClient) -> None:
    assets = [
        "/static/css/dashboard.css",
        "/static/css/manage.css",
        "/static/js/qr.js",
        "/static/js/dashboard.js",
        "/static/js/manage.js",
    ]
    for path in assets:
        resp = client.get(path)
        assert resp.status_code == 200, f"Asset failed: {path}"
        assert len(resp.content) > 500


def test_caddy_proxy_headers_for_companion_qr(client: TestClient) -> None:
    resp = client.get(
        "/api/dashboard",
        headers={"X-Forwarded-Proto": "https", "X-Forwarded-Host": "tv.example.com"},
    )
    assert resp.status_code == 200
    assert resp.json()["meta"]["manage_url"] == "https://tv.example.com/manage"


def test_widget_toggles_watchlist_location_and_weekend_events(client: TestClient) -> None:
    # Toggle widgets off/on
    r = client.patch("/api/settings", json={"visible_widgets": {"smarthome": False, "markets": True}})
    assert r.status_code == 200
    assert r.json()["visible_widgets"]["smarthome"] is False
    assert r.json()["visible_widgets"]["markets"] is True
    assert r.json()["visible_widgets"]["tasks"] is True

    # Update stock watchlist
    w = client.patch("/api/settings", json={"watchlist": ["^GSPC", "NVDA", "TSLA"]})
    assert w.status_code == 200
    assert w.json()["watchlist"] == ["^GSPC", "NVDA", "TSLA"]

    # Geocode Moon Township, PA 15108
    loc = client.post("/api/location/lookup", json={"query": "Moon Township, PA 15108"})
    assert loc.status_code == 200
    assert loc.json()["zip_code"] == "15108"
    assert loc.json()["city_name"] == "Moon Township, PA"

    # Local news RSS feed builder includes city & Pittsburgh metro for 15108
    feeds = build_local_news_feeds("Moon Township, PA", "15108")
    assert len(feeds) == 2
    assert "15108" in feeds[0]

    # Pin and delete a custom weekend event & verify suggestions are populated
    ev = client.post(
        "/api/weekend-events",
        json={"title": "Moon Park Movie Night", "when": "Sat • 7:00 PM", "venue": "Moon Park"},
    )
    assert ev.status_code == 201
    ev_id = ev.json()["id"]
    dash = client.get("/api/dashboard").json()
    assert any(item["id"] == ev_id for item in dash["weekend_events"]["items"])
    assert len(dash["weekend_events"]["suggestions"]) >= 3
    assert client.delete(f"/api/weekend-events/{ev_id}").status_code == 200

    # Add and delete a custom on-screen widget
    cw = client.post(
        "/api/widgets",
        json={"type": "countdown", "title": "Family Vacation", "column": "left", "target_date": "2026-12-25"},
    )
    assert cw.status_code == 201
    cw_id = cw.json()["id"]
    dash2 = client.get("/api/dashboard").json()
    assert any(w["id"] == cw_id for w in dash2["custom_widgets"])
    assert client.delete(f"/api/widgets/{cw_id}").status_code == 200

