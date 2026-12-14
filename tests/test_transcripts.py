from datetime import date, datetime

from earnings_sentiment.config import Settings
from earnings_sentiment.market_time import NEW_YORK
from earnings_sentiment.sources import CompanyRef, get_source
from earnings_sentiment.sources.transcripts import parse_file_name


def test_parse_file_name():
    assert parse_file_name("AAPL_2024-08-01T17-00.txt") == (
        "AAPL",
        datetime(2024, 8, 1, 17, 0, tzinfo=NEW_YORK),
    )
    assert parse_file_name("notes.txt") is None


def test_local_transcripts_are_read(tmp_path):
    folder = tmp_path / "transcripts"
    folder.mkdir()
    (folder / "AAPL_2024-08-01T17-00.txt").write_text("Operator: Welcome to the call.")
    (folder / "MSFT_2024-07-30T17-30.txt").write_text("Not in our list.")
    source = get_source("transcripts", Settings(_env_file=None, data_dir=tmp_path))
    apple = CompanyRef(ticker="AAPL", cik="0000320193", name="Apple")
    records = list(source.fetch([apple], date(2024, 1, 1), None, set()))
    assert [r.external_id for r in records] == ["AAPL_2024-08-01T17-00"]
    assert records[0].doc_type == "transcript"
