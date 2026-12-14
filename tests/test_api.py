from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from earnings_sentiment.api.app import create_app
from earnings_sentiment.api.deps import get_session
from earnings_sentiment.config import Settings
from earnings_sentiment.db.models import (
    Base,
    Company,
    Document,
    Event,
    EventReturn,
    Highlight,
    Price,
    Score,
)

T0 = datetime(2024, 1, 10, 21, 30, tzinfo=UTC)


def seed(db: Session) -> None:
    apple = Company(ticker="AAPL", name="Apple Inc.", cik="0000320193", sector="Technology")
    bank = Company(ticker="JPM", name="JPMorgan", cik="0000019617", sector="Financials")
    for i in range(6):
        for company, tone in ((apple, 0.1 * i), (bank, -0.1 * i)):
            when = T0 + timedelta(days=91 * i, hours=1 if company is bank else 0)
            event = Event(company=company, kind="earnings", event_time=when, session="after_close")
            doc = Document(
                event=event,
                source="sec_edgar",
                external_id=f"{company.ticker}-{i}",
                doc_type="earnings_release",
                published_at=when,
                text="Revenue grew. " * 10,
                url="https://www.sec.gov/x.htm",
            )
            score = Score(
                document=doc,
                scorer="finbert",
                tone=tone,
                positive=0.5,
                negative=0.1,
                uncertainty=0.01,
                n_sentences=10,
            )
            score.highlights.append(
                Highlight(kind="positive", rank=1, sentence="Great.", value=0.9)
            )
            db.add(score)
    fed = Event(kind="fomc", event_time=T0, session="market_hours", title="FOMC statement")
    db.add(fed)
    db.flush()
    db.add(
        EventReturn(
            event_id=1,
            kind="tradable",
            horizon_days=1,
            entry_date=date(2024, 1, 11),
            entry_at="open",
            exit_date=date(2024, 1, 11),
            stock_return=0.02,
            market_return=0.01,
            abnormal_return=0.01,
        )
    )
    db.add(Price(ticker="SPY", date=date(2024, 1, 11), open=1, high=1, low=1, close=1))
    db.commit()


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        seed(db)

    def override():
        with Session(engine) as db:
            yield db

    app = create_app(Settings(_env_file=None, cors_origins=["https://example.com"]))
    app.dependency_overrides[get_session] = override
    return TestClient(app)


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["companies"] == 2
    assert body["events"] == 13


def test_companies(client):
    body = client.get("/companies").json()
    assert [c["ticker"] for c in body] == ["AAPL", "JPM"]
    assert body[0]["event_count"] == 6
    assert len(client.get("/companies", params={"sector": "financials"}).json()) == 1


def test_events_filters_and_pagination(client):
    page = client.get("/events", params={"limit": 5}).json()
    assert page["total"] == 13
    assert len(page["items"]) == 5
    times = [item["event_time"] for item in page["items"]]
    assert times == sorted(times, reverse=True)

    apple = client.get("/events", params={"ticker": "aapl"}).json()
    assert apple["total"] == 6
    assert apple["items"][0]["score"]["scorer"] == "finbert"

    fed = client.get("/events", params={"kind": "fomc"}).json()
    assert fed["total"] == 1
    assert fed["items"][0]["company"] is None

    window = client.get("/events", params={"start": "2024-01-10", "end": "2024-01-10"}).json()
    assert window["total"] == 3


def test_events_rejects_bad_limit(client):
    assert client.get("/events", params={"limit": 0}).status_code == 422


def test_event_detail(client):
    body = client.get("/events/1").json()
    assert body["company"]["ticker"] == "AAPL"
    assert body["documents"][0]["n_chars"] > 0
    assert body["scores"][0]["highlights"][0]["sentence"] == "Great."
    assert body["returns"][0]["abnormal_return"] == pytest.approx(0.01)


def test_event_not_found(client):
    assert client.get("/events/9999").status_code == 404


def test_latest_signals(client):
    body = client.get("/signals/latest", params={"days": 3650}).json()
    assert body["scorer"] == "finbert"
    assert len(body["items"]) == 12
    first = body["items"][0]
    assert 0 <= first["percentile"] <= 1
    # Too little history for a long or short call yet.
    assert first["side"] == "neutral"


def test_performance_runs_without_returns(client):
    body = client.get("/performance").json()
    assert "scorers" in body
    assert body["scorers"][0]["scorer"] == "finbert"


def test_cors_uses_configured_origin(client):
    response = client.get("/health", headers={"Origin": "https://example.com"})
    assert response.headers["access-control-allow-origin"] == "https://example.com"
    other = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_openapi_has_named_operations(client):
    spec = client.get("/openapi.json").json()
    ids = {op["operationId"] for path in spec["paths"].values() for op in path.values()}
    assert {
        "getHealth",
        "listCompanies",
        "listEvents",
        "getEvent",
        "getLatestSignals",
        "getPerformance",
    } <= ids
