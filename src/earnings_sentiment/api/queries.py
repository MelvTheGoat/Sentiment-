"""Database reads used by the API routes."""

import math
import time
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pandas as pd
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, selectinload

from earnings_sentiment.api import schemas
from earnings_sentiment.db.models import Company, Document, Event, EventReturn, Score
from earnings_sentiment.evaluation.dataset import build_dataset, price_book, target_column
from earnings_sentiment.evaluation.metrics import (
    correlation_t_stat,
    quantile_spread,
    spearman,
)
from earnings_sentiment.signals import compute_signals, feature_history

FALLBACK_SCORERS = ("finbert", "lm", "llm")


def _clean(value: float | None) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return float(value)


def company_ref(company: Company | None) -> schemas.CompanyRef | None:
    return None if company is None else schemas.CompanyRef.model_validate(company)


def pick_score(event: Event, scorer: str) -> Score | None:
    """The requested scorer's score on the event's main document."""
    for document in sorted(event.documents, key=lambda d: d.published_at):
        for score in document.scores:
            if score.scorer == scorer:
                return score
    return None


def score_summary(score: Score | None) -> schemas.ScoreSummary | None:
    return None if score is None else schemas.ScoreSummary.model_validate(score)


def event_summary(event: Event, scorer: str) -> schemas.EventSummary:
    return schemas.EventSummary(
        id=event.id,
        kind=event.kind,
        event_time=event.event_time,
        session=event.session,
        title=event.title,
        company=company_ref(event.company),
        score=score_summary(pick_score(event, scorer)),
    )


def health(session: Session) -> dict[str, Any]:
    return {
        "companies": session.scalar(select(func.count(Company.id))) or 0,
        "events": session.scalar(select(func.count(Event.id))) or 0,
        "documents": session.scalar(select(func.count(Document.id))) or 0,
        "latest_event_time": session.scalar(select(func.max(Event.event_time))),
    }


def list_companies(session: Session, sector: str | None) -> list[schemas.Company]:
    query = (
        select(Company, func.count(Event.id), func.max(Event.event_time))
        .outerjoin(Event, Event.company_id == Company.id)
        .group_by(Company.id)
        .order_by(Company.ticker)
    )
    if sector:
        query = query.where(func.lower(Company.sector) == sector.lower())
    out = []
    for company, count, latest in session.execute(query).all():
        item = schemas.Company.model_validate(company)
        item.event_count = count
        item.latest_event_time = (
            latest.replace(tzinfo=UTC) if latest and not latest.tzinfo else latest
        )
        out.append(item)
    return out


def _event_filters(
    query: Select,
    ticker: str | None,
    kind: str | None,
    sector: str | None,
    start: date | None,
    end: date | None,
) -> Select:
    if ticker or sector:
        query = query.join(Company, Event.company_id == Company.id)
    if ticker:
        query = query.where(Company.ticker == ticker.upper())
    if sector:
        query = query.where(func.lower(Company.sector) == sector.lower())
    if kind:
        query = query.where(Event.kind == kind)
    if start:
        query = query.where(Event.event_time >= datetime.combine(start, datetime.min.time(), UTC))
    if end:
        limit = datetime.combine(end + timedelta(days=1), datetime.min.time(), UTC)
        query = query.where(Event.event_time < limit)
    return query


def list_events(
    session: Session,
    *,
    ticker: str | None,
    kind: str | None,
    sector: str | None,
    start: date | None,
    end: date | None,
    scorer: str,
    limit: int,
    offset: int,
) -> schemas.Page[schemas.EventSummary]:
    count_query = _event_filters(select(func.count(Event.id)), ticker, kind, sector, start, end)
    total = session.scalar(count_query) or 0
    query = _event_filters(select(Event), ticker, kind, sector, start, end)
    query = (
        query.options(
            selectinload(Event.company),
            selectinload(Event.documents).selectinload(Document.scores),
        )
        .order_by(Event.event_time.desc(), Event.id.desc())
        .limit(limit)
        .offset(offset)
    )
    items = [event_summary(e, scorer) for e in session.scalars(query)]
    return schemas.Page[schemas.EventSummary](items=items, total=total, limit=limit, offset=offset)


def get_event(session: Session, event_id: int, scorer: str) -> schemas.EventDetail | None:
    event = session.scalar(
        select(Event)
        .where(Event.id == event_id)
        .options(
            selectinload(Event.company),
            selectinload(Event.returns),
            selectinload(Event.documents)
            .selectinload(Document.scores)
            .selectinload(Score.highlights),
        )
    )
    if event is None:
        return None
    summary = event_summary(event, scorer)
    documents = [
        schemas.Document(
            id=d.id,
            source=d.source,
            doc_type=d.doc_type,
            title=d.title,
            url=d.url,
            published_at=d.published_at,
            n_chars=len(d.text),
        )
        for d in sorted(event.documents, key=lambda d: d.published_at)
    ]
    scores = [
        schemas.ScoreDetail(
            scorer=s.scorer,
            tone=s.tone,
            tone_change=s.tone_change,
            guidance_tone=s.guidance_tone,
            uncertainty=s.uncertainty,
            positive=s.positive,
            negative=s.negative,
            n_sentences=s.n_sentences,
            document_id=d.id,
            highlights=[
                schemas.Highlight.model_validate(h)
                for h in sorted(s.highlights, key=lambda h: (h.kind, h.rank))
            ],
        )
        for d in event.documents
        for s in sorted(d.scores, key=lambda s: s.scorer)
    ]
    returns = [
        schemas.EventReturn.model_validate(r)
        for r in sorted(event.returns, key=lambda r: (r.kind, r.horizon_days))
    ]
    return schemas.EventDetail(
        **summary.model_dump(), documents=documents, scores=scores, returns=returns
    )


