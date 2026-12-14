"""FastAPI app. Run with: earnings-sentiment serve (or uvicorn earnings_sentiment.api.app:app)."""

from datetime import date
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from earnings_sentiment import __version__
from earnings_sentiment.api import queries, schemas
from earnings_sentiment.api.deps import get_session
from earnings_sentiment.config import Settings, get_settings

DESCRIPTION = """
Scores of how positive, negative or uncertain company earnings releases and
Federal Reserve statements are, and whether those scores predicted the stock's
next move.

- Times are in UTC (ISO 8601).
- Tone runs from -1 (very negative) to +1 (very positive).
- Abnormal return = the stock's return minus the market's (SPY) return.
"""

TAGS = [
    {"name": "status", "description": "Is the service up?"},
    {"name": "companies", "description": "Companies we follow."},
    {"name": "events", "description": "Earnings releases and Fed statements, with scores."},
    {"name": "signals", "description": "Latest long and short signals."},
    {"name": "performance", "description": "Live scorecard of how well the scores worked."},
]

SessionDep = Annotated[Session, Depends(get_session)]
Scorer = Annotated[schemas.ScorerName, Query(description="Which scorer's numbers to show.")]
Feature = Annotated[
    Literal["tone", "tone_change"], Query(description="Which score feature to rank by.")
]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="earnings-sentiment API",
        version=__version__,
        description=DESCRIPTION,
        openapi_tags=TAGS,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET"],
        allow_headers=["*"],
    )
    cache = queries.PerformanceCache()

    @app.get("/health", tags=["status"], operation_id="getHealth")
    def health(session: SessionDep) -> schemas.Health:
        """Service status and basic counts."""
        try:
            session.execute(text("SELECT 1"))
            counts = queries.health(session)
        except Exception:
            return schemas.Health(
                status="degraded",
                version=__version__,
                database=False,
                companies=0,
                events=0,
                documents=0,
                latest_event_time=None,
            )
        return schemas.Health(status="ok", version=__version__, database=True, **counts)

    @app.get("/companies", tags=["companies"], operation_id="listCompanies")
    def companies(
        session: SessionDep,
        sector: Annotated[str | None, Query(description="Filter by sector name.")] = None,
    ) -> list[schemas.Company]:
        """All companies, with how many events each has."""
        return queries.list_companies(session, sector)

    @app.get("/events", tags=["events"], operation_id="listEvents")
    def events(
        session: SessionDep,
        ticker: Annotated[str | None, Query(description="Company ticker, e.g. AAPL.")] = None,
        kind: Annotated[schemas.EventKind | None, Query(description="Event type.")] = None,
        sector: Annotated[str | None, Query(description="Company sector.")] = None,
        start: Annotated[date | None, Query(description="Events on or after this date.")] = None,
        end: Annotated[date | None, Query(description="Events on or before this date.")] = None,
        scorer: Scorer = "finbert",
        limit: Annotated[int, Query(ge=1, le=200, description="Page size.")] = 50,
        offset: Annotated[int, Query(ge=0, description="Items to skip.")] = 0,
    ) -> schemas.Page[schemas.EventSummary]:
        """Events, newest first, with filters and pagination."""
        return queries.list_events(
            session,
            ticker=ticker,
            kind=kind,
            sector=sector,
            start=start,
            end=end,
            scorer=scorer,
            limit=limit,
            offset=offset,
        )

    @app.get(
        "/events/{event_id}",
        tags=["events"],
        operation_id="getEvent",
        responses={404: {"description": "No event with this id."}},
    )
    def event(
        session: SessionDep, event_id: int, scorer: Scorer = "finbert"
    ) -> schemas.EventDetail:
        """One event: its documents, every scorer's numbers, the most positive and
        most negative sentences, and the returns that followed."""
        found = queries.get_event(session, event_id, scorer)
        if found is None:
            raise HTTPException(status_code=404, detail="Event not found")
        return found

    @app.get("/signals/latest", tags=["signals"], operation_id="getLatestSignals")
    def latest_signals(
        session: SessionDep,
        scorer: Scorer = "finbert",
        feature: Feature = "tone",
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        days: Annotated[int, Query(ge=1, le=3650, description="Look back this many days.")] = 90,
    ) -> schemas.SignalList:
        """Most recent earnings signals. Each score is ranked only against earlier scores."""
        return queries.latest_signals(session, scorer, feature, limit, days)

    @app.get("/performance", tags=["performance"], operation_id="getPerformance")
    def performance(
        session: SessionDep,
        feature: Feature = "tone",
        recent: Annotated[int, Query(ge=1, le=100, description="Recent outcomes to list.")] = 20,
    ) -> schemas.Performance:
        """Live scorecard: how well each scorer's signal has predicted returns so far.
        Updates as the daily worker fills in returns."""
        key = (feature, recent, queries.stored_returns_count(session))
        cached = cache.get(key)
        if cached is None:
            cached = queries.performance(session, feature, recent)
            cache.put(key, cached)
        return cached

    return app


app = create_app()
