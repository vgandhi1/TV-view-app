"""RSS & Atom XML feed aggregator for local & curated news with QR handoff links."""

from __future__ import annotations

import asyncio
import html
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any
from urllib.parse import quote_plus, urlparse

import httpx

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")

_NEWS_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_NEWS_TTL_SEC = 900  # 15 minutes

FALLBACK_ARTICLES: list[dict[str, Any]] = [
    {
        "id": "fb-1",
        "title": "Local transit agency announces expanded express bus frequency on weekday mornings",
        "source": "Local Transit Desk",
        "url": "https://www.npr.org/sections/news/",
        "published": "Today",
        "category": "Local",
    },
    {
        "id": "fb-2",
        "title": "Raspberry Pi OS releases performance optimizations for Chromium hardware video & kiosk displays",
        "source": "Tech Dispatch",
        "url": "https://www.raspberrypi.com/news/",
        "published": "2h ago",
        "category": "Tech",
    },
    {
        "id": "fb-3",
        "title": "Weekend farmers market returns downtown with seasonal produce and local bakeries",
        "source": "Neighborhood Wire",
        "url": "https://www.npr.org/",
        "published": "3h ago",
        "category": "Community",
    },
    {
        "id": "fb-4",
        "title": "Smart home Matter 1.4 standard expands solar, battery, and energy management telemetry",
        "source": "Connected Home",
        "url": "https://www.home-assistant.io/blog/",
        "published": "5h ago",
        "category": "Smart Home",
    },
    {
        "id": "fb-5",
        "title": "City parks department opens twilight botanical garden walk through the weekend",
        "source": "City Guide",
        "url": "https://www.npr.org/",
        "published": "6h ago",
        "category": "Events",
    },
]


def _clean_text(raw: str | None) -> str:
    if not raw:
        return ""
    text = html.unescape(_TAG_RE.sub("", raw))
    return _WS_RE.sub(" ", text).strip()


def _source_name_from_url(url: str) -> str:
    host = urlparse(url).netloc.lower().replace("www.", "")
    if "news.google.com" in host:
        return "Local News"
    if "npr.org" in host:
        return "NPR News"
    if "hnrss.org" in host or "ycombinator" in host:
        return "Hacker News"
    if "theverge.com" in host:
        return "The Verge"
    if "reddit.com" in host:
        return "Reddit Local"
    parts = host.split(".")
    return parts[0].upper() if len(parts[0]) <= 3 else parts[0].capitalize()


def parse_rss_xml(xml_text: str, feed_url: str, max_items: int = 5) -> list[dict[str, Any]]:
    """Parse both RSS 2.0 (<item>) and Atom (<entry>) XML feeds cleanly."""
    items: list[dict[str, Any]] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return items

    default_source = _source_name_from_url(feed_url)

    # Try RSS 2.0 channel/item
    channel = root.find("channel")
    if channel is not None:
        ch_title = _clean_text(channel.findtext("title"))
        source = ch_title[:24] if ch_title else default_source
        for idx, item in enumerate(channel.findall("item")[:max_items]):
            title = _clean_text(item.findtext("title"))
            link = (item.findtext("link") or "").strip()
            pub = _clean_text(item.findtext("pubDate"))
            if title and link:
                items.append(
                    {
                        "id": f"rss-{abs(hash(link)) % 1000000}-{idx}",
                        "title": title,
                        "source": source,
                        "url": link,
                        "published": pub[:16] if pub else "Latest",
                        "category": "News",
                    }
                )
        return items

    # Fallback: Atom feed
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    feed_title = _clean_text(root.findtext("atom:title", default="", namespaces=ns) or root.findtext("title"))
    source = feed_title[:24] if feed_title else default_source
    entries = root.findall("atom:entry", ns) or root.findall("entry")
    for idx, entry in enumerate(entries[:max_items]):
        title = _clean_text(entry.findtext("atom:title", default="", namespaces=ns) or entry.findtext("title"))
        link_el = entry.find("atom:link[@rel='alternate']", ns)
        if link_el is None:
            link_el = entry.find("atom:link", ns)
        if link_el is None:
            link_el = entry.find("link")
        link = ""
        if link_el is not None:
            link = (link_el.attrib.get("href") or link_el.text or "").strip()
        updated = _clean_text(
            entry.findtext("atom:updated", default="", namespaces=ns)
            or entry.findtext("atom:published", default="", namespaces=ns)
            or entry.findtext("updated")
        )
        if title and link:
            items.append(
                {
                    "id": f"atom-{abs(hash(link)) % 1000000}-{idx}",
                    "title": title,
                    "source": source,
                    "url": link,
                    "published": updated[:10] if updated else "Latest",
                    "category": "News",
                }
            )
    return items


async def _fetch_single_feed(client: httpx.AsyncClient, url: str) -> list[dict[str, Any]]:
    try:
        resp = await client.get(url, headers={"User-Agent": "PiSmartTVDashboard/1.0"})
        resp.raise_for_status()
        return parse_rss_xml(resp.text, url, max_items=4)
    except Exception:
        return []


