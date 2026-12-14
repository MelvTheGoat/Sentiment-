"""Score stored documents and save the results."""

import logging
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from earnings_sentiment.db.models import Document, Highlight, Score
from earnings_sentiment.features import update_tone_changes
from earnings_sentiment.scoring.base import DocumentScore, Scorer

log = logging.getLogger(__name__)

HIGHLIGHTS_PER_KIND = 3


def documents_to_score(
    session: Session, scorer: Scorer, doc_types: Sequence[str] | None = None, rescore: bool = False
) -> list[Document]:
    query = select(Document).order_by(Document.published_at)
    if doc_types:
        query = query.where(Document.doc_type.in_(list(doc_types)))
    if not rescore:
        done = select(Score.document_id).where(
            Score.scorer == scorer.name, Score.details["version"].as_string() == scorer.version
        )
        query = query.where(Document.id.not_in(done))
    return list(session.scalars(query))


def save_score(
    session: Session, document: Document, scorer: Scorer, result: DocumentScore
) -> Score:
    existing = session.scalar(
        select(Score).where(Score.document_id == document.id, Score.scorer == scorer.name)
    )
    if existing is not None:
        session.delete(existing)
        session.flush()
    score = Score(
        document_id=document.id,
        scorer=scorer.name,
        tone=result.tone,
        positive=result.positive,
        negative=result.negative,
        uncertainty=result.uncertainty,
        guidance_tone=result.guidance_tone,
        n_sentences=result.n_sentences,
        details={**result.details, "version": scorer.version},
    )
    for kind in ("positive", "negative"):
        for rank, sentence in enumerate(result.top_sentences(kind, HIGHLIGHTS_PER_KIND), start=1):
            score.highlights.append(
                Highlight(kind=kind, rank=rank, sentence=sentence.text, value=sentence.score)
            )
    session.add(score)
    return score


def score_documents(
    session: Session,
    scorer: Scorer,
    doc_types: Sequence[str] | None = None,
    limit: int | None = None,
    rescore: bool = False,
    batch_size: int = 8,
) -> int:
    """Score documents that have no score yet from this scorer. Return how many were scored."""
    documents = documents_to_score(session, scorer, doc_types, rescore)
    if limit is not None:
        documents = documents[:limit]
    log.info("%s: %d documents to score", scorer.name, len(documents))
    done = 0
    for start in range(0, len(documents), batch_size):
        batch = documents[start : start + batch_size]
        try:
            results = scorer.score_texts([d.text for d in batch])
        except Exception:
            log.exception("%s failed on a batch; skipping it", scorer.name)
            continue
        for document, result in zip(batch, results, strict=True):
            save_score(session, document, scorer, result)
        session.commit()
        done += len(batch)
        log.info("%s: scored %d/%d", scorer.name, done, len(documents))
    update_tone_changes(session, scorer.name)
    session.commit()
    return done
