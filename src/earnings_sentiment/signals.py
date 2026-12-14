"""Turn scores into trading signals using only past scores.

A score on its own means little. What matters is how it compares with
earlier scores: a tone of 0.4 might be high for one scorer and low for
another. So each new score gets a percentile against all scores that were
public before it, and the top and bottom 20% become long and short signals.
"""

from bisect import bisect_right, insort
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from earnings_sentiment.db.models import Document, Event, Score

TOP = 0.8
BOTTOM = 0.2
MIN_HISTORY = 100


@dataclass(frozen=True)
class SignalValue:
    event_id: int
    published_at: datetime
    value: float
    percentile: float
    side: str
    history_size: int


def side_for(percentile: float, history_size: int) -> str:
    if history_size < MIN_HISTORY:
        return "neutral"
    if percentile >= TOP:
        return "long"
    if percentile <= BOTTOM:
        return "short"
    return "neutral"


def feature_history(
    session: Session, scorer: str, feature: str, doc_type: str = "earnings_release"
) -> list[tuple[datetime, int, float]]:
    """(published_at, event_id, value) for every scored document, oldest first."""
    column = getattr(Score, feature)
    rows = session.execute(
        select(Document.published_at, Event.id, column)
        .join(Document, Score.document_id == Document.id)
        .join(Event, Document.event_id == Event.id)
        .where(Score.scorer == scorer, Document.doc_type == doc_type, column.is_not(None))
        .order_by(Document.published_at)
    ).all()
    return [(r[0], r[1], float(r[2])) for r in rows]


def compute_signals(history: list[tuple[datetime, int, float]]) -> list[SignalValue]:
    """Percentile and side for every row, each using only strictly earlier rows."""
    seen: list[float] = []
    pending: list[float] = []
    pending_time: datetime | None = None
    out = []
    for published_at, event_id, value in history:
        if pending_time is not None and pending_time < published_at:
            for v in pending:
                insort(seen, v)
            pending = []
        percentile = bisect_right(seen, value) / len(seen) if seen else 0.5
        out.append(
            SignalValue(
                event_id,
                published_at,
                value,
                percentile,
                side_for(percentile, len(seen)),
                len(seen),
            )
        )
        pending.append(value)
        pending_time = published_at
    return out
