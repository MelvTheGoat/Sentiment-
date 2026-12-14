from datetime import UTC, datetime, timedelta

from earnings_sentiment.signals import MIN_HISTORY, compute_signals, side_for

T0 = datetime(2024, 1, 1, tzinfo=UTC)


def test_side_needs_history():
    assert side_for(0.99, MIN_HISTORY - 1) == "neutral"
    assert side_for(0.99, MIN_HISTORY) == "long"
    assert side_for(0.1, MIN_HISTORY) == "short"
    assert side_for(0.5, MIN_HISTORY) == "neutral"


def test_percentile_uses_only_earlier_scores():
    count = MIN_HISTORY + 1
    history = [(T0 + timedelta(days=i), i, float(i)) for i in range(count)]
    signals = compute_signals(history)
    assert signals[0].history_size == 0
    assert signals[-1].history_size == MIN_HISTORY
    # The highest value so far is at the very top of its own history.
    assert signals[-1].percentile == 1.0
    assert signals[-1].side == "long"


def test_same_time_scores_do_not_see_each_other():
    history = [(T0, 1, 1.0), (T0, 2, 2.0), (T0 + timedelta(days=1), 3, 3.0)]
    signals = compute_signals(history)
    assert signals[1].history_size == 0
    assert signals[2].history_size == 2


def test_adding_a_future_score_does_not_change_past_signals():
    history = [(T0 + timedelta(days=i), i, float(i % 7)) for i in range(80)]
    before = compute_signals(history)
    after = compute_signals(history + [(T0 + timedelta(days=200), 999, 100.0)])
    assert after[:80] == before
