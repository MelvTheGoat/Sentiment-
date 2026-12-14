"""Save documents from any source into the database."""

import logging
from collections.abc import Iterable
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from earnings_sentiment.db.models import Company, Document, Event
from earnings_sentiment.market_time import classify_session
from earnings_sentiment.sources.base import DocumentRecord

log = logging.getLogger(__name__)

# A new document joins an existing event of the same company if it came out
# within this many days. Example: a call transcript joins its press release.
EVENT_MATCH_WINDOW = timedelta(days=2)


def known_external_ids(session: Session, source: str) -> set[str]:
    rows = session.scalars(select(Document.external_id).where(Document.source == source))
    return set(rows)


def _find_event(session: Session, record: DocumentRecord, company: Company | None) -> Event | None:
    query = select(Event).where(
        Event.kind == record.event_kind,
        Event.event_time >= record.published_at - EVENT_MATCH_WINDOW,
        Event.event_time <= record.published_at + EVENT_MATCH_WINDOW,
    )
    if company is None:
        query = query.where(Event.company_id.is_(None))
    else:
        query = query.where(Event.company_id == company.id)
    return session.scalars(query.order_by(Event.event_time)).first()


def _get_or_create_event(
    session: Session, record: DocumentRecord, company: Company | None
) -> Event:
    event = _find_event(session, record, company)
    if event is None:
        event = Event(
            company=company,
            kind=record.event_kind,
            event_time=record.published_at,
            session=classify_session(record.published_at),
            title=record.title,
        )
        session.add(event)
        session.flush()
    elif record.published_at < event.event_time:
        # The event starts when its first document became public.
        event.event_time = record.published_at
        event.session = classify_session(record.published_at)
    return event


def store_documents(session: Session, records: Iterable[DocumentRecord]) -> int:
    """Save new documents. Skip ones already stored. Return how many were added."""
    companies = {c.ticker: c for c in session.scalars(select(Company))}
    added = 0
    for record in records:
        exists = session.scalar(
            select(Document.id).where(
                Document.source == record.source, Document.external_id == record.external_id
            )
        )
        if exists:
            continue
        company = None
        if record.ticker is not None:
            company = companies.get(record.ticker)
            if company is None:
                log.warning("Skipping %s: unknown ticker %s", record.external_id, record.ticker)
                continue
        event = _get_or_create_event(session, record, company)
        session.add(
            Document(
                event=event,
                source=record.source,
                external_id=record.external_id,
                doc_type=record.doc_type,
                url=record.url,
                title=record.title,
                published_at=record.published_at,
                text=record.text,
            )
        )
        session.commit()
        added += 1
    return added
