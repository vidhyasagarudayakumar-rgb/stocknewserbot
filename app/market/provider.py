"""MarketDataProvider abstraction so the market-data source can be swapped
(e.g. Finnhub now, Polygon / IEX / a paid real-time feed later) without
touching any other layer of the application.
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import requests

from app.config import INDEX_PROXIES, SECTOR_ETFS, Config
from app.market.movers import compute_movers
from app.models import Quote

logger = logging.getLogger(__name__)


class MarketDataProvider(ABC):
    """Abstract interface every market-data backend must implement."""

    @abstractmethod
    def get_quote(self, ticker: str) -> Optional[Quote]:
        ...

    def get_quotes(self, tickers: List[str]) -> Dict[str, Quote]:
        quotes: Dict[str, Quote] = {}
        for ticker in tickers:
            try:
                q = self.get_quote(ticker)
                if q is not None:
                    quotes[ticker] = q
            except Exception as exc:  # noqa: BLE001 - one bad ticker shouldn't kill the run
                logger.warning("Failed to fetch quote for %s: %s", ticker, exc)
        return quotes

    @abstractmethod
    def get_volume(self, ticker: str) -> Optional[Dict[str, float]]:
        """Return {'volume': today's volume, 'avg_volume': N-day average}."""

    def get_market_movers(self, tickers: List[str], top_n: int = 5) -> tuple[List[Quote], List[Quote]]:
        """Compute gainers/losers from the watched ticker universe.

        Free-tier market-data APIs generally do not expose a whole-market
        gainers/losers screener, so movers are computed from the configured
        WATCHLIST universe rather than the entire market. This is documented
        clearly in the README.
        """
        quotes = self.get_quotes(tickers)
        return compute_movers(quotes, top_n=top_n)

    def get_market_indices(self) -> Dict[str, Quote]:
        result = {}
        for name, symbol in INDEX_PROXIES.items():
            q = self.get_quote(symbol)
            if q:
                result[name] = q
        return result

    def get_sector_performance(self) -> Dict[str, Quote]:
        result = {}
        for name, symbol in SECTOR_ETFS.items():
            q = self.get_quote(symbol)
            if q:
                result[name] = q
        return result

    @abstractmethod
    def get_upcoming_earnings(self, days: int = 7) -> List[Dict]:
        """Return list of {'ticker', 'date', 'session'} for the next N days."""


class FinnhubMarketDataProvider(MarketDataProvider):
    """https://finnhub.io free-tier market data implementation."""

    BASE_URL = "https://finnhub.io/api/v1"

    def __init__(self, api_key: str, timeout: int = 10):
        self.api_key = api_key
        self.timeout = timeout
        self._session = requests.Session()
        # /stock/candle (used for volume) is a paid-plan-only endpoint on
        # Finnhub's free tier and returns 403 for every ticker. Once we see
        # that once, stop retrying it for the rest of this run instead of
        # spamming a warning per ticker.
        self._candle_endpoint_unavailable = False

    def _get(self, path: str, params: Dict) -> Optional[Dict]:
        if not self.api_key:
            logger.warning("FINNHUB_API_KEY not set - skipping call to %s", path)
            return None
        params = {**params, "token": self.api_key}
        try:
            resp = self._session.get(f"{self.BASE_URL}{path}", params=params, timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as exc:
            logger.warning("Finnhub request failed (%s): %s", path, exc)
            return None

    def get_quote(self, ticker: str) -> Optional[Quote]:
        data = self._get("/quote", {"symbol": ticker})
        if not data or data.get("c") in (None, 0):
            return None
        volume_info = self.get_volume(ticker) or {}
        return Quote(
            ticker=ticker,
            price=data.get("c", 0.0),
            change=data.get("d", 0.0) or 0.0,
            percent_change=data.get("dp", 0.0) or 0.0,
            prev_close=data.get("pc", 0.0),
            open=data.get("o", 0.0),
            high=data.get("h", 0.0),
            low=data.get("l", 0.0),
            volume=volume_info.get("volume"),
            avg_volume=volume_info.get("avg_volume"),
        )

    def get_volume(self, ticker: str) -> Optional[Dict[str, float]]:
        if self._candle_endpoint_unavailable or not self.api_key:
            return None

        to_ts = int(datetime.utcnow().timestamp())
        from_ts = int((datetime.utcnow() - timedelta(days=14)).timestamp())
        params = {"symbol": ticker, "resolution": "D", "from": from_ts, "to": to_ts, "token": self.api_key}
        try:
            resp = self._session.get(f"{self.BASE_URL}/stock/candle", params=params, timeout=self.timeout)
        except requests.RequestException as exc:
            logger.warning("Finnhub candle request failed for %s: %s", ticker, exc)
            return None

        if resp.status_code == 403:
            self._candle_endpoint_unavailable = True
            logger.warning(
                "Finnhub /stock/candle returned 403 Forbidden - historical candle data (used for "
                "volume/unusual-volume detection) requires a paid Finnhub plan and isn't available "
                "on the free tier. Volume scoring will use a neutral default for the rest of this "
                "run. Quotes, movers, earnings, and news are unaffected."
            )
            return None

        try:
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as exc:
            logger.warning("Finnhub candle request failed for %s: %s", ticker, exc)
            return None

        if not data or data.get("s") != "ok" or not data.get("v"):
            return None
        volumes = data["v"]
        if not volumes:
            return None
        today_volume = volumes[-1]
        history = volumes[:-1] or volumes
        avg_volume = sum(history) / len(history) if history else today_volume
        return {"volume": today_volume, "avg_volume": avg_volume}

    def get_upcoming_earnings(self, days: int = 7) -> List[Dict]:
        today = datetime.utcnow().date()
        end = today + timedelta(days=days)
        data = self._get(
            "/calendar/earnings",
            {"from": today.isoformat(), "to": end.isoformat()},
        )
        if not data:
            return []
        results = []
        for item in data.get("earningsCalendar", []):
            results.append(
                {
                    "ticker": item.get("symbol"),
                    "date": item.get("date"),
                    "session": item.get("hour", ""),
                }
            )
        return results


def get_market_data_provider(config: Config) -> MarketDataProvider:
    if config.market_data_provider == "finnhub":
        return FinnhubMarketDataProvider(api_key=config.finnhub_api_key)
    raise ValueError(f"Unsupported MARKET_DATA_PROVIDER: {config.market_data_provider}")