def build_local_news_feeds(city_name: str, zip_code: str = "") -> list[str]:
    """Generate live Google News RSS feeds tailored to the user's selected city/ZIP."""
    city = (city_name or "").strip()
    z = (zip_code or "").strip()
    if not city and not z:
        return []
    feeds: list[str] = []
    # Exact town/city + ZIP local feed (e.g., Moon Township, PA 15108)
    q1 = quote_plus(f'"{city}" {z} news'.strip())
    feeds.append(f"https://news.google.com/rss/search?q={q1}&hl=en-US&gl=US&ceid=US:en")
    # For Moon Township / 15108, also include Greater Pittsburgh local metro news
    if "moon" in city.lower() or z == "15108":
        q2 = quote_plus('"Moon Township" OR "Pittsburgh" local news')
        feeds.append(f"https://news.google.com/rss/search?q={q2}&hl=en-US&gl=US&ceid=US:en")
    return feeds


async def get_news(
    feed_urls: list[str],
    city_name: str = "",
    zip_code: str = "",
    local_news_enabled: bool = True,
    force_refresh: bool = False,
) -> dict[str, Any]:
    local_feeds = build_local_news_feeds(city_name, zip_code) if local_news_enabled else []
    combined_feeds: list[str] = []
    for u in local_feeds + list(feed_urls or []):
        if u and u not in combined_feeds:
            combined_feeds.append(u)

    cache_key = f"{city_name}|{zip_code}|" + "|".join(combined_feeds)
    now = time.time()
    if not force_refresh and cache_key in _NEWS_CACHE:
        ts, cached_articles = _NEWS_CACHE[cache_key]
        if now - ts < _NEWS_TTL_SEC:
            return {
                "source": "rss-live",
                "city": city_name,
                "articles": cached_articles,
                "updated_at": datetime.fromtimestamp(ts).isoformat(),
            }

    articles: list[dict[str, Any]] = []
    if combined_feeds:
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
            results = await asyncio.gather(*[_fetch_single_feed(client, u) for u in combined_feeds[:6]])

        # Clean up Google News "Title - Publisher" formatting & tag local articles
        local_count = len(local_feeds)
        for feed_idx, feed_items in enumerate(results):
            is_local = feed_idx < local_count
            for art in feed_items:
                if is_local:
                    art["category"] = "Local"
                    if " - " in art["title"]:
                        headline, pub = art["title"].rsplit(" - ", 1)
                        art["title"] = headline.strip()
                        art["source"] = f"LOCAL • {pub.strip()[:18]}"
                    else:
                        art["source"] = f"LOCAL • {(city_name or 'City')[:16]}"

        # Put local articles first, then interleave curated feeds
        seen_titles: set[str] = set()
        for feed_items in results[:local_count]:
            for art in feed_items:
                norm = art["title"].lower()
                if norm not in seen_titles:
                    seen_titles.add(norm)
                    articles.append(art)

        other_results = results[local_count:]
        max_len = max((len(r) for r in other_results), default=0)
        for i in range(max_len):
            for feed_items in other_results:
                if i < len(feed_items):
                    art = feed_items[i]
                    norm = art["title"].lower()
                    if norm not in seen_titles:
                        seen_titles.add(norm)
                        articles.append(art)

    if articles:
        articles = articles[:10]
        _NEWS_CACHE[cache_key] = (now, articles)
        return {
            "source": "rss-live",
            "city": city_name,
            "articles": articles,
            "updated_at": datetime.now().isoformat(),
        }

    return {
        "source": "offline-fallback",
        "city": city_name,
        "articles": list(FALLBACK_ARTICLES),
        "updated_at": datetime.now().isoformat(),
    }


def build_ticker_items(
    weather: dict[str, Any],
    commute: list[dict[str, Any]],
    parcels: list[dict[str, Any]],
    articles: list[dict[str, Any]],
    markets: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    """Compose bottom 5% scrolling ticker items: markets + weather/transit + deliveries + headlines."""
    ticker: list[dict[str, str]] = []

    if weather.get("alert"):
        ticker.append({"tag": "WEATHER", "text": str(weather["alert"])})

    for q in (markets or {}).get("quotes", [])[:5]:
        arrow = "▲" if float(q.get("change_pct", 0)) >= 0 else "▼"
        sign = "+" if float(q.get("change_pct", 0)) >= 0 else ""
        ticker.append(
            {
                "tag": "MARKET",
                "text": f"{q['name']} {q['price']:,.2f} {arrow} {sign}{q['change_pct']:.2f}%",
            }
        )

    for route in commute:
        ticker.append(
            {
                "tag": "TRANSIT" if route.get("mode") == "transit" else "TRAFFIC",
                "text": f"{route['label']}: {route['minutes']} min ({route.get('detail', 'Normal flow')})",
            }
        )

    for parcel in parcels:
        if parcel.get("status") == "out_for_delivery":
            ticker.append(
                {
                    "tag": "DELIVERY",
                    "text": f"{parcel['carrier']} Out for Delivery: {parcel['title']} — {parcel.get('eta', 'Today')}",
                }
            )

    for art in articles[:6]:
        ticker.append({"tag": art.get("source", "NEWS").upper()[:14], "text": art["title"]})

    return ticker
