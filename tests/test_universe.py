import json

from sqlalchemy import select

from earnings_sentiment.db.models import Company
from earnings_sentiment.universe import UNIVERSE, parse_sec_tickers, sync_companies

RAW = json.dumps(
    {
        "0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."},
        "1": {"cik_str": 789019, "ticker": "MSFT", "title": "MICROSOFT CORP"},
    }
)


class FakeClient:
    def get_text(self, url, max_age_seconds=None):
        return RAW


def test_universe_has_about_fifty_companies():
    assert 45 <= len(UNIVERSE) <= 55


def test_parse_sec_tickers_pads_cik():
    assert parse_sec_tickers(RAW)["AAPL"] == ("0000320193", "Apple Inc.")


def test_sync_adds_known_and_skips_unknown(session):
    added = sync_companies(session, FakeClient(), tickers=["AAPL", "MSFT", "ZZZZ"])
    assert added == 2
    assert sync_companies(session, FakeClient(), tickers=["AAPL"]) == 0
    apple = session.scalar(select(Company).where(Company.ticker == "AAPL"))
    assert apple.sector == "Technology"
