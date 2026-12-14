from datetime import date, datetime

import pandas as pd
import pytest
from sqlalchemy import select

from earnings_sentiment.db.models import Company, Document, Event, EventReturn, Price, Score
from earnings_sentiment.evaluation.dataset import build_dataset, update_event_returns
from earnings_sentiment.market_time import NEW_YORK

DAYS = [date(2024, 8, 1), date(2024, 8, 2), date(2024, 8, 5), date(2024, 8, 6), date(2024, 8, 7)]


@pytest.fixture
def db(session):
    for ticker, base in (("AAPL", 100.0), ("SPY", 500.0)):
        for i, day in enumerate(DAYS):
            price = base * (1 + 0.01 * i) if ticker == "AAPL" else base
            session.add(
                Price(ticker=ticker, date=day, open=price, high=price, low=price, close=price)
            )
    apple = Company(ticker="AAPL", name="Apple", cik="1", sector="Technology")
    when = datetime(2024, 8, 1, 16, 30, tzinfo=NEW_YORK)
    event = Event(company=apple, kind="earnings", event_time=when, session="after_close")
    doc = Document(
        event=event,
        source="t",
        external_id="x",
        doc_type="earnings_release",
        published_at=when,
        text="t",
    )
    session.add(
        Score(
            document=doc,
            scorer="lm",
            tone=0.5,
            positive=0.1,
            negative=0.0,
            uncertainty=0.0,
            n_sentences=1,
        )
    )
    session.commit()
    return session


def test_dataset_has_scores_and_future_returns(db):
    data = build_dataset(db, "lm")
    row = data.iloc[0]
    assert row["ticker"] == "AAPL"
    assert row["period"] == "2024Q3"
    # Enter 2 Aug open (101), exit 2 Aug close (101): open-to-close is flat.
    assert row["tradable_1d"] == pytest.approx(0.0)
    # Hold 3 days: 2 Aug open 101 -> 6 Aug close 103.
    assert row["tradable_3d"] == pytest.approx(103 / 101 - 1)
    # 5-day window ends after the last known price, so it is missing.
    assert pd.isna(row["tradable_5d"])


def test_unknown_scorer_gives_empty_frame(db):
    assert build_dataset(db, "finbert").empty


def test_event_returns_are_stored(db):
    assert update_event_returns(db) > 0
    stored = db.scalars(select(EventReturn).where(EventReturn.kind == "tradable")).all()
    assert {r.horizon_days for r in stored} == {1, 3}
    # Running again replaces rows instead of adding duplicates.
    first = len(db.scalars(select(EventReturn)).all())
    update_event_returns(db)
    assert len(db.scalars(select(EventReturn)).all()) == first
