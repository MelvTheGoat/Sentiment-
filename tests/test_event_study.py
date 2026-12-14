"""Tests for returns after events, with a focus on timing (no look-ahead)."""

from datetime import date, datetime

import pandas as pd
import pytest

from earnings_sentiment.evaluation.event_study import PriceBook, event_windows, last_close_before
from earnings_sentiment.market_time import NEW_YORK

DAYS = [date(2024, 7, 31), date(2024, 8, 1), date(2024, 8, 2), date(2024, 8, 5), date(2024, 8, 6)]


def book():
    rows = []
    # Each day: open, close. The stock jumps overnight between 1 Aug close and 2 Aug open.
    stock = [(100, 100), (100, 100), (110, 121), (121, 121), (121, 133.1)]
    spy = [(500, 500), (500, 500), (500, 505), (505, 505), (505, 505)]
    for ticker, series in (("AAPL", stock), ("SPY", spy)):
        for day, (o, c) in zip(DAYS, series, strict=True):
            rows.append({"ticker": ticker, "date": day, "open": o, "close": c})
    prices = pd.DataFrame(rows).set_index(["ticker", "date"])
    return PriceBook(prices, DAYS)


def ny(*args):
    return datetime(*args, tzinfo=NEW_YORK)


def window(windows, kind, horizon):
    return next(w for w in windows if w.kind == kind and w.horizon_days == horizon)


def test_after_close_release_enters_next_open_not_same_close():
    windows = event_windows(book(), "AAPL", ny(2024, 8, 1, 16, 30))
    tradable = window(windows, "tradable", 1)
    assert tradable.entry_date == date(2024, 8, 2)
    assert tradable.entry_at == "open"
    # Bought at the 110 open, not at the 100 close before the news.
    assert tradable.stock_return == pytest.approx(121 / 110 - 1)
    assert tradable.market_return == pytest.approx(505 / 500 - 1)
    assert tradable.abnormal_return == pytest.approx(0.1 - 0.01)


def test_overnight_jump_is_only_in_the_reaction_window():
    windows = event_windows(book(), "AAPL", ny(2024, 8, 1, 16, 30))
    reaction = window(windows, "reaction", 1)
    assert reaction.entry_date == date(2024, 8, 1)
    assert reaction.entry_at == "close"
    assert reaction.stock_return == pytest.approx(0.21)


def test_pre_market_release_enters_same_day_open():
    windows = event_windows(book(), "AAPL", ny(2024, 8, 2, 7, 0))
    assert window(windows, "tradable", 1).entry_date == date(2024, 8, 2)
    # Last close before 7:00 on 2 Aug is 1 Aug.
    assert window(windows, "reaction", 1).entry_date == date(2024, 8, 1)


def test_release_during_trading_hours_uses_previous_close_for_reaction():
    assert last_close_before(ny(2024, 8, 2, 11, 0), DAYS) == date(2024, 8, 1)
    assert last_close_before(ny(2024, 8, 2, 16, 0), DAYS) == date(2024, 8, 2)


def test_multi_day_horizon_counts_trading_days():
    windows = event_windows(book(), "AAPL", ny(2024, 8, 1, 16, 30))
    three = window(windows, "tradable", 3)
    # Enter 2 Aug open, hold 3 trading days: exit 6 Aug close (skips the weekend).
    assert three.exit_date == date(2024, 8, 6)
    assert three.stock_return == pytest.approx(133.1 / 110 - 1)


def test_windows_that_end_in_the_future_are_skipped():
    windows = event_windows(book(), "AAPL", ny(2024, 8, 5, 16, 30))
    assert {w.horizon_days for w in windows} == {1}


def test_no_window_uses_a_price_from_before_the_release():
    """Every tradable entry price must be set after the news is public."""
    from earnings_sentiment.market_time import open_time

    for hour in range(0, 24):
        moment = ny(2024, 8, 1, hour, 15)
        for w in event_windows(book(), "AAPL", moment):
            if w.kind == "tradable":
                assert open_time(w.entry_date) > moment


def test_market_event_uses_benchmark_itself():
    windows = event_windows(book(), "SPY", ny(2024, 8, 1, 14, 0))
    w = window(windows, "tradable", 1)
    assert w.market_return == 0.0
    assert w.abnormal_return == w.stock_return
