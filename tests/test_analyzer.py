from datetime import datetime, timedelta, timezone

from app.models import Confidence, NewsArticle
from app.news.analyzer import classify_macro_impact, determine_catalyst


def article(headline, source, tickers=None, hours_ago=1, summary=""):
    return NewsArticle(
        headline=headline, summary=summary, url="https://x.com", source=source,
        published_at=datetime.now(timezone.utc) - timedelta(hours=hours_ago),
        tickers=tickers or [],
    )


def test_determine_catalyst_confirmed_with_primary_source_and_keyword():
    articles = [article("NVDA beats earnings and raises guidance", "Reuters", tickers=["nvda"])]
    result = determine_catalyst("NVDA", "NVIDIA", articles)
    assert result.confidence == Confidence.CONFIRMED


def test_determine_catalyst_likely_with_secondary_source():
    articles = [article("NVDA beats earnings and raises guidance", "Random Blog", tickers=["nvda"])]
    result = determine_catalyst("NVDA", "NVIDIA", articles)
    assert result.confidence == Confidence.LIKELY


def test_determine_catalyst_none_when_no_relevant_articles():
    articles = [article("Tesla recalls vehicles", "Reuters", tickers=["tsla"])]
    result = determine_catalyst("NVDA", "NVIDIA", articles)
    assert result.confidence == Confidence.NONE
    assert result.label == "No clear catalyst identified."


def test_determine_catalyst_ignores_stale_articles():
    articles = [article("NVDA beats earnings", "Reuters", tickers=["nvda"], hours_ago=100)]
    result = determine_catalyst("NVDA", "NVIDIA", articles, lookback_hours=48)
    assert result.confidence == Confidence.NONE


def test_classify_macro_impact_bullish():
    a = article("Fed signals rate cut as inflation cools, stocks rally", "Reuters")
    assert classify_macro_impact(a) == "bullish"


def test_classify_macro_impact_bearish():
    a = article("Selloff deepens as jobs report misses expectations", "Reuters")
    assert classify_macro_impact(a) == "bearish"
