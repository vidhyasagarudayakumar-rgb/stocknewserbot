"""Deduplicate near-identical stories reported by multiple outlets/providers."""
from __future__ import annotations

from difflib import SequenceMatcher
from typing import List

from app.news.provider import is_primary_source
from app.models import NewsArticle

TITLE_SIMILARITY_THRESHOLD = 0.72


def _similar(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


def _preferred(a: NewsArticle, b: NewsArticle) -> NewsArticle:
    """When two articles describe the same story, keep the one from the
    more authoritative / primary source; break ties by recency."""
    a_primary, b_primary = is_primary_source(a.source), is_primary_source(b.source)
    if a_primary and not b_primary:
        return a
    if b_primary and not a_primary:
        return b
    return a if a.published_at >= b.published_at else b


def deduplicate(articles: List[NewsArticle]) -> List[NewsArticle]:
    """Remove duplicate/near-duplicate stories.

    Two articles are considered duplicates if they share a URL or if their
    headlines are highly similar (fuzzy match, catches "X raises $Y" vs
    "X closes $Y funding round" style re-reporting of the same event).
    """
    unique: List[NewsArticle] = []
    seen_urls = set()

    for article in articles:
        if not article.headline:
            continue
        if article.url and article.url in seen_urls:
            continue

        duplicate_index = None
        for idx, existing in enumerate(unique):
            if _similar(article.norm_title(), existing.norm_title()) >= TITLE_SIMILARITY_THRESHOLD:
                duplicate_index = idx
                break

        if duplicate_index is None:
            unique.append(article)
            if article.url:
                seen_urls.add(article.url)
        else:
            unique[duplicate_index] = _preferred(unique[duplicate_index], article)
            if article.url:
                seen_urls.add(article.url)

    return unique
