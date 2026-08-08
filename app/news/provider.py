"""NewsProvider abstraction so multiple news backends can be combined and
swapped independently of the rest of the system.
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from typing import List

import requests

from app.config import Config
from app.models import NewsArticle

logger = logging.getLogger(__name__)

PRIMARY_SOURCES = {
    "reuters", "bloomberg", "cnbc", "wall street journal", "wsj",
    "financial times", "ft.com", "sec.gov", "sec", "nasdaq", "nyse",
    "federal reserve", "federalreserve.gov", "yahoo finance", "prnewswire",
    "businesswire", "globe newswire", "globenewswire",
}


def is_primary_source(source: str) -> bool:
    return source.strip().lower() in PRIMARY_SOURCES


class NewsProvider(ABC):
    """Abstract interface every news backend must implement."""

    name: str = "base"

    @abstractmethod
    def get_latest_market_news(self, limit: int = 20) -> List[NewsArticle]:
        ...

    @abstractmethod
    def get_stock_news(self, ticker: str, lookback_days: int = 3, limit: int = 10) -> List[NewsArticle]:
        ...

    @abstractmethod
    def get_technology_news(self, limit: int = 20) -> List[NewsArticle]:
        ...

    @abstractmethod
    def get_macro_news(self, limit: int = 20) -> List[NewsArticle]:
        ...

    @abstractmethod
    def get_ai_news(self, limit: int = 20) -> List[NewsArticle]:
        ...


class FinnhubNewsProvider(NewsProvider):
    """https://finnhub.io free-tier news implementation."""

    name = "finnhub"
    BASE_URL = "https://finnhub.io/api/v1"

    TECH_KEYWORDS = (
        "ai", "artificial intelligence", "chip", "semiconductor", "cloud",
        "software", "cybersecurity", "robot", "autonomous", "startup",
        "app", "data center", "gpu", "quantum",
    )
    MACRO_KEYWORDS = (
        "federal reserve", "fed ", "interest rate", "inflation", "cpi",
        "ppi", "jobs report", "unemployment", "treasury", "yield", "oil",
        "tariff", "opec", "geopolit", "recession", "gdp",
    )
    AI_KEYWORDS = (
        "openai", "chatgpt", "anthropic", "claude", "gemini", "deepmind",
        "artificial intelligence", " ai ", "ai agent", "llm", "large language model",
        "copilot", "nvidia ai",
    )

    def __init__(self, api_key: str, timeout: int = 10):
        self.api_key = api_key
        self.timeout = timeout
        self._session = requests.Session()

    def _get(self, path: str, params: dict):
        if not self.api_key:
            logger.warning("FINNHUB_API_KEY not set - skipping news call to %s", path)
            return None
        params = {**params, "token": self.api_key}
        try:
            resp = self._session.get(f"{self.BASE_URL}{path}", params=params, timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as exc:
            logger.warning("Finnhub news request failed (%s): %s", path, exc)
            return None

    def _to_article(self, item: dict) -> NewsArticle:
        published = datetime.fromtimestamp(item.get("datetime", 0), tz=timezone.utc)
        return NewsArticle(
            headline=item.get("headline", "").strip(),
            summary=item.get("summary", "").strip(),
            url=item.get("url", ""),
            source=item.get("source", "Finnhub"),
            published_at=published,
            tickers=[item["related"]] if item.get("related") else [],
            provider=self.name,
        )

    def _general_news(self, limit: int) -> List[NewsArticle]:
        data = self._get("/news", {"category": "general"})
        if not data:
            return []
        return [self._to_article(item) for item in data[:limit]]

    def get_latest_market_news(self, limit: int = 20) -> List[NewsArticle]:
        return self._general_news(limit)

    def get_stock_news(self, ticker: str, lookback_days: int = 3, limit: int = 10) -> List[NewsArticle]:
        today = datetime.utcnow().date()
        start = today - timedelta(days=lookback_days)
        data = self._get(
            "/company-news",
            {"symbol": ticker, "from": start.isoformat(), "to": today.isoformat()},
        )
        if not data:
            return []
        return [self._to_article(item) for item in data[:limit]]

    def _filter_by_keywords(self, articles: List[NewsArticle], keywords: tuple, limit: int) -> List[NewsArticle]:
        matched = []
        for a in articles:
            haystack = f" {a.headline.lower()} {a.summary.lower()} "
            if any(kw in haystack for kw in keywords):
                matched.append(a)
        return matched[:limit]

    def get_technology_news(self, limit: int = 20) -> List[NewsArticle]:
        pool = self._general_news(limit=50)
        return self._filter_by_keywords(pool, self.TECH_KEYWORDS, limit)

    def get_macro_news(self, limit: int = 20) -> List[NewsArticle]:
        pool = self._general_news(limit=50)
        return self._filter_by_keywords(pool, self.MACRO_KEYWORDS, limit)

    def get_ai_news(self, limit: int = 20) -> List[NewsArticle]:
        pool = self._general_news(limit=50)
        return self._filter_by_keywords(pool, self.AI_KEYWORDS, limit)


class NewsApiProvider(NewsProvider):
    """https://newsapi.org implementation - broader coverage of reputable
    outlets (Reuters, Bloomberg, CNBC, WSJ, FT) via keyword search. Optional:
    only used if NEWSAPI_API_KEY is configured.
    """

    name = "newsapi"
    BASE_URL = "https://newsapi.org/v2/everything"
    TRUSTED_DOMAINS = (
        "reuters.com,bloomberg.com,cnbc.com,wsj.com,ft.com,nasdaq.com,"
        "prnewswire.com,businesswire.com"
    )

    def __init__(self, api_key: str, timeout: int = 10):
        self.api_key = api_key
        self.timeout = timeout
        self._session = requests.Session()

    def _search(self, query: str, limit: int) -> List[NewsArticle]:
        if not self.api_key:
            logger.warning("NEWSAPI_API_KEY not set - skipping NewsAPI query: %s", query)
            return []
        params = {
            "q": query,
            "language": "en",
            "sortBy": "publishedAt",
            "pageSize": min(limit, 100),
            "apiKey": self.api_key,
        }
        try:
            resp = self._session.get(self.BASE_URL, params=params, timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as exc:
            logger.warning("NewsAPI request failed (%s): %s", query, exc)
            return []

        articles = []
        for item in data.get("articles", [])[:limit]:
            published_raw = item.get("publishedAt")
            try:
                published = datetime.fromisoformat(published_raw.replace("Z", "+00:00")) if published_raw else datetime.now(timezone.utc)
            except ValueError:
                published = datetime.now(timezone.utc)
            source_name = (item.get("source") or {}).get("name", "NewsAPI")
            articles.append(
                NewsArticle(
                    headline=(item.get("title") or "").strip(),
                    summary=(item.get("description") or "").strip(),
                    url=item.get("url", ""),
                    source=source_name,
                    published_at=published,
                    tickers=[],
                    provider=self.name,
                )
            )
        return articles

    def get_latest_market_news(self, limit: int = 20) -> List[NewsArticle]:
        return self._search("stock market OR Wall Street OR S&P 500 OR Nasdaq", limit)

    def get_stock_news(self, ticker: str, lookback_days: int = 3, limit: int = 10) -> List[NewsArticle]:
        return self._search(f'"{ticker}" stock', limit)

    def get_technology_news(self, limit: int = 20) -> List[NewsArticle]:
        return self._search(
            "artificial intelligence OR semiconductor OR cloud computing OR "
            "cybersecurity OR big tech OR robotics OR software",
            limit,
        )

    def get_macro_news(self, limit: int = 20) -> List[NewsArticle]:
        return self._search(
            "Federal Reserve OR inflation OR CPI OR interest rates OR "
            "jobs report OR Treasury yields OR tariffs",
            limit,
        )

    def get_ai_news(self, limit: int = 20) -> List[NewsArticle]:
        return self._search(
            "OpenAI OR Anthropic OR \"artificial intelligence\" OR \"AI agent\" OR "
            "Nvidia AI OR Google DeepMind OR \"large language model\"",
            limit,
        )


def get_news_providers(config: Config) -> List[NewsProvider]:
    providers: List[NewsProvider] = []
    for name in config.news_providers:
        if name == "finnhub":
            providers.append(FinnhubNewsProvider(api_key=config.finnhub_api_key))
        elif name == "newsapi":
            providers.append(NewsApiProvider(api_key=config.newsapi_api_key))
        else:
            logger.warning("Unknown news provider configured: %s", name)
    return providers
