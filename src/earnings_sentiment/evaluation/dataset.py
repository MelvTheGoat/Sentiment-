"""Build the tables used for evaluation: one row per scored document."""

import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from earnings_sentiment.db.models import Company, Document, Event, EventReturn, Score
from earnings_sentiment.evaluation.event_study import HORIZONS, PriceBook, event_windows
from earnings_sentiment.market_time import NEW_YORK
from earnings_sentiment.prices import load_prices, trading_days
from earnings_sentiment.universe import MARKET_BENCHMARK

FEATURES = ("tone", "tone_change", "guidance_tone", "uncertainty")


def price_book(session: Session) -> PriceBook:
    return PriceBook(load_prices(session), trading_days(session, MARKET_BENCHMARK))


def target_column(kind: str, horizon: int) -> str:
    return f"{kind}_{horizon}d"


def quarter_label(moment: pd.Timestamp) -> str:
    local = moment.tz_convert(NEW_YORK)
    return f"{local.year}Q{(local.month - 1) // 3 + 1}"


def scored_documents(session: Session, scorer: str, doc_type: str) -> pd.DataFrame:
    rows = session.execute(
        select(
            Event.id.label("event_id"),
            Company.ticker,
            Company.sector,
            Document.published_at.label("available_at"),
            Score.tone,
            Score.tone_change,
            Score.guidance_tone,
            Score.uncertainty,
        )
        .join(Document, Score.document_id == Document.id)
        .join(Event, Document.event_id == Event.id)
        .outerjoin(Company, Event.company_id == Company.id)
        .where(Score.scorer == scorer, Document.doc_type == doc_type)
        .order_by(Document.published_at)
    ).all()
    return pd.DataFrame(rows, columns=[c for c in rows[0]._fields] if rows else None)


def build_dataset(
    session: Session,
    scorer: str,
    doc_type: str = "earnings_release",
    book: PriceBook | None = None,
) -> pd.DataFrame:
    """Scores joined with the abnormal returns that followed.

    Returns are measured from the moment the scored document became public,
    so a score is never matched with a price from before its release.
    Market-level documents (FOMC) are matched with the market's own return.
    """
    frame = scored_documents(session, scorer, doc_type)
    if frame.empty:
        return frame
    book = book or price_book(session)
    frame["ticker"] = frame["ticker"].fillna(MARKET_BENCHMARK)
    frame["available_at"] = pd.to_datetime(frame["available_at"], utc=True)
    frame["period"] = frame["available_at"].map(quarter_label)
    targets: dict[str, list[float | None]] = {
        target_column(kind, h): [] for kind in ("tradable", "reaction") for h in HORIZONS
    }
    for row in frame.itertuples(index=False):
        found = {
            target_column(w.kind, w.horizon_days): w.abnormal_return
            for w in event_windows(book, row.ticker, row.available_at.to_pydatetime())
        }
        for name, values in targets.items():
            values.append(found.get(name))
    for name, values in targets.items():
        frame[name] = pd.to_numeric(pd.Series(values, index=frame.index), errors="coerce")
    return frame


def update_event_returns(session: Session, book: PriceBook | None = None) -> int:
    """Recompute the stored returns for every event. Return how many rows were saved.

    Called by the daily worker, so returns fill in once enough days have passed.
    """
    book = book or price_book(session)
    events = session.execute(
        select(Event.id, Event.event_time, Company.ticker).outerjoin(
            Company, Event.company_id == Company.id
        )
    ).all()
    rows = []
    for event_id, event_time, ticker in events:
        for w in event_windows(book, ticker or MARKET_BENCHMARK, event_time):
            rows.append(
                {
                    "event_id": event_id,
                    "kind": w.kind,
                    "horizon_days": w.horizon_days,
                    "entry_date": w.entry_date,
                    "entry_at": w.entry_at,
                    "exit_date": w.exit_date,
                    "stock_return": w.stock_return,
                    "market_return": w.market_return,
                    "abnormal_return": w.abnormal_return,
                }
            )
    session.execute(delete(EventReturn))
    if rows:
        session.execute(EventReturn.__table__.insert(), rows)
    session.commit()
    return len(rows)
