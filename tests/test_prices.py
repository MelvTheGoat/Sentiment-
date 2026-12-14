from datetime import date

import pandas as pd
from sqlalchemy import func, select

from earnings_sentiment.db.models import Price
from earnings_sentiment.prices import frame_to_rows, load_prices, refresh_prices, trading_days


def fake_frame(tickers, closes):
    days = pd.to_datetime(["2024-08-01", "2024-08-02"])
    parts = {}
    for ticker, (c1, c2) in zip(tickers, closes, strict=True):
        parts[ticker] = pd.DataFrame(
            {
                "Open": [c1, c2],
                "High": [c1, c2],
                "Low": [c1, c2],
                "Close": [c1, c2],
                "Volume": [1, 2],
            },
            index=days,
        )
    return pd.concat(parts, axis=1)


def test_frame_to_rows_reads_multi_ticker_table():
    rows = frame_to_rows(fake_frame(["SPY", "AAPL"], [(1, 2), (3, 4)]), ["SPY", "AAPL"])
    assert len(rows) == 4
    assert rows[0] == {
        "ticker": "SPY",
        "date": date(2024, 8, 1),
        "open": 1.0,
        "high": 1.0,
        "low": 1.0,
        "close": 1.0,
        "volume": 1.0,
    }


def test_rows_with_missing_prices_are_dropped():
    frame = fake_frame(["SPY"], [(1, float("nan"))])
    assert len(frame_to_rows(frame, ["SPY"])) == 1


def test_refresh_replaces_old_rows(session):
    refresh_prices(
        session, ["SPY"], date(2024, 1, 1), downloader=lambda *a: fake_frame(["SPY"], [(1, 2)])
    )
    refresh_prices(
        session, ["SPY"], date(2024, 1, 1), downloader=lambda *a: fake_frame(["SPY"], [(5, 6)])
    )
    assert session.scalar(select(func.count()).select_from(Price)) == 2
    assert trading_days(session) == [date(2024, 8, 1), date(2024, 8, 2)]
    assert load_prices(session).loc[("SPY", date(2024, 8, 1)), "close"] == 5.0
