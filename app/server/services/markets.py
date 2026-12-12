"""Live Finance & Stock Market service (indices + customizable watchlist)."""

from __future__ import annotations

import asyncio
import time
from datetime import datetime
from typing import Any

import httpx

DEFAULT_WATCHLIST = ["^GSPC", "^IXIC", "^DJI", "NVDA", "AAPL", "MSFT", "BTC-USD"]

SYMBOL_LABELS: dict[str, str] = {
    "^GSPC": "S&P 500",
    "^IXIC": "NASDAQ",
    "^DJI": "DOW",
    "^RUT": "Russell 2K",
    "BTC-USD": "Bitcoin",
    "ETH-USD": "Ethereum",
    "GC=F": "Gold",
    "CL=F": "Crude Oil",
}

FALLBACK_QUOTES: dict[str, dict[str, Any]] = {
    "^GSPC": {"symbol": "^GSPC", "name": "S&P 500", "price": 6052.40, "change": 28.65, "change_pct": 0.48},
    "^IXIC": {"symbol": "^IXIC", "name": "NASDAQ", "price": 19784.15, "change": 142.30, "change_pct": 0.72},
    "^DJI": {"symbol": "^DJI", "name": "DOW", "price": 44120.80, "change": 115.20, "change_pct": 0.26},
    "NVDA": {"symbol": "NVDA", "name": "NVDA", "price": 142.60, "change": 3.15, "change_pct": 2.26},
    "AAPL": {"symbol": "AAPL", "name": "AAPL", "price": 246.85, "change": 1.92, "change_pct": 0.78},
    "MSFT": {"symbol": "MSFT", "name": "MSFT", "price": 448.10, "change": -1.45, "change_pct": -0.32},
    "BTC-USD": {"symbol": "BTC-USD", "name": "Bitcoin", "price": 98420.00, "change": 1640.00, "change_pct": 1.69},
}

_MARKET_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_CACHE_TTL_SEC = 300  # 5 minutes


def _clean_symbol(sym: str) -> str:
    return sym.strip().upper().replace(" ", "")


async def _fetch_yahoo_quote(client: httpx.AsyncClient, symbol: str) -> dict[str, Any] | None:
    """Fetch quote & daily % change from Yahoo Finance chart API (no API key required)."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    try:
        resp = await client.get(
            url,
            params={"range": "2d", "interval": "1d"},
            headers={"User-Agent": "Mozilla/5.0 (compatible; PiSmartTVDashboard/1.0)"},
        )
        resp.raise_for_status()
        payload = resp.json()
        result = (payload.get("chart", {}).get("result") or [None])[0]
        if not result:
            return None
        meta = result.get("meta") or {}
        price = meta.get("regularMarketPrice")
        prev = meta.get("chartPreviousClose") or meta.get("previousClose")
        if price is None:
            return None
        price_f = float(price)
        prev_f = float(prev) if prev else price_f
        change = price_f - prev_f
        change_pct = (change / prev_f * 100.0) if prev_f else 0.0
        return {
            "symbol": symbol,
            "name": SYMBOL_LABELS.get(symbol, meta.get("symbol") or symbol),
            "price": round(price_f, 2),
            "change": round(change, 2),
            "change_pct": round(change_pct, 2),
            "currency": meta.get("currency", "USD"),
            "live": True,
        }
    except Exception:
        return None


async def get_markets(symbols: list[str] | None = None, force_refresh: bool = False) -> dict[str, Any]:
    raw_list = symbols if symbols else DEFAULT_WATCHLIST
    cleaned: list[str] = []
    for s in raw_list:
        c = _clean_symbol(s)
        if c and c not in cleaned:
            cleaned.append(c)
    if not cleaned:
        cleaned = list(DEFAULT_WATCHLIST)
    cleaned = cleaned[:8]

    cache_key = ",".join(cleaned)
    now = time.time()
    if not force_refresh and cache_key in _MARKET_CACHE:
        ts, cached_quotes = _MARKET_CACHE[cache_key]
        if now - ts < _CACHE_TTL_SEC:
            return {
                "source": "yahoo-live",
                "quotes": cached_quotes,
                "updated_at": datetime.fromtimestamp(ts).isoformat(),
            }

    live_quotes: list[dict[str, Any]] = []
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            results = await asyncio.gather(*[_fetch_yahoo_quote(client, s) for s in cleaned])
        live_quotes = [q for q in results if q is not None]
    except Exception:
        live_quotes = []

    if live_quotes:
        _MARKET_CACHE[cache_key] = (now, live_quotes)
        return {
            "source": "yahoo-live",
            "quotes": live_quotes,
            "updated_at": datetime.now().isoformat(),
        }

    # Graceful offline fallback preserving user's chosen symbols
    fallback_list: list[dict[str, Any]] = []
    for sym in cleaned:
        if sym in FALLBACK_QUOTES:
            fallback_list.append({**FALLBACK_QUOTES[sym], "live": False})
        else:
            fallback_list.append(
                {
                    "symbol": sym,
                    "name": SYMBOL_LABELS.get(sym, sym),
                    "price": 100.00,
                    "change": 0.00,
                    "change_pct": 0.00,
                    "live": False,
                }
            )
    return {
        "source": "offline-fallback",
        "quotes": fallback_list,
        "updated_at": datetime.now().isoformat(),
    }
