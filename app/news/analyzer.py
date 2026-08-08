"""Turn raw news articles into catalyst judgements for stock moves, and
bullish/bearish/mixed impact tags for macro events.

Explicitly distinguishes:
  NEWS        - a reported fact from an article
  ANALYSIS    - our interpretation connecting news to a price move
  SPECULATION - forward-looking / uncertain, always labelled as such

Never invents a reason for a move. If no relevant article is found, the
catalyst is reported as Confidence.NONE ("No clear catalyst identified.").
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from app.models import Catalyst, Confidence, NewsArticle
from app.news.provider import is_primary_source

CATALYST_KEYWORDS = (
    "earnings", "beat", "miss", "guidance", "upgrade", "downgrade",
    "price target", "acquisition", "acquire", "merger", "partnership",
    "contract", "deal", "lawsuit", "investigation", "recall", "fda",
    "approval", "launch", "unveil", "layoff", "ceo", "resign", "ipo",
    "buyback", "dividend", "sec filing", "regulatory", "antitrust",
    "tariff", "sanction", "chip", "ban", "outage", "breach", "hack",
)

BULLISH_WORDS = ("beat", "surge", "rally", "cut rates", "rate cut", "upgrade", "record", "growth", "approval", "strong")
BEARISH_WORDS = ("miss", "plunge", "selloff", "sell-off", "rate hike", "downgrade", "recall", "lawsuit", "investigation", "weak", "recession", "layoff")


def _mentions_ticker_or_company(article: NewsArticle, ticker: str, company: str) -> bool:
    haystack = f"{article.headline} {article.summary}".lower()
    if ticker.lower() in article.tickers or f"${ticker.lower()}" in haystack:
        return True
    if re.search(rf"\b{re.escape(ticker.lower())}\b", haystack):
        return True
    if company and company.lower() in haystack:
        return True
    return False


def _has_catalyst_keyword(article: NewsArticle) -> bool:
    haystack = f"{article.headline} {article.summary}".lower()
    return any(kw in haystack for kw in CATALYST_KEYWORDS)


def determine_catalyst(
    ticker: str,
    company: str,
    articles: List[NewsArticle],
    lookback_hours: int = 48,
) -> Catalyst:
    """Best-effort catalyst detection for a stock's price move.

    🟢 CONFIRMED - relevant, recent article from a primary/reputable source
                   with an explicit catalyst keyword.
    🟡 LIKELY    - relevant, recent article but source is not primary, or the
                   keyword match is weaker.
    🔴 NONE      - nothing credible found; never fabricated.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
    relevant = [
        a for a in articles
        if a.published_at >= cutoff and _mentions_ticker_or_company(a, ticker, company)
    ]

    if not relevant:
        return Catalyst(confidence=Confidence.NONE, description="No clear catalyst identified.", articles=[])

    with_keywords = [a for a in relevant if _has_catalyst_keyword(a)]
    candidates = with_keywords or relevant

    primary_candidates = [a for a in candidates if is_primary_source(a.source)]
    best = (primary_candidates or candidates)[0]

    confidence = Confidence.CONFIRMED if (with_keywords and is_primary_source(best.source)) else Confidence.LIKELY

    return Catalyst(
        confidence=confidence,
        description=best.headline,
        articles=candidates[:3],
    )


def classify_macro_impact(article: NewsArticle) -> str:
    """Very lightweight bullish/bearish/mixed tag based on keyword polarity.
    This is analysis, not a guaranteed market reaction."""
    haystack = f"{article.headline} {article.summary}".lower()
    bullish_hits = sum(1 for w in BULLISH_WORDS if w in haystack)
    bearish_hits = sum(1 for w in BEARISH_WORDS if w in haystack)
    if bullish_hits > bearish_hits:
        return "bullish"
    if bearish_hits > bullish_hits:
        return "bearish"
    return "mixed"