def latest_signals(
    session: Session, scorer: str, feature: str, limit: int, days: int
) -> schemas.SignalList:
    signals = compute_signals(feature_history(session, scorer, feature))
    cutoff = datetime.now(UTC) - timedelta(days=days)
    recent = [s for s in signals if s.published_at >= cutoff][-limit:][::-1]
    events = {
        e.id: e
        for e in session.scalars(
            select(Event)
            .where(Event.id.in_([s.event_id for s in recent]))
            .options(
                selectinload(Event.company),
                selectinload(Event.documents).selectinload(Document.scores),
            )
        )
    }
    items = [
        schemas.Signal(
            event=event_summary(events[s.event_id], scorer),
            feature=feature,
            value=s.value,
            percentile=s.percentile,
            side=s.side,
            history_size=s.history_size,
        )
        for s in recent
        if s.event_id in events
    ]
    return schemas.SignalList(scorer=scorer, feature=feature, as_of=datetime.now(UTC), items=items)


def _ic(data: pd.DataFrame, feature: str, target: str) -> schemas.IcStat:
    usable = data[[feature, target]].dropna()
    ic = spearman(usable[feature], usable[target])
    return schemas.IcStat(
        ic=_clean(ic), t_stat=_clean(correlation_t_stat(ic, len(usable))), n_obs=len(usable)
    )


def scorer_performance(data: pd.DataFrame, scorer: str, feature: str) -> schemas.ScorerPerformance:
    tradable = target_column("tradable", 3)
    periods = sorted(data["period"].unique())
    recent = data[data["period"].isin(periods[-4:])]
    spread = quantile_spread(data, feature, tradable)
    return schemas.ScorerPerformance(
        scorer=scorer,
        feature=feature,
        events_with_returns=int(data[tradable].notna().sum()),
        tradable_3d=_ic(data, feature, tradable),
        reaction_1d=_ic(data, feature, target_column("reaction", 1)),
        last_4_quarters_tradable_3d=_ic(recent, feature, tradable),
        quintile_returns_3d=[_clean(v) for v in spread.group_means],
        top_minus_bottom_3d=_clean(spread.spread),
    )


class PerformanceCache:
    """Recomputing the scorecard takes about a second, so keep it for a few minutes."""

    def __init__(self, ttl_seconds: float = 600) -> None:
        self.ttl = ttl_seconds
        self._store: dict[tuple, tuple[float, schemas.Performance]] = {}

    def get(self, key: tuple) -> schemas.Performance | None:
        hit = self._store.get(key)
        if hit and time.monotonic() - hit[0] < self.ttl:
            return hit[1]
        return None

    def put(self, key: tuple, value: schemas.Performance) -> None:
        self._store[key] = (time.monotonic(), value)


def performance(session: Session, feature: str, recent_count: int) -> schemas.Performance:
    book = price_book(session)
    scorers = []
    recent: list[schemas.RecentOutcome] = []
    for scorer in FALLBACK_SCORERS:
        data = build_dataset(session, scorer, "earnings_release", book)
        if data.empty:
            continue
        scorers.append(scorer_performance(data, scorer, feature))
        if not recent:
            recent = _recent_outcomes(session, data, scorer, feature, recent_count)
    return schemas.Performance(
        as_of=datetime.now(UTC),
        horizon_note=(
            "Returns start at the first market open after each release and last 3 trading "
            "days. Abnormal return = stock return minus SPY return."
        ),
        scorers=scorers,
        recent=recent,
    )


def _recent_outcomes(
    session: Session, data: pd.DataFrame, scorer: str, feature: str, count: int
) -> list[schemas.RecentOutcome]:
    signals = compute_signals(feature_history(session, scorer, feature))
    sides = {s.event_id: s.side for s in signals}
    rows = data.sort_values("available_at", ascending=False).head(count)
    target = target_column("tradable", 3)
    return [
        schemas.RecentOutcome(
            event_id=int(row.event_id),
            ticker=row.ticker,
            event_time=row.available_at.to_pydatetime(),
            tone=float(row.tone),
            side=sides.get(int(row.event_id), "neutral"),
            abnormal_return_3d=_clean(getattr(row, target)),
        )
        for row in rows.itertuples(index=False)
    ]


def stored_returns_count(session: Session) -> int:
    return session.scalar(select(func.count(EventReturn.id))) or 0
