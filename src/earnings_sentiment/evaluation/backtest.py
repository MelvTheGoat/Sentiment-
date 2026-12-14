"""A simple long-short backtest.

Rules:
- After each release, look at its score. Compare it with all scores seen
  *before* that moment. If it is in the top 20%, buy the stock. If it is in
  the bottom 20%, sell it short. Otherwise do nothing.
- Each position is hedged with the market (SPY), so it earns the abnormal
  return. Hold for a fixed number of trading days.
- Enter at the first open after the release. Pay a trading cost when
  entering and again when exiting.
- Each day, the portfolio return is the average over all open positions.

The Sharpe ratio is the average daily return divided by its volatility,
scaled to a year. It measures return per unit of risk; above 1 is good.
"""

import math
from bisect import insort
from dataclasses import dataclass
from datetime import date, datetime

import numpy as np
import pandas as pd

from earnings_sentiment.evaluation.event_study import PriceBook
from earnings_sentiment.market_time import first_tradable_day
from earnings_sentiment.signals import BOTTOM, MIN_HISTORY

TRADING_DAYS_PER_YEAR = 252


def holding_path(
    book: PriceBook, ticker: str, available_at: datetime, horizon: int, benchmark: str = "SPY"
) -> list[tuple[date, float]]:
    """Daily abnormal returns from entry (first open after the news) to exit.

    Day 1 runs from the open to the close. Later days run close to close.
    Returns an empty list if any price is missing or the window is not over yet.
    """
    days = book.days
    entry = first_tradable_day(available_at, days)
    if entry is None:
        return []
    start = book.day_index[entry]
    if start + horizon - 1 >= len(days):
        return []
    path = []
    for i in range(start, start + horizon):
        day = days[i]
        at, ref_day = ("open", day) if i == start else ("close", days[i - 1])
        stock = book.window_return(ticker, ref_day, at, day)
        market = book.window_return(benchmark, ref_day, at, day)
        if stock is None or market is None:
            return []
        path.append((day, stock - market))
    return path


def signal_sides(
    events: pd.DataFrame, feature: str, quantile: float = BOTTOM, min_history: int = MIN_HISTORY
) -> pd.Series:
    """+1 (long), -1 (short) or 0 for each event, using only earlier scores.

    `events` needs columns event_id, available_at and the feature.
    The cut-offs for "top 20%" and "bottom 20%" come only from events made
    public strictly before the current one, so the rule never sees the future.
    """
    ordered = events.dropna(subset=[feature]).sort_values("available_at")
    history: list[float] = []
    pending: list[tuple[datetime, float]] = []
    sides = {}
    for row in ordered.itertuples(index=False):
        moment = row.available_at
        # Only now add scores that became public strictly earlier.
        while pending and pending[0][0] < moment:
            insort(history, pending.pop(0)[1])
        value = float(getattr(row, feature))
        side = 0
        if len(history) >= min_history:
            low = history[max(0, math.floor(quantile * len(history)) - 1)]
            high = history[min(len(history) - 1, math.ceil((1 - quantile) * len(history)))]
            if value >= high:
                side = 1
            elif value <= low:
                side = -1
        sides[row.event_id] = side
        # Rows are in time order, so appending keeps `pending` sorted.
        pending.append((moment, value))
    return pd.Series(sides, dtype=int)


@dataclass(frozen=True)
class BacktestResult:
    daily_returns: pd.Series
    n_trades: int
    avg_trade_return: float
    hit_rate: float
    total_return: float
    annual_return: float
    annual_volatility: float
    sharpe: float
    max_drawdown: float


def run_backtest(
    paths: dict[int, list[tuple[date, float]]],
    sides: pd.Series,
    cost_bps: float,
    calendar: list[date] | None = None,
) -> BacktestResult:
    """Run the strategy. `calendar` lists every trading day: days with no open
    position count as a 0% return (money sits in cash), which matters for
    volatility and Sharpe."""
    cost = cost_bps / 10_000
    by_day: dict[date, list[float]] = {}
    trade_returns = []
    for event_id, side in sides.items():
        path = paths.get(event_id)
        if side == 0 or not path:
            continue
        total = 0.0
        for i, (day, abnormal) in enumerate(path):
            value = side * abnormal
            if i == 0:
                value -= cost
            if i == len(path) - 1:
                value -= cost
            by_day.setdefault(day, []).append(value)
            total += value
        trade_returns.append(total)
    if not by_day:
        empty = pd.Series(dtype=float)
        nan = float("nan")
        return BacktestResult(empty, 0, nan, nan, 0.0, nan, nan, nan, nan)
    daily = pd.Series({day: float(np.mean(v)) for day, v in by_day.items()}).sort_index()
    if calendar is not None:
        first, last = daily.index[0], daily.index[-1]
        days = [d for d in calendar if first <= d <= last]
        daily = daily.reindex(days, fill_value=0.0)
    return summarize(daily, trade_returns)


def summarize(daily: pd.Series, trade_returns: list[float]) -> BacktestResult:
    growth = (1 + daily).cumprod()
    drawdown = growth / growth.cummax() - 1
    volatility = float(daily.std(ddof=1) * math.sqrt(TRADING_DAYS_PER_YEAR))
    annual = float(daily.mean() * TRADING_DAYS_PER_YEAR)
    return BacktestResult(
        daily_returns=daily,
        n_trades=len(trade_returns),
        avg_trade_return=float(np.mean(trade_returns)),
        hit_rate=float(np.mean([r > 0 for r in trade_returns])),
        total_return=float(growth.iloc[-1] - 1),
        annual_return=annual,
        annual_volatility=volatility,
        sharpe=annual / volatility if volatility > 0 else float("nan"),
        max_drawdown=float(drawdown.min()),
    )
