"""Features built on top of raw scores.

The main one is tone change: this quarter's tone minus the same company's
tone last quarter. Markets react to surprises, so a change in tone may say
more than the level of tone. Each value uses only earlier documents, so it
never peeks into the future.
"""

from collections import defaultdict
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from earnings_sentiment.db.models import Document, Event, Score

# Only compare with a document from the last ~two quarters. Older ones are
# too far apart to count as "last quarter".
MAX_GAP = timedelta(days=200)


def update_tone_changes(session: Session, scorer: str) -> int:
    """Recompute tone_change for every score from one scorer. Return how many were set."""
    rows = session.execute(
        select(Score, Document.published_at, Document.doc_type, Event.company_id)
        .join(Document, Score.document_id == Document.id)
        .join(Event, Document.event_id == Event.id)
        .where(Score.scorer == scorer)
        .order_by(Document.published_at)
    ).all()
    groups: dict[tuple[int | None, str], list] = defaultdict(list)
    for score, published_at, doc_type, company_id in rows:
        groups[(company_id, doc_type)].append((published_at, score))
    changed = 0
    for items in groups.values():
        previous = None
        for published_at, score in items:
            if previous is not None and published_at - previous[0] <= MAX_GAP:
                score.tone_change = score.tone - previous[1].tone
                changed += 1
            else:
                score.tone_change = None
            previous = (published_at, score)
    return changed
