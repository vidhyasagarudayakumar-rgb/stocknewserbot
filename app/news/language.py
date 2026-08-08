"""Filters non-English content so the report is always in English, no
matter what language the underlying source published in. NewsAPI is queried
with language=en already, but Finnhub's general/company news isn't
language-scoped, so this is applied uniformly across all providers as a
safety net rather than trusted per-provider.
"""
from __future__ import annotations

import logging
from typing import List

from langdetect import DetectorFactory, LangDetectException, detect

from app.models import NewsArticle

logger = logging.getLogger(__name__)

# langdetect's algorithm is probabilistic and non-deterministic without a
# fixed seed - pin it so filtering behaves consistently run to run.
DetectorFactory.seed = 0

# Below this length, language detection is unreliable (e.g. a 2-word
# headline fragment) - err on keeping the article rather than guessing.
MIN_CHARS_FOR_DETECTION = 15


def is_english(article: NewsArticle) -> bool:
    text = f"{article.headline} {article.summary}".strip()
    if len(text) < MIN_CHARS_FOR_DETECTION:
        return True
    try:
        return detect(text) == "en"
    except LangDetectException:
        return True


def filter_english(articles: List[NewsArticle]) -> List[NewsArticle]:
    kept = [a for a in articles if is_english(a)]
    dropped = len(articles) - len(kept)
    if dropped:
        logger.info("Filtered out %d non-English article(s)", dropped)
    return kept
