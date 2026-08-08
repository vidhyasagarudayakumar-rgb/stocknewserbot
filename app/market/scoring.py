"""Configurable stock "watch score" - how interesting is this stock to
monitor today. This is explicitly NOT a prediction of future returns.
"""
from __future__ import annotations

from app.config import ScoringWeights
from app.models import ScoreBreakdown


def _clamp(value: float, lo: float = 0.0, hi: float = 10.0) -> float:
    return max(lo, min(hi, value))


def compute_watch_score(
    catalyst_strength: float,
    price_movement: float,
    volume_strength: float,
    news_importance: float,
    sector_relevance: float,
    upcoming_catalyst: float,
    weights: ScoringWeights,
) -> ScoreBreakdown:
    """Combine 0-10 sub-scores into a weighted overall watch score (0-10).

    weights should roughly sum to 1.0 (validated by config, not enforced
    here so users can experiment). The result is only "how interesting is
    this to monitor today" - never a buy/sell signal.
    """
    catalyst_strength = _clamp(catalyst_strength)
    price_movement = _clamp(price_movement)
    volume_strength = _clamp(volume_strength)
    news_importance = _clamp(news_importance)
    sector_relevance = _clamp(sector_relevance)
    upcoming_catalyst = _clamp(upcoming_catalyst)

    overall = (
        catalyst_strength * weights.catalyst_strength
        + price_movement * weights.price_movement
        + volume_strength * weights.volume_strength
        + news_importance * weights.news_importance
        + sector_relevance * weights.sector_relevance
        + upcoming_catalyst * weights.upcoming_catalyst
    )

    return ScoreBreakdown(
        catalyst_strength=round(catalyst_strength, 1),
        price_movement=round(price_movement, 1),
        volume_strength=round(volume_strength, 1),
        news_importance=round(news_importance, 1),
        sector_relevance=round(sector_relevance, 1),
        upcoming_catalyst=round(upcoming_catalyst, 1),
        overall=round(_clamp(overall), 1),
    )


def price_movement_score(percent_change: float) -> float:
    """Map an absolute % move to a 0-10 scale. 10%+ move = max score."""
    return _clamp(abs(percent_change) / 10.0 * 10.0)


def volume_score(volume: float | None, avg_volume: float | None) -> float:
    if not volume or not avg_volume or avg_volume <= 0:
        return 3.0  # unknown - neutral-low default, never fabricate confidence
    ratio = volume / avg_volume
    return _clamp((ratio - 0.5) * 5.0)


def news_importance_score(num_articles: int, has_primary_source: bool) -> float:
    score = _clamp(num_articles * 2.0)
    if has_primary_source:
        score = _clamp(score + 2.0)
    return score
