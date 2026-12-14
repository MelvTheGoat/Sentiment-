"""Event study: how did the stock move after each release, compared with the market?

An "abnormal return" is the stock's return minus the market's return (SPY)
over the same window. It removes moves that hit every stock at once, so
what is left is closer to the reaction to the company's own news.

Two kinds of windows:
- tradable: starts at the first opening price after the news (see
  market_time.first_tradable_day). This is what a real strategy could earn.
- reaction: starts at the last close before the news. Not tradable, because
  the overnight jump happens before you can act. It shows how much of the
  move happens right away.
"""

from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, datetime, time

import pandas as pd

from earnings_sentiment.market_time import NEW_YORK, first_tradable_day

HORIZONS = (1, 3, 5)
CLOSE_TIME = time(16, 0)


@dataclass(frozen=True)
class WindowReturn:
    kind: str  # "tradable" or "reaction"
    horizon_days: int
    entry_date: date
    entry_at: str  # "open" or "close"
    exit_date: date
    stock_return: float
    market_return: float

    @property
    def abnormal_return(self) -> float:
        return self.stock_return - self.market_return


class PriceBook:
    """Fast lookups of open and close prices by (ticker, day)."""

    def __init__(self, prices: pd.DataFrame, trading_days: list[date]) -> None:
        # prices: index (ticker, date), columns open, close
        self._open = prices["open"].to_dict()
        self._close = prices["close"].to_dict()
        self.days = trading_days
        self.day_index = {day: i for i, day in enumerate(trading_days)}

    def price(self, ticker: str, day: date, at: str) -> float | None:
        table = self._open if at == "open" else self._close
        value = table.get((ticker, day))
        if value is None or pd.isna(value) or value <= 0:
            return None
        return float(value)

    def window_return(self, ticker: str, start: date, start_at: str, end: date) -> float | None:
        first = self.price(ticker, start, start_at)
        last = self.price(ticker, end, "close")
        if first is None or last is None:
            return None
        return last / first - 1.0


def last_close_before(moment: datetime, trading_days: list[date]) -> date | None:
    """The last trading day whose 16:00 close came at or before `moment`."""
    local = moment.astimezone(NEW_YORK)
    index = bisect_right(trading_days, local.date())
    while index > 0:
        day = trading_days[index - 1]
        if datetime.combine(day, CLOSE_TIME, tzinfo=NEW_YORK) <= moment:
            return day
        index -= 1
    return None


def event_windows(
    book: PriceBook,
    ticker: str,
    available_at: datetime,
    benchmark: str = "SPY",
    horizons: tuple[int, ...] = HORIZONS,
) -> list[WindowReturn]:
    """Every window we can measure for one event. Windows that end in the future are skipped.

    available_at is when the text became public. For a stock-level event the
    market return is the benchmark's. For a market-level event (ticker ==
    benchmark) the market return is set to 0, so the abnormal return is the
    market's own move.
    """
    days = book.days
    entry = first_tradable_day(available_at, days)
    before = last_close_before(available_at, days)
    if entry is None:
        return []
    entry_index = book.day_index[entry]
    out = []
    for horizon in horizons:
        exit_index = entry_index + horizon - 1
        if exit_index >= len(days):
            continue
        exit_day = days[exit_index]
        windows = [("tradable", entry, "open")]
        if before is not None:
            windows.append(("reaction", before, "close"))
        for kind, start, start_at in windows:
            stock = book.window_return(ticker, start, start_at, exit_day)
            if stock is None:
                continue
            if ticker == benchmark:
                market = 0.0
            else:
                market_value = book.window_return(benchmark, start, start_at, exit_day)
                if market_value is None:
                    continue
                market = market_value
            out.append(WindowReturn(kind, horizon, start, start_at, exit_day, stock, market))
    return out
