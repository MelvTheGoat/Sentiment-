from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from earnings_sentiment.db.models import Company, Document, Event, Score
from earnings_sentiment.scoring.base import DocumentScore, Scorer, SentenceScore
from earnings_sentiment.scoring.runner import score_documents


class WordCountScorer(Scorer):
    """Tone = number of times "good" appears, divided by 10."""

    name = "fake"
    version = "1"

    def score_texts(self, texts):
        out = []
        for text in texts:
            tone = text.count("good") / 10
            out.append(
                DocumentScore(
                    tone=tone,
                    positive=tone,
                    negative=0,
                    uncertainty=0,
                    guidance_tone=None,
                    n_sentences=1,
                    sentences=[SentenceScore(text, tone, False)],
                )
            )
        return out


T0 = datetime(2024, 2, 1, 21, 0, tzinfo=UTC)


def add_doc(session, company, when, text, external_id):
    event = Event(company=company, kind="earnings", event_time=when, session="after_close")
    session.add(
        Document(
            event=event,
            source="test",
            external_id=external_id,
            doc_type="earnings_release",
            published_at=when,
            text=text,
        )
    )


@pytest.fixture
def db(session):
    apple = Company(ticker="AAPL", name="Apple", cik="1")
    msft = Company(ticker="MSFT", name="Microsoft", cik="2")
    add_doc(session, apple, T0, "good", "a1")
    add_doc(session, apple, T0 + timedelta(days=90), "good good good", "a2")
    add_doc(session, apple, T0 + timedelta(days=500), "good", "a3")
    add_doc(session, msft, T0 + timedelta(days=91), "good good", "m1")
    session.commit()
    return session


def scores_by_id(session):
    rows = session.execute(select(Document.external_id, Score).join(Score)).all()
    return {external_id: score for external_id, score in rows}


def test_scores_saved_with_highlights(db):
    assert score_documents(db, WordCountScorer()) == 4
    scores = scores_by_id(db)
    assert scores["a2"].tone == pytest.approx(0.3)
    assert scores["a2"].highlights[0].kind == "positive"


def test_tone_change_uses_only_the_same_company_and_the_past(db):
    score_documents(db, WordCountScorer())
    scores = scores_by_id(db)
    assert scores["a1"].tone_change is None  # first one: nothing to compare
    assert scores["a2"].tone_change == pytest.approx(0.2)  # 0.3 - 0.1, Apple only
    assert scores["m1"].tone_change is None  # Microsoft's first, not compared with Apple
    assert scores["a3"].tone_change is None  # gap too long to be "last quarter"


def test_already_scored_documents_are_skipped(db):
    score_documents(db, WordCountScorer())
    assert score_documents(db, WordCountScorer()) == 0
    assert score_documents(db, WordCountScorer(), rescore=True) == 4
    assert len(scores_by_id(db)) == 4


def test_new_scorer_version_rescores(db):
    score_documents(db, WordCountScorer())
    newer = WordCountScorer()
    newer.version = "2"
    assert score_documents(db, newer) == 4
