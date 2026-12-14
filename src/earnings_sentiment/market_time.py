"""US market hours and the "first moment you could trade" rule.

Regular US trading runs 9:30 to 16:00 New York time on trading days.
"""

from bisect import bisect_left
from collections.abc import Sequence
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
MARKET_OPEN = time(9, 30)
MARKET_CLOSE = time(16, 0)


def to_new_york(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        raise ValueError("moment must have a time zone")
    return moment.astimezone(NEW_YORK)


def classify_session(moment: datetime) -> str:
    """Label when a release came out compared with trading hours.

    Holidays are not known here, so they count as normal weekdays. The return
    calculation uses the real trading calendar, so this label is for display only.
    """
    local = to_new_york(moment)
    if local.weekday() >= 5:
        return "non_trading_day"
    if local.time() < MARKET_OPEN:
        return "pre_market"
    if local.time() < MARKET_CLOSE:
        return "market_hours"
    return "after_close"


def open_time(day: date) -> datetime:
    """The exact moment the market opens on `day`."""
    return datetime.combine(day, MARKET_OPEN, tzinfo=NEW_YORK)


def first_tradable_day(moment: datetime, trading_days: Sequence[date]) -> date | None:
    """Return the first trading day whose opening price comes after `moment`.

    This is the strict rule used for every event:
    - released before the open on a trading day -> that day's open
    - released during the day, after the close, or on a holiday -> next trading day's open

    Releases during trading hours wait for the next open too. Daily data
    cannot tell us the price at the exact moment of release, and using the
    same day's close would be wrong on half-days that close at 13:00.

    `trading_days` must be sorted. Returns None if no later trading day is known yet.
    """
    local_day = to_new_york(moment).date()
    index = bisect_left(trading_days, local_day)
    while index < len(trading_days):
        day = trading_days[index]
        if open_time(day) > moment:
            return day
        index += 1
    return None
