"""Daily stock prices from Yahoo Finance (through the yfinance package).

Prices are adjusted for splits and dividends. Adjusted prices for old days
change every time a company pays a dividend or splits its stock, so we
download the whole history again on each refresh (one batched request) and
replace the stored rows. That keeps every stored price on the same basis.
"""

import logging
from collections.abc import Callable, Sequence
from datetime import date, timedelta

import pandas as pd
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from earnings_sentiment.db.models import Price

log = logging.getLogger(__name__)

Downloader = Callable[[list[str], date, date], pd.DataFrame]
COLUMNS = ["Open", "High", "Low", "Close", "Volume"]


def yahoo_download(tickers: list[str], start: date, end: date) -> pd.DataFrame:
    """Download daily prices. Returns columns (ticker, field) like yfinance's group_by="ticker"."""
    import yfinance as yf

    frame = yf.download(
        tickers,
        start=start.isoformat(),
        end=(end + timedelta(days=1)).isoformat(),
        auto_adjust=True,
        group_by="ticker",
        progress=False,
        threads=True,
    )
    if frame is None or frame.empty:
        return pd.DataFrame()
    return frame


def frame_to_rows(frame: pd.DataFrame, tickers: Sequence[str]) -> list[dict]:
    """Turn the downloaded table into one dict per (ticker, day). Skip empty days."""
    rows: list[dict] = []
    if frame.empty:
        return rows
    for ticker in tickers:
        if isinstance(frame.columns, pd.MultiIndex):
            if ticker not in frame.columns.get_level_values(0):
                log.warning("No prices returned for %s", ticker)
                continue
            data = frame[ticker]
        else:
            data = frame
        data = data[COLUMNS].dropna(subset=["Open", "Close"])
        for day, values in data.iterrows():
            rows.append(
                {
                    "ticker": ticker,
                    "date": pd.Timestamp(day).date(),
                    "open": float(values["Open"]),
                    "high": float(values["High"]),
                    "low": float(values["Low"]),
                    "close": float(values["Close"]),
                    "volume": None if pd.isna(values["Volume"]) else float(values["Volume"]),
                }
            )
    return rows


def refresh_prices(
    session: Session,
    tickers: Sequence[str],
    start: date,
    end: date | None = None,
    downloader: Downloader = yahoo_download,
) -> int:
    """Download prices for all tickers and replace what is stored. Return rows saved."""
    end = end or date.today()
    tickers = sorted(set(tickers))
    rows = frame_to_rows(downloader(list(tickers), start, end), tickers)
    if not rows:
        log.warning("No price rows downloaded")
        return 0
    got = sorted({row["ticker"] for row in rows})
    session.execute(delete(Price).where(Price.ticker.in_(got), Price.date >= start))
    session.execute(Price.__table__.insert(), rows)
    session.commit()
    return len(rows)


def trading_days(session: Session, benchmark: str = "SPY") -> list[date]:
    """All days the market was open, taken from the benchmark's price history."""
    return list(
        session.scalars(select(Price.date).where(Price.ticker == benchmark).order_by(Price.date))
    )


def last_price_date(session: Session, ticker: str) -> date | None:
    return session.scalar(select(func.max(Price.date)).where(Price.ticker == ticker))


def load_prices(session: Session, tickers: Sequence[str] | None = None) -> pd.DataFrame:
    """All stored prices as a table indexed by (ticker, date)."""
    query = select(Price.ticker, Price.date, Price.open, Price.close)
    if tickers is not None:
        query = query.where(Price.ticker.in_(list(tickers)))
    frame = pd.DataFrame(session.execute(query).all(), columns=["ticker", "date", "open", "close"])
    return frame.set_index(["ticker", "date"]).sort_index()
