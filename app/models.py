"""Shared data models used across the market, news, reports and storage layers."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import List, Optional


class Confidence(str, Enum):
    CONFIRMED = "confirmed"   # 🟢 primary-source confirmed catalyst
    LIKELY = "likely"         # 🟡 plausible but not independently confirmed
    NONE = "none"             # 🔴 no credible catalyst found


class ClaimType(str, Enum):
    NEWS = "news"             # a reported fact
    ANALYSIS = "analysis"     # our interpretation of facts
    SPECULATION = "speculation"  # explicitly uncertain / forward-looking


@dataclass
class Quote:
    ticker: str
    price: float
    change: float
    percent_change: float
    prev_close: float
    open: float
    high: float
    low: float
    volume: Optional[float] = None
    avg_volume: Optional[float] = None

    @property
    def unusual_volume(self) -> bool:
        if not self.volume or not self.avg_volume or self.avg_volume <= 0:
            return False
        return self.volume >= 1.5 * self.avg_volume


@dataclass
class NewsArticle:
    headline: str
    summary: str
    url: str
    source: str
    published_at: datetime
    tickers: List[str] = field(default_factory=list)
    provider: str = ""

    def norm_title(self) -> str:
        return " ".join(self.headline.lower().split())


@dataclass
class Catalyst:
    confidence: Confidence
    description: str
    articles: List[NewsArticle] = field(default_factory=list)

    @property
    def label(self) -> str:
        if self.confidence == Confidence.NONE:
            return "No clear catalyst identified."
        return self.description


@dataclass
class StockHighlight:
    ticker: str
    company: str
    quote: Quote
    catalyst: Catalyst
    watch_note: str
    bullets: List[str] = field(default_factory=list)


@dataclass
class ScoreBreakdown:
    catalyst_strength: float
    price_movement: float
    volume_strength: float
    news_importance: float
    sector_relevance: float
    upcoming_catalyst: float
    overall: float


@dataclass
class WatchCandidate:
    ticker: str
    company: str
    quote: Quote
    catalyst: Catalyst
    news_summary: str
    risk: str
    score: ScoreBreakdown


@dataclass
class MacroEvent:
    headline: str
    why_it_matters: str
    impact: str  # "bullish" | "bearish" | "mixed"
    source: str
    url: str
    published_at: datetime


@dataclass
class TechStory:
    headline: str
    what_happened: str
    why_it_matters: str
    companies: List[str]
    stock_relevance: str
    source: str
    url: str
    published_at: datetime
    category: str = "General"


@dataclass
class AIDevelopment:
    headline: str
    what_happened: str
    who_is_involved: str
    why_it_matters: str
    beneficiaries: List[str]
    at_risk: List[str]
    source: str
    url: str
    published_at: datetime


@dataclass
class UpcomingCatalyst:
    date: str
    event: str
    affected_tickers: List[str]
    why_it_matters: str
    is_estimated: bool = False


@dataclass
class OneMinuteSummary:
    market_bias: str
    biggest_stock: str
    biggest_tech_story: str
    biggest_risk: str
    most_important_catalyst: str
    watchlist: List[str]


@dataclass
class ReportData:
    report_date: str
    generated_at: datetime
    top_stocks: List[StockHighlight]
    gainers: List[Quote]
    losers: List[Quote]
    mover_reasons: dict
    macro_events: List[MacroEvent]
    tech_stories: List[TechStory]
    ai_developments: List[AIDevelopment]
    watch_candidates: List[WatchCandidate]
    upcoming_catalysts: List[UpcomingCatalyst]
    summary: OneMinuteSummary
    discovered_tickers: List[str] = field(default_factory=list)
    discovered_movers: List[Quote] = field(default_factory=list)
