from app.config import ScoringWeights
from app.market.scoring import compute_watch_score, price_movement_score, volume_score


def test_compute_watch_score_weighted_average():
    weights = ScoringWeights(
        catalyst_strength=0.30, price_movement=0.15, volume_strength=0.15,
        news_importance=0.20, sector_relevance=0.10, upcoming_catalyst=0.10,
    )
    result = compute_watch_score(
        catalyst_strength=10, price_movement=10, volume_strength=10,
        news_importance=10, sector_relevance=10, upcoming_catalyst=10,
        weights=weights,
    )
    assert result.overall == 10.0


def test_compute_watch_score_clamps_out_of_range_inputs():
    weights = ScoringWeights(0.3, 0.15, 0.15, 0.2, 0.1, 0.1)
    result = compute_watch_score(
        catalyst_strength=99, price_movement=-5, volume_strength=5,
        news_importance=5, sector_relevance=5, upcoming_catalyst=5,
        weights=weights,
    )
    assert result.catalyst_strength == 10.0
    assert result.price_movement == 0.0


def test_price_movement_score_scales_with_move_size():
    assert price_movement_score(0) == 0
    assert price_movement_score(5) == 5
    assert price_movement_score(20) == 10  # clamped at 10


def test_volume_score_neutral_when_unknown():
    assert volume_score(None, None) == 3.0


def test_volume_score_high_for_unusual_volume():
    score = volume_score(volume=3_000_000, avg_volume=1_000_000)
    assert score == 10.0
