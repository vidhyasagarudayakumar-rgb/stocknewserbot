from dataclasses import dataclass

from app.reports.selection import select_capped


@dataclass
class FakeCandidate:
    ticker: str
    score: float


def _select(candidates, watchlist, limit=5, max_discovered=2):
    return select_capped(
        candidates,
        watchlist=set(watchlist),
        ticker_of=lambda c: c.ticker,
        score_of=lambda c: c.score,
        limit=limit,
        max_discovered=max_discovered,
    )


def test_select_capped_caps_discovered_slots_even_when_they_outscore_watchlist():
    candidates = [
        FakeCandidate("SURPRISE1", 9.9),
        FakeCandidate("SURPRISE2", 9.8),
        FakeCandidate("SURPRISE3", 9.7),
        FakeCandidate("NVDA", 5.0),
        FakeCandidate("TSLA", 4.5),
        FakeCandidate("AMD", 4.0),
    ]
    result = _select(candidates, watchlist={"NVDA", "TSLA", "AMD"}, limit=5, max_discovered=2)
    tickers = [c.ticker for c in result]

    assert len(tickers) == 5
    discovered_in_result = [t for t in tickers if t not in {"NVDA", "TSLA", "AMD"}]
    assert len(discovered_in_result) == 2
    # the two highest-scoring discovered candidates should be the ones kept
    assert set(discovered_in_result) == {"SURPRISE1", "SURPRISE2"}
    # all three watchlist candidates should still make it in
    assert {"NVDA", "TSLA", "AMD"} <= set(tickers)


def test_select_capped_backfills_with_discovered_when_watchlist_is_thin():
    candidates = [
        FakeCandidate("SURPRISE1", 9.0),
        FakeCandidate("SURPRISE2", 8.0),
        FakeCandidate("SURPRISE3", 7.0),
        FakeCandidate("NVDA", 5.0),
    ]
    result = _select(candidates, watchlist={"NVDA", "TSLA", "AMD"}, limit=5, max_discovered=2)
    # Only one watchlist candidate exists; backfill with extra discovered ones
    # rather than returning a short list.
    assert len(result) == 4


def test_select_capped_respects_limit_with_no_discovered_candidates():
    candidates = [FakeCandidate(t, i) for i, t in enumerate(["NVDA", "TSLA", "AMD", "AAPL", "MSFT", "META"])]
    result = _select(candidates, watchlist={"NVDA", "TSLA", "AMD", "AAPL", "MSFT", "META"}, limit=5, max_discovered=2)
    assert len(result) == 5
    assert result[0].ticker == "META"  # highest score first
