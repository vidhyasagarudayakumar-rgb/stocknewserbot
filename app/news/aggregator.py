"""Combine multiple NewsProvider backends into one merged, deduplicated,
recency-filtered stream. A failure in one provider (e.g. missing API key,
network error) never breaks the whole run.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import List

from app.news.deduplicator import deduplicate
from app.news.language import filter_english
from app.news.provider import NewsProvider
from app.models import NewsArticle

logger = logging.getLogger(__name__)


class NewsAggregator:
    def __init__(self, providers: List[NewsProvider]):
        self.providers = providers

    def _collect(self, method_name: str, *args, **kwargs) -> List[NewsArticle]:
        combined: List[NewsArticle] = []
        for provider in self.providers:
            try:
                method = getattr(provider, method_name)
                articles = method(*args, **kwargs)
                logger.info("%s.%s returned %d articles", provider.name, method_name, len(articles))
                combined.extend(articles)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Provider %s failed on %s: %s", provider.name, method_name, exc)
        before = len(combined)
        english_only = filter_english(combined)
        deduped = deduplicate(english_only)
        logger.info(
            "%s: %d articles collected, %d non-English removed, %d duplicates removed, %d remain",
            method_name, before, before - len(english_only), len(english_only) - len(deduped), len(deduped),
        )
        return deduped

    @staticmethod
    def within_hours(articles: List[NewsArticle], hours: int = 24) -> List[NewsArticle]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        return [a for a in articles if a.published_at >= cutoff]

    def get_latest_market_news(self, limit: int = 20) -> List[NewsArticle]:
        return sorted(self._collect("get_latest_market_news", limit=limit), key=lambda a: a.published_at, reverse=True)

    def get_stock_news(self, ticker: str, lookback_days: int = 3, limit: int = 10) -> List[NewsArticle]:
        return sorted(
            self._collect("get_stock_news", ticker=ticker, lookback_days=lookback_days, limit=limit),
            key=lambda a: a.published_at, reverse=True,
        )

    def get_technology_news(self, limit: int = 20) -> List[NewsArticle]:
        return sorted(self._collect("get_technology_news", limit=limit), key=lambda a: a.published_at, reverse=True)

    def get_macro_news(self, limit: int = 20) -> List[NewsArticle]:
        return sorted(self._collect("get_macro_news", limit=limit), key=lambda a: a.published_at, reverse=True)

    def get_ai_news(self, limit: int = 20) -> List[NewsArticle]:
        return sorted(self._collect("get_ai_news", limit=limit), key=lambda a: a.published_at, reverse=True)
