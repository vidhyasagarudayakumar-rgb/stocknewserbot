"""Selection logic for the final "Stocks Worth Watching" shortlist.

Discovered (non-WATCHLIST) candidates tend to out-score WATCHLIST names on
pure watch_score, because a surprise mid/small-cap spiking 20-30% in a day
scores far higher on price_movement than a mega-cap's typical 1-3% move.
Left unchecked, that would push familiar tracked names (NVDA, TSLA, ...)
out of the shortlist entirely on any day with a big outside mover.

select_capped() reserves at most `max_discovered` of the `limit` slots for
non-watchlist candidates, so discoveries still surface without crowding out
the stocks you deliberately chose to track. If there aren't enough
watchlist candidates to fill the remaining slots, it backfills from
whatever's left (including extra discovered candidates) rather than
returning a short list.
"""
from __future__ import annotations

from typing import List, Sequence, Set, TypeVar

T = TypeVar("T")


def select_capped(
    candidates: Sequence[T],
    watchlist: Set[str],
    ticker_of,
    score_of,
    limit: int = 5,
    max_discovered: int = 2,
) -> List[T]:
    ranked = sorted(candidates, key=score_of, reverse=True)

    selected: List[T] = []
    leftover: List[T] = []
    discovered_count = 0

    for c in ranked:
        if len(selected) >= limit:
            leftover.append(c)
            continue
        is_discovered = ticker_of(c) not in watchlist
        if is_discovered and discovered_count >= max_discovered:
            leftover.append(c)
            continue
        selected.append(c)
        if is_discovered:
            discovered_count += 1

    for c in leftover:
        if len(selected) >= limit:
            break
        selected.append(c)

    return selected
