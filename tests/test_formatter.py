from datetime import datetime, timezone

from app.models import (
    Catalyst, Confidence, MacroEvent, OneMinuteSummary, Quote, ReportData,
)
from app.reports.formatter import format_whatsapp


def make_quote(ticker="NVDA", pct=5.2):
    return Quote(ticker=ticker, price=120.0, change=6.0, percent_change=pct, prev_close=114.0, open=115.0, high=121.0, low=114.5)


def make_empty_report():
    return ReportData(
        report_date="2026-08-08",
        generated_at=datetime.now(timezone.utc),
        top_stocks=[],
        gainers=[],
        losers=[],
        mover_reasons={},
        macro_events=[],
        tech_stories=[],
        ai_developments=[],
        watch_candidates=[],
        upcoming_catalysts=[],
        summary=OneMinuteSummary(
            market_bias="Mixed", biggest_stock="N/A", biggest_tech_story="N/A",
            biggest_risk="N/A", most_important_catalyst="N/A", watchlist=[],
        ),
    )


def test_format_whatsapp_includes_header_and_date():
    report = make_empty_report()
    text = format_whatsapp(report)
    assert "DAILY MARKET INTELLIGENCE" in text
    assert "August 8, 2026" in text


def test_format_whatsapp_never_emits_buy_sell_language():
    report = make_empty_report()
    text = format_whatsapp(report).lower()
    assert "buy nvda" not in text
    assert "sell tsla" not in text


def test_format_whatsapp_handles_empty_sections_gracefully():
    report = make_empty_report()
    text = format_whatsapp(report)
    assert "No significant gainers" in text
    assert "No major macro/market-moving events" in text
    assert "No qualifying tech stories" in text


def test_format_whatsapp_no_duplicate_dividers():
    report = make_empty_report()
    text = format_whatsapp(report)
    assert "━━━━━━━━━━━━━━━━━━\n━━━━━━━━━━━━━━━━━━" not in text
