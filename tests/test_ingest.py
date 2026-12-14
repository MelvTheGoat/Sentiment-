from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from earnings_sentiment.db.models import Company, Document, Event
from earnings_sentiment.ingest import known_external_ids, store_documents
from earnings_sentiment.sources import DocumentRecord, available_sources, get_source

T0 = datetime(2024, 8, 1, 20, 30, tzinfo=UTC)


def record(
    external_id="a1", when=T0, ticker="AAPL", source="sec_edgar", doc_type="earnings_release"
):
    return DocumentRecord(
        source=source,
        external_id=external_id,
        doc_type=doc_type,
        event_kind="earnings",
        published_at=when,
        text="Revenue grew.",
        ticker=ticker,
    )


@pytest.fixture
def db(session):
    session.add(Company(ticker="AAPL", name="Apple", cik="0000320193"))
    session.commit()
    return session


def test_store_creates_event_with_session_label(db):
    assert store_documents(db, [record()]) == 1
    event = db.scalar(select(Event))
    assert event.session == "after_close"
    assert event.event_time == T0


def test_store_skips_documents_already_saved(db):
    store_documents(db, [record()])
    assert store_documents(db, [record()]) == 0
    assert db.scalar(select(func.count(Document.id))) == 1
    assert known_external_ids(db, "sec_edgar") == {"a1"}


def test_transcript_joins_the_existing_event(db):
    store_documents(db, [record()])
    later = record("t1", when=T0 + timedelta(hours=1), source="transcripts", doc_type="transcript")
    store_documents(db, [later])
    assert db.scalar(select(func.count(Event.id))) == 1
    assert db.scalar(select(func.count(Document.id))) == 2


def test_documents_far_apart_make_separate_events(db):
    store_documents(db, [record("a1"), record("a2", when=T0 + timedelta(days=90))])
    assert db.scalar(select(func.count(Event.id))) == 2


def test_unknown_ticker_is_skipped(db):
    assert store_documents(db, [record(ticker="ZZZZ")]) == 0


def test_record_requires_time_zone():
    with pytest.raises(ValueError):
        record(when=datetime(2024, 8, 1, 16, 30))


def test_unknown_source_name_gives_clear_error():
    from earnings_sentiment.config import Settings

    with pytest.raises(KeyError, match="Unknown source"):
        get_source("nope", Settings(_env_file=None))
    assert isinstance(available_sources(), list)
