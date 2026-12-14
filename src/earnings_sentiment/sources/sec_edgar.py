"""Earnings press releases from SEC EDGAR 8-K filings.

Companies must file an 8-K with "Item 2.02" when they announce results.
The press release itself is usually attached as exhibit 99.1. SEC stamps
each filing with the exact time it was accepted, which tells us when the
news became public.

SEC rules for automated access: send a User-Agent with a contact email and
stay under 10 requests per second. Both are handled by HttpClient.
"""

import json
import logging
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from bs4 import BeautifulSoup

from earnings_sentiment.config import Settings
from earnings_sentiment.http import HttpClient
from earnings_sentiment.sources.base import (
    CompanyRef,
    DataSource,
    DocumentRecord,
    register_source,
)
from earnings_sentiment.text import html_to_text

log = logging.getLogger(__name__)

SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
SUBMISSIONS_FILE_URL = "https://data.sec.gov/submissions/{name}"
ARCHIVE_ROOT = "https://www.sec.gov"
INDEX_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/{accession}-index.htm"
EARNINGS_ITEM = "2.02"
MIN_TEXT_CHARS = 500
ONE_HOUR = 3600


@dataclass(frozen=True)
class Filing:
    accession: str
    form: str
    filing_date: date
    accepted_at: datetime
    items: tuple[str, ...]
    primary_document: str
    # The SEC id the filing was made under (needed to build its web address).
    cik: str = ""


def _rows(block: dict[str, list[Any]]) -> Iterator[dict[str, Any]]:
    keys = list(block)
    for values in zip(*(block[k] for k in keys), strict=True):
        yield dict(zip(keys, values, strict=True))


def parse_accepted_at(value: str) -> datetime:
    """SEC gives acceptance times in UTC, e.g. "2024-08-01T20:30:26.000Z"."""
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def parse_filings(block: dict[str, list[Any]], cik: str = "") -> list[Filing]:
    """Turn one column-wise block of the submissions JSON into Filing rows."""
    filings = []
    for row in _rows(block):
        if not row.get("acceptanceDateTime"):
            continue
        filings.append(
            Filing(
                accession=row["accessionNumber"],
                form=row["form"],
                filing_date=date.fromisoformat(row["filingDate"]),
                accepted_at=parse_accepted_at(row["acceptanceDateTime"]),
                items=tuple(i.strip() for i in str(row.get("items") or "").split(",") if i),
                primary_document=row.get("primaryDocument") or "",
                cik=cik,
            )
        )
    return filings


def older_files_needed(submissions: dict[str, Any], start: date) -> list[str]:
    """Names of the extra history files that reach back to `start`."""
    names = []
    for extra in submissions.get("filings", {}).get("files", []):
        if date.fromisoformat(extra["filingTo"]) >= start:
            names.append(extra["name"])
    return names


def is_earnings_filing(filing: Filing, start: date, end: date | None) -> bool:
    """True for original 8-Ks (not amendments) that report results (Item 2.02)."""
    if filing.form != "8-K" or EARNINGS_ITEM not in filing.items:
        return False
    if filing.filing_date < start:
        return False
    return end is None or filing.filing_date <= end


def parse_filing_index(html: str) -> list[tuple[str, str]]:
    """Return (document type, link) pairs from a filing's index page."""
    soup = BeautifulSoup(html, "lxml")
    table = soup.find("table", class_="tableFile")
    if table is None:
        return []
    out = []
    for row in table.find_all("tr"):
        cells = row.find_all("td")
        if len(cells) < 4:
            continue
        link = cells[2].find("a")
        doc_type = cells[3].get_text(strip=True).upper()
        if link and link.get("href"):
            href = str(link["href"])
            # Inline XBRL viewer links look like /ix?doc=/Archives/...
            href = href.split("doc=")[-1] if "ix?doc=" in href else href
            out.append((doc_type, href))
    return out


def pick_press_release(documents: list[tuple[str, str]]) -> str | None:
    """Pick the press release: exhibit 99.1 first, then any other 99 exhibit."""
    exhibits = [
        (doc_type, href)
        for doc_type, href in documents
        if doc_type.startswith("EX-99") and href.lower().endswith((".htm", ".html", ".txt"))
    ]
    for preferred in ("EX-99.1", "EX-99.01", "EX-99"):
        for doc_type, href in exhibits:
            if doc_type == preferred:
                return href
    return exhibits[0][1] if exhibits else None


@register_source("sec_edgar")
class SecEdgarSource(DataSource):
    def __init__(self, settings: Settings, client: HttpClient | None = None) -> None:
        super().__init__(settings)
        self.client = client or HttpClient(
            user_agent=settings.sec_user_agent,
            cache_dir=settings.cache_dir,
            requests_per_second=settings.sec_max_requests_per_second,
        )

    def fetch(
        self,
        companies: Sequence[CompanyRef],
        start: date,
        end: date | None,
        known_ids: set[str],
    ) -> Iterator[DocumentRecord]:
        for company in companies:
            try:
                filings = self.list_earnings_filings(company, start, end)
            except Exception:
                log.exception("Could not list filings for %s", company.ticker)
                continue
            log.info("%s: %d earnings filings", company.ticker, len(filings))
            for filing in filings:
                if filing.accession in known_ids:
                    continue
                try:
                    record = self.fetch_press_release(company, filing)
                except Exception:
                    log.exception("Could not fetch %s %s", company.ticker, filing.accession)
                    continue
                if record is not None:
                    yield record

    def list_earnings_filings(
        self, company: CompanyRef, start: date, end: date | None
    ) -> list[Filing]:
        filings: list[Filing] = []
        for cik in (company.cik, *company.former_ciks):
            # The main file changes as new filings arrive, so refresh it hourly.
            url = SUBMISSIONS_URL.format(cik=cik)
            submissions = json.loads(self.client.get_text(url, max_age_seconds=ONE_HOUR))
            filings.extend(parse_filings(submissions["filings"]["recent"], cik))
            for name in older_files_needed(submissions, start):
                older = json.loads(self.client.get_text(SUBMISSIONS_FILE_URL.format(name=name)))
                filings.extend(parse_filings(older, cik))
        return sorted(
            (f for f in filings if is_earnings_filing(f, start, end)), key=lambda f: f.accepted_at
        )

    def fetch_press_release(self, company: CompanyRef, filing: Filing) -> DocumentRecord | None:
        index_url = INDEX_URL.format(
            cik=int(filing.cik or company.cik),
            folder=filing.accession.replace("-", ""),
            accession=filing.accession,
        )
        # Filed documents never change, so cached copies never expire.
        href = pick_press_release(parse_filing_index(self.client.get_text(index_url)))
        if href is None:
            log.info("%s %s: no press release exhibit", company.ticker, filing.accession)
            return None
        url = ARCHIVE_ROOT + href if href.startswith("/") else href
        text = html_to_text(self.client.get(url))
        if len(text) < MIN_TEXT_CHARS:
            log.info("%s %s: press release too short", company.ticker, filing.accession)
            return None
        return DocumentRecord(
            source=self.name,
            external_id=filing.accession,
            doc_type="earnings_release",
            event_kind="earnings",
            published_at=filing.accepted_at,
            text=text,
            ticker=company.ticker,
            url=url,
            title=f"{company.name} earnings release ({filing.filing_date.isoformat()})",
        )

    def close(self) -> None:
        self.client.close()
