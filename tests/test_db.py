from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy.exc import IntegrityError, StatementError

from earnings_sentiment.db.models import Company, Document, Event


def _event(session, when):
    company = Company(ticker="AAPL", name="Apple", cik="0000320193")
    event = Event(company=company, kind="earnings", event_time=when, session="after_close")
    session.add(event)
    session.flush()
    return event


def test_times_come_back_in_utc(session):
    eastern = timezone(timedelta(hours=-4))
    event = _event(session, datetime(2024, 8, 1, 16, 30, tzinfo=eastern))
    session.commit()
    session.expire_all()
    assert event.event_time == datetime(2024, 8, 1, 20, 30, tzinfo=UTC)
    assert event.event_time.tzinfo is not None


def test_naive_times_are_rejected(session):
    with pytest.raises(StatementError):
        _event(session, datetime(2024, 8, 1, 16, 30))


def test_same_document_cannot_be_stored_twice(session):
    event = _event(session, datetime(2024, 8, 1, 20, 30, tzinfo=UTC))
    for _ in range(2):
        session.add(
            Document(
                event=event,
                source="sec_edgar",
                external_id="0000320193-24-000080",
                doc_type="earnings_release",
                published_at=event.event_time,
                text="hello",
            )
        )
    with pytest.raises(IntegrityError):
        session.flush()
