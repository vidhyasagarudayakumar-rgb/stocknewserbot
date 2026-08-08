"""Pure functions for turning a set of quotes into ranked "movers" lists.

Kept separate from provider.py so the ranking/filtering logic can be unit
tested without any network access or live API credentials.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

from app.models import Quote

MIN_SIGNIFICANT_MOVE_PERCENT = 1.0  # filters out noise-level moves


def compute_movers(
    quotes: Dict[str, Quote],
    top_n: int = 5,
    min_move_percent: float = MIN_SIGNIFICANT_MOVE_PERCENT,
) -> Tuple[List[Quote], List[Quote]]:
    """Rank the given quotes into top gainers / top losers.

    Movers are computed from the caller-supplied ticker universe (the
    configured WATCHLIST), not a whole-market screener - free-tier market
    data APIs generally don't expose one. This is documented in the README.
    """
    significant = [q for q in quotes.values() if abs(q.percent_change) >= min_move_percent]
    ranked = sorted(significant, key=lambda q: q.percent_change, reverse=True)
    gainers = [q for q in ranked if q.percent_change > 0][:top_n]
    losers = sorted([q for q in ranked if q.percent_change < 0], key=lambda q: q.percent_change)[:top_n]
    return gainers, losers


def rank_by_absolute_move(quotes: Dict[str, Quote], top_n: int = 3) -> List[Quote]:
    """Return the tickers with the largest absolute % move, regardless of sign.

    Used to pick candidates for the "Top Stocks to Watch" section.
    """
    ranked = sorted(quotes.values(), key=lambda q: abs(q.percent_change), reverse=True)
    return ranked[:top_n]
