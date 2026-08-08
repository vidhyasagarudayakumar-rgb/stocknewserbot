"""Whole-market mover discovery, supplementing the fixed WATCHLIST.

Free-tier market-data APIs (Finnhub included) don't expose a whole-market
gainers/losers screener, so WATCHLIST-based movers can miss a stock that
"comes out of nowhere" (e.g. a mid-cap chipmaker spiking on a surprise
contract win) if it isn't already on your list.

This module queries Yahoo Finance's public, unauthenticated screener
endpoints to discover such surprises, independent of any configured
watchlist. It is an unofficial/undocumented endpoint - free, no API key,
but not a guaranteed stable contract. Failures degrade gracefully: on any
error this simply returns nothing, and the report falls back to
WATCHLIST-only movers (never crashes the run).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional

import requests

from app.models import Quote

logger = logging.getLogger(__name__)

SCREENER_URL = "https://query1.finance.yahoo.com/v1/finance/screener/predefined/saved"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; DailyMarketIntelligenceAgent/1.0)"}

# day_gainers/day_losers catch the biggest % movers; most_actives catches
# high-volume names that may not have moved much in % terms yet but are
# seeing unusual attention.
SCREEN_IDS = ("day_gainers", "day_losers", "most_actives")


@dataclass
class DiscoveredMover:
    quote: Quote
    company_name: Optional[str]


def _fetch_screen(scr_id: str, count: int, timeout: int) -> List[DiscoveredMover]:
    params = {"formatted": "false", "lang": "en-US", "region": "US", "scrIds": scr_id, "count": count}
    try:
        resp = requests.get(SCREENER_URL, params=params, headers=HEADERS, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("Market discovery: Yahoo screener request failed (%s): %s", scr_id, exc)
        return []

    results = (data.get("finance") or {}).get("result") or []
    if not results:
        return []

    movers = []
    for item in results[0].get("quotes", []):
        symbol = item.get("symbol")
        price = item.get("regularMarketPrice")
        pct = item.get("regularMarketChangePercent")
        if not symbol or price is None or pct is None:
            continue
        quote = Quote(
            ticker=symbol,
            price=price,
            change=item.get("regularMarketChange", 0.0) or 0.0,
            percent_change=pct,
            prev_close=item.get("regularMarketPreviousClose", price),
            open=item.get("regularMarketOpen", price),
            high=item.get("regularMarketDayHigh", price),
            low=item.get("regularMarketDayLow", price),
            volume=item.get("regularMarketVolume"),
            avg_volume=item.get("averageDailyVolume3Month"),
        )
        movers.append(DiscoveredMover(quote=quote, company_name=item.get("shortName")))
    return movers


def discover_trending_movers(count: int = 15, timeout: int = 10) -> Dict[str, DiscoveredMover]:
    """Combine day_gainers + day_losers + most_actives into one deduped pool
    of whole-market movers, independent of any configured WATCHLIST."""
    combined: Dict[str, DiscoveredMover] = {}
    for scr_id in SCREEN_IDS:
        for mover in _fetch_screen(scr_id, count=count, timeout=timeout):
            combined[mover.quote.ticker] = mover
    return combined
