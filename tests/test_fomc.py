from datetime import date, datetime, time
from pathlib import Path

from earnings_sentiment.market_time import NEW_YORK
from earnings_sentiment.sources.fomc import parse_release_time, parse_statement, statement_links

FIXTURES = Path(__file__).parent / "fixtures"


def test_statement_links_from_calendar():
    html = """<a href="/newsevents/pressreleases/monetary20240731a.htm">HTML</a>
              <a href="/newsevents/pressreleases/monetary20240731a1.pdf">PDF</a>
              <a href="/newsevents/pressreleases/monetary20240918a.htm">HTML</a>"""
    links = statement_links(html)
    assert list(links) == [date(2024, 7, 31), date(2024, 9, 18)]
    assert links[date(2024, 7, 31)].startswith("https://www.federalreserve.gov/")


def test_release_time_in_new_york():
    assert parse_release_time("For release at 2:00 p.m. EDT", date(2024, 7, 31)) == datetime(
        2024, 7, 31, 14, 0, tzinfo=NEW_YORK
    )
    assert parse_release_time("For release at 10:00 a.m. EDT", date(2025, 8, 22)).hour == 10


def test_missing_release_time_assumes_end_of_day():
    moment = parse_release_time("For immediate release", date(2024, 7, 31))
    assert moment.time() == time(23, 59)


def test_parse_real_statement_page():
    html = (FIXTURES / "fomc_statement.htm").read_text()
    title, text, released = parse_statement(html, date(2024, 7, 31))
    assert title == "Federal Reserve issues FOMC statement"
    assert released == datetime(2024, 7, 31, 14, 0, tzinfo=NEW_YORK)
    assert text.startswith("Recent indicators suggest")
    assert "Voting for" not in text
    assert "5-1/4 to 5-1/2 percent" in text


def test_non_statement_page_is_skipped():
    html = """<div id="article"><p>August 22, 2025</p>
    <h3>FOMC announces approval of updates to its Statement on Longer-Run Goals</h3>
    <p>Share</p><p>Some text.</p></div>"""
    assert parse_statement(html, date(2025, 8, 22)) is None
