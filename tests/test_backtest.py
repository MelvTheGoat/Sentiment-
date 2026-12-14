from datetime import UTC, date, datetime, timedelta

import pandas as pd
import pytest

from earnings_sentiment.evaluation.backtest import holding_path, run_backtest, signal_sides
from earnings_sentiment.evaluation.event_study import PriceBook
from earnings_sentiment.market_time import NEW_YORK

DAYS = [date(2024, 8, 1), date(2024, 8, 2), date(2024, 8, 5)]


def make_book():
    rows = []
    for ticker, series in (
        ("AAPL", [(100, 100), (110, 121), (121, 133.1)]),
        ("SPY", [(500, 500), (500, 500), (500, 500)]),
    ):
        for day, (o, c) in zip(DAYS, series, strict=True):
            rows.append({"ticker": ticker, "date": day, "open": o, "close": c})
    return PriceBook(pd.DataFrame(rows).set_index(["ticker", "date"]), DAYS)


def test_holding_path_starts_at_next_open():
    path = holding_path(make_book(), "AAPL", datetime(2024, 8, 1, 16, 30, tzinfo=NEW_YORK), 2)
    assert [d for d, _ in path] == [date(2024, 8, 2), date(2024, 8, 5)]
    assert path[0][1] == pytest.approx(121 / 110 - 1)  # open to close, not the overnight jump
    assert path[1][1] == pytest.approx(0.1)


def test_holding_path_empty_when_window_not_finished():
    assert holding_path(make_book(), "AAPL", datetime(2024, 8, 2, 16, 30, tzinfo=NEW_YORK), 2) == []


def events_frame(values, start=datetime(2024, 1, 1, tzinfo=UTC)):
    return pd.DataFrame(
        {
            "event_id": range(len(values)),
            "available_at": [start + timedelta(days=i) for i in range(len(values))],
            "score": values,
        }
    )


def test_sides_need_enough_history():
    sides = signal_sides(events_frame([1.0, 2.0, 3.0]), "score", min_history=5)
    assert (sides == 0).all()


def test_sides_use_only_past_scores():
    values = list(range(10)) + [100.0, -100.0, 5.0]
    sides = signal_sides(events_frame(values), "score", quantile=0.2, min_history=10)
    assert sides[10] == 1
    assert sides[11] == -1
    assert sides[12] == 0


def test_future_scores_do_not_change_past_decisions():
    base = list(range(12))
    first = signal_sides(events_frame(base + [0.0]), "score", min_history=10)
    second = signal_sides(events_frame(base + [1000.0]), "score", min_history=10)
    pd.testing.assert_series_equal(first.iloc[:12], second.iloc[:12])


def test_events_at_the_same_moment_do_not_see_each_other():
    frame = events_frame([float(i) for i in range(10)])
    same_time = frame["available_at"].iloc[-1] + timedelta(days=1)
    extra = pd.DataFrame(
        {"event_id": [10, 11], "available_at": [same_time, same_time], "score": [50.0, 60.0]}
    )
    sides = signal_sides(pd.concat([frame, extra]), "score", min_history=10)
    # Event 11 must not count event 10 (same moment) as history.
    assert sides[10] == 1 and sides[11] == 1


def test_backtest_charges_costs_on_entry_and_exit():
    paths = {1: [(date(2024, 8, 2), 0.01), (date(2024, 8, 5), 0.0)]}
    result = run_backtest(paths, pd.Series({1: 1}), cost_bps=10)
    assert result.n_trades == 1
    assert result.avg_trade_return == pytest.approx(0.01 - 0.002)
    assert result.daily_returns.iloc[0] == pytest.approx(0.009)


def test_short_side_flips_returns():
    paths = {1: [(date(2024, 8, 2), -0.02)]}
    result = run_backtest(paths, pd.Series({1: -1}), cost_bps=0)
    assert result.avg_trade_return == pytest.approx(0.02)
    assert result.hit_rate == 1.0


def test_no_trades_gives_empty_result():
    result = run_backtest({}, pd.Series({1: 0}), cost_bps=10)
    assert result.n_trades == 0


def test_days_without_positions_count_as_cash():
    paths = {1: [(date(2024, 8, 2), 0.01)], 2: [(date(2024, 8, 6), 0.01)]}
    calendar = [date(2024, 8, 1), date(2024, 8, 2), date(2024, 8, 5), date(2024, 8, 6)]
    result = run_backtest(paths, pd.Series({1: 1, 2: 1}), cost_bps=0, calendar=calendar)
    assert list(result.daily_returns.index) == calendar[1:]
    assert result.daily_returns[date(2024, 8, 5)] == 0.0
