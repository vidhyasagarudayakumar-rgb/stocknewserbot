from datetime import datetime, timezone

from app.models import NewsArticle
from app.news.deduplicator import deduplicate


def article(headline, source, url="", provider="test", minutes_ago=0):
    return NewsArticle(
        headline=headline, summary="", url=url, source=source,
        published_at=datetime(2026, 8, 8, 12, minutes_ago, tzinfo=timezone.utc),
        provider=provider,
    )


def test_deduplicate_removes_exact_url_duplicates():
    articles = [
        article("NVIDIA beats earnings expectations", "Reuters", url="https://x.com/1"),
        article("NVIDIA beats earnings expectations", "Reuters", url="https://x.com/1"),
    ]
    result = deduplicate(articles)
    assert len(result) == 1


def test_deduplicate_merges_similar_headlines_prefers_primary_source():
    articles = [
        article("Fed cuts interest rates by 25 basis points", "Some Blog", url="https://blog.com/1"),
        article("Federal Reserve cuts interest rates by 25 basis points", "Reuters", url="https://reuters.com/1"),
    ]
    result = deduplicate(articles)
    assert len(result) == 1
    assert result[0].source == "Reuters"


def test_deduplicate_keeps_distinct_stories():
    articles = [
        article("NVIDIA beats earnings expectations", "Reuters", url="https://x.com/1"),
        article("Tesla recalls vehicles over software issue", "Bloomberg", url="https://x.com/2"),
    ]
    result = deduplicate(articles)
    assert len(result) == 2
