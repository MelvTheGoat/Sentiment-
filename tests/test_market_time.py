from datetime import UTC, date, datetime

import pytest

from earnings_sentiment.market_time import NEW_YORK, classify_session, first_tradable_day

# Thu 1 Aug, Fri 2 Aug, Mon 5 Aug 2024
DAYS = [date(2024, 8, 1), date(2024, 8, 2), date(2024, 8, 5)]


def ny(*args):
    return datetime(*args, tzinfo=NEW_YORK)


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (ny(2024, 8, 1, 7, 0), "pre_market"),
        (ny(2024, 8, 1, 9, 29, 59), "pre_market"),
        (ny(2024, 8, 1, 9, 30), "market_hours"),
        (ny(2024, 8, 1, 15, 59), "market_hours"),
        (ny(2024, 8, 1, 16, 0), "after_close"),
        (ny(2024, 8, 3, 12, 0), "non_trading_day"),
    ],
)
def test_classify_session(moment, expected):
    assert classify_session(moment) == expected


def test_classify_uses_new_york_time_not_utc():
    # 20:30 UTC in August is 16:30 in New York: after the close.
    assert classify_session(datetime(2024, 8, 1, 20, 30, tzinfo=UTC)) == "after_close"


def test_pre_market_release_trades_same_day_open():
    assert first_tradable_day(ny(2024, 8, 1, 7, 0), DAYS) == date(2024, 8, 1)


def test_after_close_release_trades_next_day_open():
    assert first_tradable_day(ny(2024, 8, 1, 16, 30), DAYS) == date(2024, 8, 2)


def test_release_during_market_hours_waits_for_next_open():
    assert first_tradable_day(ny(2024, 8, 1, 11, 0), DAYS) == date(2024, 8, 2)


def test_release_exactly_at_open_waits_for_next_open():
    # You cannot buy at the open price if the news comes out at that same second.
    assert first_tradable_day(ny(2024, 8, 1, 9, 30), DAYS) == date(2024, 8, 2)


def test_friday_after_close_trades_monday():
    assert first_tradable_day(ny(2024, 8, 2, 16, 5), DAYS) == date(2024, 8, 5)


def test_weekend_release_trades_monday():
    assert first_tradable_day(ny(2024, 8, 3, 10, 0), DAYS) == date(2024, 8, 5)


def test_holiday_is_skipped():
    days = [date(2024, 7, 3), date(2024, 7, 5)]  # 4 July is a holiday
    assert first_tradable_day(ny(2024, 7, 4, 8, 0), days) == date(2024, 7, 5)


def test_no_future_day_known_returns_none():
    assert first_tradable_day(ny(2024, 8, 5, 17, 0), DAYS) is None


def test_entry_is_never_before_release():
    # Check every 15 minutes over several days: the open we trade at
    # must always come after the release.
    from datetime import timedelta

    from earnings_sentiment.market_time import open_time

    moment = ny(2024, 7, 31, 0, 0)
    while moment < ny(2024, 8, 5, 9, 0):
        day = first_tradable_day(moment, DAYS)
        if day is not None:
            assert open_time(day) > moment
        moment += timedelta(minutes=15)
