"""Federal Reserve FOMC statements.

The FOMC (Federal Open Market Committee) sets US interest rates. After each
meeting it publishes a short statement, usually at 2:00 p.m. New York time.
"""

import logging
import re
from collections.abc import Iterator, Sequence
from datetime import date, datetime, time

from bs4 import BeautifulSoup

from earnings_sentiment.config import Settings
from earnings_sentiment.http import HttpClient
from earnings_sentiment.market_time import NEW_YORK
from earnings_sentiment.sources.base import (
    CompanyRef,
    DataSource,
    DocumentRecord,
    register_source,
)
from earnings_sentiment.text import normalize_whitespace

log = logging.getLogger(__name__)

FED_ROOT = "https://www.federalreserve.gov"
CALENDAR_URL = FED_ROOT + "/monetarypolicy/fomccalendars.htm"
HISTORICAL_URL = FED_ROOT + "/monetarypolicy/fomchistorical{year}.htm"
STATEMENT_LINK = re.compile(r"/newsevents/pressreleases/monetary(\d{8})a\.htm")
RELEASE_TIME = re.compile(r"For release at (\d{1,2}):(\d{2}) ([ap])\.m\.", re.IGNORECASE)
# If a page gives no release time, assume the end of the day. Guessing too
# late is safe; guessing too early would let the backtest see the future.
UNKNOWN_TIME = time(23, 59)
ONE_DAY = 86400


def statement_links(html: str) -> dict[date, str]:
    """Map meeting date -> statement URL, from a calendar page."""
    out: dict[date, str] = {}
    for match in STATEMENT_LINK.finditer(html):
        day = datetime.strptime(match.group(1), "%Y%m%d").date()
        out[day] = FED_ROOT + match.group(0)
    return out


def parse_release_time(text: str, day: date) -> datetime:
    match = RELEASE_TIME.search(text)
    if match is None:
        return datetime.combine(day, UNKNOWN_TIME, tzinfo=NEW_YORK)
    hour, minute, half = int(match.group(1)), int(match.group(2)), match.group(3).lower()
    hour = hour % 12 + (12 if half == "p" else 0)
    return datetime.combine(day, time(hour, minute), tzinfo=NEW_YORK)


def parse_statement(html: str, day: date) -> tuple[str, str, datetime] | None:
    """Return (title, statement text, release time), or None if it is not a statement."""
    soup = BeautifulSoup(html, "lxml")
    article = soup.find(id="article") or soup.body
    if article is None:
        return None
    lines = [line.strip() for line in article.get_text("\n").splitlines() if line.strip()]
    title = next((line for line in lines if "statement" in line.lower()), "")
    if "fomc statement" not in title.lower():
        return None
    released = parse_release_time("\n".join(lines[:6]), day)
    body: list[str] = []
    started = False
    for line in lines:
        if not started:
            started = line == "Share"
            continue
        if line.startswith(("Voting for", "For media inquiries", "Implementation Note")):
            break
        body.append(line)
    if not body:
        return None
    text = normalize_whitespace("\n".join(body))
    # Join lines that were split by inline links back into paragraphs.
    text = re.sub(r"\n(?=[a-z,;.)])", " ", text)
    return title, text, released


@register_source("fed")
class FomcSource(DataSource):
    def __init__(self, settings: Settings, client: HttpClient | None = None) -> None:
        super().__init__(settings)
        self.client = client or HttpClient(
            user_agent=settings.sec_user_agent or "earnings-sentiment research",
            cache_dir=settings.cache_dir,
            requests_per_second=2.0,
        )

    def list_statements(self, start: date, end: date | None) -> dict[date, str]:
        links = statement_links(self.client.get_text(CALENDAR_URL, max_age_seconds=ONE_DAY))
        first_listed = min(links) if links else date.today()
        for year in range(start.year, first_listed.year):
            page = self.client.get_text(HISTORICAL_URL.format(year=year))
            links.update(statement_links(page))
        return {
            day: url
            for day, url in sorted(links.items())
            if day >= start and (end is None or day <= end)
        }

    def fetch(
        self,
        companies: Sequence[CompanyRef],
        start: date,
        end: date | None,
        known_ids: set[str],
    ) -> Iterator[DocumentRecord]:
        today = datetime.now(NEW_YORK).date()
        for day, url in self.list_statements(start, end).items():
            external_id = f"fomc-{day.isoformat()}"
            if external_id in known_ids or day > today:
                continue
            try:
                parsed = parse_statement(self.client.get_text(url), day)
            except Exception:
                log.exception("Could not fetch FOMC statement %s", url)
                continue
            if parsed is None:
                log.info("Skipping %s: not an FOMC policy statement", url)
                continue
            title, text, released = parsed
            yield DocumentRecord(
                source=self.name,
                external_id=external_id,
                doc_type="fomc_statement",
                event_kind="fomc",
                published_at=released,
                text=text,
                url=url,
                title=title,
            )

    def close(self) -> None:
        self.client.close()
