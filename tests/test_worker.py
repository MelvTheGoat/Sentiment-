from datetime import UTC, datetime

from earnings_sentiment.config import Settings
from earnings_sentiment.market_time import NEW_YORK
from earnings_sentiment.worker import collection_start, next_run_time


def test_next_run_later_today():
    now = datetime(2024, 8, 1, 9, 0, tzinfo=NEW_YORK)
    assert next_run_time(now, "18:30") == datetime(2024, 8, 1, 18, 30, tzinfo=NEW_YORK)


def test_next_run_tomorrow_when_time_has_passed():
    now = datetime(2024, 8, 1, 19, 0, tzinfo=NEW_YORK)
    assert next_run_time(now, "18:30") == datetime(2024, 8, 2, 18, 30, tzinfo=NEW_YORK)


def test_next_run_accepts_utc_clock():
    now = datetime(2024, 8, 1, 23, 0, tzinfo=UTC)  # 19:00 in New York
    assert next_run_time(now, "18:30").day == 2


def test_collection_starts_at_history_when_empty(session):
    settings = Settings(_env_file=None, history_start="2022-01-01")
    assert collection_start(session, settings).isoformat() == "2022-01-01"


def test_run_once_keeps_going_when_a_step_fails(tmp_path, monkeypatch):
    from earnings_sentiment import pipeline, worker
    from earnings_sentiment.db import session as db_session

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/w.db")
    db_session.get_engine.cache_clear()
    from earnings_sentiment.config import get_settings

    get_settings.cache_clear()

    def collect(session, settings, source, start):
        if source == "fed":
            raise RuntimeError("Fed site down")
        return 3

    monkeypatch.setattr(pipeline, "ensure_companies", lambda session, settings: 0)
    monkeypatch.setattr(pipeline, "collect_documents", collect)
    monkeypatch.setattr(pipeline, "collect_prices", lambda session, start: 10)
    monkeypatch.setattr(worker, "enabled_scorers", lambda settings: [])
    try:
        report = worker.run_once(Settings(_env_file=None))
    finally:
        db_session.get_engine.cache_clear()
        get_settings.cache_clear()
    assert report.steps["sec_edgar"] == "ok (3)"
    assert report.steps["fed"].startswith("failed")
    assert report.steps["prices"] == "ok (10)"
    assert report.steps["returns"].startswith("ok")
    assert not report.ok
