from app.market.movers import compute_movers, rank_by_absolute_move
from app.models import Quote


def make_quote(ticker, pct):
    return Quote(ticker=ticker, price=100, change=pct, percent_change=pct, prev_close=100, open=100, high=100, low=100)


def test_compute_movers_ranks_gainers_and_losers():
    quotes = {
        "A": make_quote("A", 5.0),
        "B": make_quote("B", -3.0),
        "C": make_quote("C", 0.2),  # below significance threshold
        "D": make_quote("D", -8.0),
    }
    gainers, losers = compute_movers(quotes, top_n=5)
    assert [q.ticker for q in gainers] == ["A"]
    assert [q.ticker for q in losers] == ["D", "B"]


def test_compute_movers_respects_top_n():
    quotes = {t: make_quote(t, i + 1.0) for i, t in enumerate(["A", "B", "C", "D"])}
    gainers, _ = compute_movers(quotes, top_n=2)
    assert len(gainers) == 2
    assert gainers[0].ticker == "D"  # largest % change first


def test_rank_by_absolute_move_ignores_sign():
    quotes = {
        "A": make_quote("A", 1.0),
        "B": make_quote("B", -9.0),
        "C": make_quote("C", 4.0),
    }
    top = rank_by_absolute_move(quotes, top_n=2)
    assert [q.ticker for q in top] == ["B", "C"]
