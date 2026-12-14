"""Steps that tie sources, storage and prices together.

The CLI and the daily worker both call these functions.
"""

import logging
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from earnings_sentiment.config import Settings
from earnings_sentiment.db.models import Company
from earnings_sentiment.http import HttpClient
from earnings_sentiment.ingest import known_external_ids, store_documents
from earnings_sentiment.prices import refresh_prices
from earnings_sentiment.sources import CompanyRef, get_source
from earnings_sentiment.universe import FORMER_CIKS, MARKET_BENCHMARK, sync_companies

log = logging.getLogger(__name__)

# Download prices from a little before the first event, so returns can be
# measured from the close before the first release.
PRICE_LEAD_DAYS = 30


def sec_client(settings: Settings) -> HttpClient:
    return HttpClient(
        user_agent=settings.sec_user_agent,
        cache_dir=settings.cache_dir,
        requests_per_second=settings.sec_max_requests_per_second,
    )


def company_refs(session: Session, tickers: list[str] | None = None) -> list[CompanyRef]:
    query = select(Company).order_by(Company.ticker)
    if tickers:
        query = query.where(Company.ticker.in_(tickers))
    return [
        CompanyRef(
            ticker=c.ticker, cik=c.cik, name=c.name, former_ciks=FORMER_CIKS.get(c.ticker, ())
        )
        for c in session.scalars(query)
    ]


def ensure_companies(session: Session, settings: Settings) -> int:
    client = sec_client(settings)
    try:
        return sync_companies(session, client)
    finally:
        client.close()


def collect_documents(
    session: Session,
    settings: Settings,
    source_name: str,
    start: date,
    end: date | None = None,
    tickers: list[str] | None = None,
) -> int:
    """Fetch new documents from one source and save them. Return how many were added."""
    source = get_source(source_name, settings)
    try:
        records = source.fetch(
            company_refs(session, tickers), start, end, known_external_ids(session, source.name)
        )
        added = store_documents(session, records)
    finally:
        source.close()
    log.info("%s: added %d documents", source_name, added)
    return added


def collect_prices(session: Session, start: date, end: date | None = None) -> int:
    tickers = [*session.scalars(select(Company.ticker)), MARKET_BENCHMARK]
    lead_start = date.fromordinal(start.toordinal() - PRICE_LEAD_DAYS)
    count = refresh_prices(session, tickers, lead_start, end)
    log.info("Saved %d price rows for %d tickers", count, len(tickers))
    return count
