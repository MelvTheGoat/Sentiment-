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
