from datetime import datetime, timezone

from app.models import NewsArticle
from app.news.language import filter_english, is_english


def article(headline, summary=""):
    return NewsArticle(
        headline=headline, summary=summary, url="https://x.com", source="Reuters",
        published_at=datetime.now(timezone.utc),
    )


def test_is_english_true_for_english_headline():
    a = article("Federal Reserve holds interest rates steady amid inflation concerns")
    assert is_english(a) is True


def test_is_english_false_for_non_english_headline():
    a = article("La Reserva Federal mantiene las tasas de interés estables en medio de la inflación")
    assert is_english(a) is False


def test_is_english_true_for_very_short_text_default_kept():
    a = article("NVDA up")
    assert is_english(a) is True


def test_filter_english_drops_non_english_and_keeps_english():
    articles = [
        article("Fed holds rates steady as inflation cools across the economy"),
        article("La banque centrale européenne relève ses taux d'intérêt directeurs aujourd'hui"),
    ]
    result = filter_english(articles)
    assert len(result) == 1
    assert result[0].headline.startswith("Fed holds")
