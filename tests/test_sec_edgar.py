from datetime import UTC, date, datetime
from pathlib import Path

from earnings_sentiment.config import Settings
from earnings_sentiment.sources.base import CompanyRef
from earnings_sentiment.sources.sec_edgar import (
    Filing,
    SecEdgarSource,
    is_earnings_filing,
    older_files_needed,
    parse_accepted_at,
    parse_filing_index,
    parse_filings,
    pick_press_release,
)

FIXTURES = Path(__file__).parent / "fixtures"

RECENT = {
    "accessionNumber": ["0000320193-24-000080", "0000320193-24-000079", "0000320193-24-000070"],
    "filingDate": ["2024-08-01", "2024-07-15", "2024-06-01"],
    "acceptanceDateTime": [
        "2024-08-01T20:30:26.000Z",
        "2024-07-15T12:00:00.000Z",
        "2024-06-01T12:00:00.000Z",
    ],
    "form": ["8-K", "8-K", "8-K/A"],
    "items": ["2.02,9.01", "5.02", "2.02"],
    "primaryDocument": ["aapl-20240801.htm", "x.htm", "y.htm"],
}


def test_accepted_at_is_utc():
    assert parse_accepted_at("2024-08-01T20:30:26.000Z") == datetime(
        2024, 8, 1, 20, 30, 26, tzinfo=UTC
    )


def test_only_original_item_202_filings_count():
    filings = parse_filings(RECENT)
    picked = [f.accession for f in filings if is_earnings_filing(f, date(2024, 1, 1), None)]
    assert picked == ["0000320193-24-000080"]


def test_date_window_is_respected():
    filing = parse_filings(RECENT)[0]
    assert not is_earnings_filing(filing, date(2024, 9, 1), None)
    assert not is_earnings_filing(filing, date(2024, 1, 1), date(2024, 7, 31))


def test_older_files_only_when_needed():
    submissions = {
        "filings": {
            "files": [
                {"name": "old-1.json", "filingTo": "2022-05-01"},
                {"name": "old-2.json", "filingTo": "2015-10-07"},
            ]
        }
    }
    assert older_files_needed(submissions, date(2021, 1, 1)) == ["old-1.json"]


def test_parse_index_and_pick_exhibit_991():
    docs = parse_filing_index((FIXTURES / "sec_index.htm").read_text())
    assert docs[0] == ("8-K", "/Archives/edgar/data/320193/000032019324000080/aapl-20240801.htm")
    assert pick_press_release(docs).endswith("a8-kex991q3202406292024.htm")


def test_pick_falls_back_to_other_99_exhibits():
    docs = [("8-K", "/a.htm"), ("EX-99.2", "/b.htm"), ("EX-99.3", "/c.htm")]
    assert pick_press_release(docs) == "/b.htm"
    assert pick_press_release([("8-K", "/a.htm")]) is None


class FakeClient:
    def __init__(self, pages):
        self.pages = pages
        self.requested = []

    def get(self, url, max_age_seconds=None):
        self.requested.append(url)
        return self.pages[url]

    def get_text(self, url, max_age_seconds=None):
        return self.get(url).decode()


def test_fetch_builds_record_with_acceptance_time():
    import json

    release = "<p>" + "Apple reported record revenue this quarter. " * 20 + "</p>"
    base = "https://www.sec.gov/Archives/edgar/data/320193/000032019324000080/"
    client = FakeClient(
        {
            "https://data.sec.gov/submissions/CIK0000320193.json": json.dumps(
                {"filings": {"recent": RECENT, "files": []}}
            ).encode(),
            base + "0000320193-24-000080-index.htm": (FIXTURES / "sec_index.htm").read_bytes(),
            base + "a8-kex991q3202406292024.htm": release.encode(),
        }
    )
    source = SecEdgarSource(Settings(_env_file=None), client=client)
    company = CompanyRef(ticker="AAPL", cik="0000320193", name="Apple Inc.")
    records = list(source.fetch([company], date(2024, 1, 1), None, known_ids=set()))
    assert len(records) == 1
    assert records[0].published_at == datetime(2024, 8, 1, 20, 30, 26, tzinfo=UTC)
    assert records[0].external_id == "0000320193-24-000080"
    assert "record revenue" in records[0].text

    # Known filings are not downloaded again.
    client.requested.clear()
    assert list(source.fetch([company], date(2024, 1, 1), None, {"0000320193-24-000080"})) == []
    assert all("index" not in url for url in client.requested)


def test_filing_dataclass_is_hashable():
    f = Filing("a", "8-K", date(2024, 1, 1), datetime(2024, 1, 1, tzinfo=UTC), ("2.02",), "x")
    assert {f}


def test_former_cik_filings_are_included():
    import json

    old_recent = {**{k: v[:1] for k, v in RECENT.items()}}
    old_recent["accessionNumber"] = ["0001364742-23-000001"]
    client = FakeClient(
        {
            "https://data.sec.gov/submissions/CIK0002012383.json": json.dumps(
                {"filings": {"recent": RECENT, "files": []}}
            ).encode(),
            "https://data.sec.gov/submissions/CIK0001364742.json": json.dumps(
                {"filings": {"recent": old_recent, "files": []}}
            ).encode(),
        }
    )
    source = SecEdgarSource(Settings(_env_file=None), client=client)
    company = CompanyRef("BLK", "0002012383", "BlackRock", former_ciks=("0001364742",))
    filings = source.list_earnings_filings(company, date(2024, 1, 1), None)
    assert {f.cik for f in filings} == {"0002012383", "0001364742"}
