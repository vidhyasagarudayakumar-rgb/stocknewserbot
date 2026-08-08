"""Assembles market data + news into a ReportData object.

This is the "morning intelligence desk" brain: it decides what's worth
surfacing and why, but never issues buy/sell signals and never fabricates a
catalyst - a missing explanation is reported as "No clear catalyst
identified." rather than guessed at.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List

from app.config import Config
from app.market.discovery import discover_trending_movers
from app.market.movers import compute_movers, rank_by_absolute_move
from app.market.provider import MarketDataProvider
from app.market.scoring import (
    compute_watch_score,
    news_importance_score,
    price_movement_score,
    volume_score,
)
from app.models import (
    Catalyst,
    Confidence,
    MacroEvent,
    OneMinuteSummary,
    Quote,
    ReportData,
    StockHighlight,
    UpcomingCatalyst,
    WatchCandidate,
)
from app.news.aggregator import NewsAggregator
from app.news.analyzer import classify_macro_impact, determine_catalyst
from app.reports.selection import select_capped
from app.tech.analyzer import extract_ai_developments, rank_tech_stories

logger = logging.getLogger(__name__)

# Heuristic "hot sector" boost - not a factual claim, just an internal
# scoring aid so AI/semiconductor names get slightly higher sector_relevance.
HOT_SECTOR_TICKERS = {"NVDA", "AMD", "AVGO", "SMCI", "MU", "ARM", "TSM", "PLTR", "CRWD", "PANW", "SNOW"}

COMPANY_NAMES = {
    "AAPL": "Apple", "MSFT": "Microsoft", "GOOGL": "Alphabet", "AMZN": "Amazon",
    "NVDA": "NVIDIA", "META": "Meta Platforms", "TSLA": "Tesla", "AMD": "AMD",
    "AVGO": "Broadcom", "NFLX": "Netflix", "CRM": "Salesforce", "ORCL": "Oracle",
    "ADBE": "Adobe", "INTC": "Intel", "QCOM": "Qualcomm", "PLTR": "Palantir",
    "SMCI": "Super Micro Computer", "MU": "Micron", "ARM": "Arm Holdings",
    "SNOW": "Snowflake", "PANW": "Palo Alto Networks", "CRWD": "CrowdStrike",
    "NOW": "ServiceNow", "IBM": "IBM", "UBER": "Uber",
}


def company_name(ticker: str) -> str:
    return COMPANY_NAMES.get(ticker, ticker)


class ReportGenerator:
    def __init__(self, market_provider: MarketDataProvider, news_aggregator: NewsAggregator, config: Config):
        self.market = market_provider
        self.news = news_aggregator
        self.config = config
        self._discovered_names: Dict[str, str] = {}

    def _company_name(self, ticker: str) -> str:
        return self._discovered_names.get(ticker) or company_name(ticker)

    def generate(self) -> ReportData:
        today = date.today()
        logger.info("Generating report for %s", today.isoformat())

        watchlist_quotes = self.market.get_quotes(self.config.watchlist)
        logger.info("Fetched quotes for %d/%d watchlist tickers", len(watchlist_quotes), len(self.config.watchlist))

        discovered_quotes: Dict[str, Quote] = {}
        if self.config.market_discovery_enabled:
            try:
                discovered = discover_trending_movers(count=self.config.market_discovery_count)
            except Exception as exc:  # noqa: BLE001 - discovery is a bonus, never fatal
                logger.warning("Market discovery failed, continuing with WATCHLIST only: %s", exc)
                discovered = {}
            self._discovered_names = {t: d.company_name for t, d in discovered.items() if d.company_name}
            # Only tickers not already in the configured watchlist count as "discovered".
            discovered_quotes = {t: d.quote for t, d in discovered.items() if t not in watchlist_quotes}
            logger.info(
                "Whole-market discovery found %d trending tickers, %d new (not already in WATCHLIST)",
                len(discovered), len(discovered_quotes),
            )

        all_quotes = {**watchlist_quotes, **discovered_quotes}
        discovered_tickers = sorted(discovered_quotes.keys())

        # Gainers/losers/top-stocks stay anchored to WATCHLIST so your
        # tracked names always show up, even on a day a small/mid-cap
        # outside stock has a much bigger % move. Discovered surprises get
        # their own separate callout below instead of competing for the
        # same ranked slots.
        gainers, losers = compute_movers(watchlist_quotes, top_n=5)
        discovered_movers = rank_by_absolute_move(discovered_quotes, top_n=5) if discovered_quotes else []
        mover_reasons = self._build_mover_reasons(gainers + losers + discovered_movers)

        top_stocks = self._build_top_stocks(watchlist_quotes)
        macro_events = self._build_macro_events()
        tech_stories = self._build_tech_stories()
        ai_developments = self._build_ai_developments()
        watch_candidates = self._build_watch_candidates(all_quotes, watchlist_quotes, gainers, losers, discovered_movers)
        upcoming_catalysts = self._build_upcoming_catalysts()

        summary = self._build_summary(macro_events, tech_stories, watch_candidates)

        return ReportData(
            report_date=today.isoformat(),
            generated_at=datetime.now(timezone.utc),
            top_stocks=top_stocks,
            gainers=gainers,
            losers=losers,
            mover_reasons=mover_reasons,
            macro_events=macro_events,
            tech_stories=tech_stories,
            ai_developments=ai_developments,
            watch_candidates=watch_candidates,
            upcoming_catalysts=upcoming_catalysts,
            summary=summary,
            discovered_movers=discovered_movers,
            discovered_tickers=discovered_tickers,
        )

    # ---------- section builders ----------

    def _build_mover_reasons(self, movers: List[Quote]) -> Dict[str, str]:
        reasons: Dict[str, str] = {}
        for q in movers:
            articles = self.news.get_stock_news(q.ticker, lookback_days=3, limit=10)
            catalyst = determine_catalyst(q.ticker, self._company_name(q.ticker), articles)
            emoji = {"confirmed": "🟢", "likely": "🟡", "none": "🔴"}[catalyst.confidence.value]
            reasons[q.ticker] = f"{emoji} {catalyst.label}"
        return reasons

    def _build_top_stocks(self, quotes: Dict[str, Quote]) -> List[StockHighlight]:
        top = rank_by_absolute_move(quotes, top_n=3)
        highlights = []
        for q in top:
            articles = self.news.get_stock_news(q.ticker, lookback_days=3, limit=10)
            catalyst = determine_catalyst(q.ticker, self._company_name(q.ticker), articles)
            bullets = [a.headline for a in catalyst.articles[:3]] or ["No specific recent headline found."]
            direction = "gain" if q.percent_change >= 0 else "decline"
            highlights.append(
                StockHighlight(
                    ticker=q.ticker,
                    company=self._company_name(q.ticker),
                    quote=q,
                    catalyst=catalyst,
                    watch_note=f"Watch for follow-through news confirming or reversing today's {direction}.",
                    bullets=bullets,
                )
            )
        return highlights

    def _build_macro_events(self) -> List[MacroEvent]:
        articles = self.news.get_macro_news(limit=15)
        recent = NewsAggregator.within_hours(articles, hours=36) or articles
        events = []
        for a in recent[:5]:
            events.append(
                MacroEvent(
                    headline=a.headline,
                    why_it_matters=a.summary[:220] or "Relevant to broad market direction today.",
                    impact=classify_macro_impact(a),
                    source=a.source,
                    url=a.url,
                    published_at=a.published_at,
                )
            )
        return events

    def _build_tech_stories(self):
        articles = self.news.get_technology_news(limit=30)
        recent = NewsAggregator.within_hours(articles, hours=48) or articles
        return rank_tech_stories(recent, limit=5)

    def _build_ai_developments(self):
        articles = self.news.get_ai_news(limit=20)
        recent = NewsAggregator.within_hours(articles, hours=48) or articles
        return extract_ai_developments(recent, limit=3)

    def _build_watch_candidates(
        self,
        all_quotes: Dict[str, Quote],
        watchlist_quotes: Dict[str, Quote],
        gainers,
        losers,
        discovered_movers,
    ) -> List[WatchCandidate]:
        earnings = self.market.get_upcoming_earnings(days=7)
        earnings_tickers = {e["ticker"] for e in earnings if e.get("ticker")}

        pool_tickers = {q.ticker for q in (gainers + losers + discovered_movers)}
        pool_tickers |= {q.ticker for q in rank_by_absolute_move(watchlist_quotes, top_n=5)}

        candidates = []
        for ticker in pool_tickers:
            q = all_quotes.get(ticker)
            if not q:
                continue
            articles = self.news.get_stock_news(ticker, lookback_days=3, limit=10)
            catalyst = determine_catalyst(ticker, self._company_name(ticker), articles)

            catalyst_strength = {"confirmed": 9.0, "likely": 6.0, "none": 2.0}[catalyst.confidence.value]
            pm_score = price_movement_score(q.percent_change)
            vol_score = volume_score(q.volume, q.avg_volume)
            news_score = news_importance_score(len(catalyst.articles), catalyst.confidence == Confidence.CONFIRMED)
            sector_score = 7.0 if ticker in HOT_SECTOR_TICKERS else 5.0
            upcoming_score = 8.0 if ticker in earnings_tickers else 2.0

            score = compute_watch_score(
                catalyst_strength=catalyst_strength,
                price_movement=pm_score,
                volume_strength=vol_score,
                news_importance=news_score,
                sector_relevance=sector_score,
                upcoming_catalyst=upcoming_score,
                weights=self.config.scoring_weights,
            )

            risk = "Elevated volatility risk" if q.unusual_volume else "Standard market risk"
            if catalyst.confidence == Confidence.NONE:
                risk += "; move currently unexplained, could reverse without warning"

            news_summary = catalyst.label if catalyst.confidence != Confidence.NONE else "No confirmed news catalyst - monitor for updates."

            candidates.append(
                WatchCandidate(
                    ticker=ticker,
                    company=self._company_name(ticker),
                    quote=q,
                    catalyst=catalyst,
                    news_summary=news_summary,
                    risk=risk,
                    score=score,
                )
            )

        return select_capped(
            candidates,
            watchlist=set(self.config.watchlist),
            ticker_of=lambda c: c.ticker,
            score_of=lambda c: c.score.overall,
            limit=5,
            max_discovered=self.config.market_discovery_max_watch_slots,
        )

    def _build_upcoming_catalysts(self) -> List[UpcomingCatalyst]:
        catalysts: List[UpcomingCatalyst] = []

        earnings = self.market.get_upcoming_earnings(days=7)
        by_date: Dict[str, List[str]] = {}
        for e in earnings:
            ticker = e.get("ticker")
            edate = e.get("date")
            if ticker in self.config.watchlist and edate:
                by_date.setdefault(edate, []).append(ticker)
        for edate, tickers in sorted(by_date.items()):
            catalysts.append(
                UpcomingCatalyst(
                    date=edate,
                    event="Earnings report",
                    affected_tickers=tickers,
                    why_it_matters="Earnings can move the stock sharply on results vs. guidance vs. expectations.",
                    is_estimated=False,
                )
            )

        # Jobs report: first Friday of the month - a fixed BLS schedule rule,
        # not fabricated. CPI/PPI/FOMC dates need a dedicated economic
        # calendar API (not included in this free-tier MVP) so they are
        # intentionally omitted rather than guessed.
        today = date.today()
        for offset in range(0, 8):
            d = today + timedelta(days=offset)
            if d.weekday() == 4 and 1 <= d.day <= 7:
                catalysts.append(
                    UpcomingCatalyst(
                        date=d.isoformat(),
                        event="US Jobs Report (Non-Farm Payrolls)",
                        affected_tickers=["SPY", "QQQ"],
                        why_it_matters="Major macro data release that can move the whole market and rate expectations.",
                        is_estimated=False,
                    )
                )
        return catalysts

    def _build_summary(self, macro_events: List[MacroEvent], tech_stories, watch_candidates: List[WatchCandidate]) -> OneMinuteSummary:
        bullish = sum(1 for m in macro_events if m.impact == "bullish")
        bearish = sum(1 for m in macro_events if m.impact == "bearish")
        if bullish > bearish:
            bias = "Positive"
        elif bearish > bullish:
            bias = "Negative"
        else:
            bias = "Mixed"

        biggest_stock = watch_candidates[0].ticker if watch_candidates else "N/A"
        biggest_tech = tech_stories[0].headline if tech_stories else "No major tech story identified today."
        bearish_events = [m for m in macro_events if m.impact == "bearish"]
        biggest_risk = bearish_events[0].headline if bearish_events else (macro_events[0].headline if macro_events else "No major macro risk identified today.")
        most_important_catalyst = watch_candidates[0].catalyst.label if watch_candidates else "No standout catalyst identified today."

        return OneMinuteSummary(
            market_bias=bias,
            biggest_stock=biggest_stock,
            biggest_tech_story=biggest_tech,
            biggest_risk=biggest_risk,
            most_important_catalyst=most_important_catalyst,
            watchlist=[c.ticker for c in watch_candidates[:5]],
        )
