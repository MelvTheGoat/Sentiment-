"""Earnings-call transcripts from a local folder.

This is a simple example of a plug-in source. Many transcript providers are
paid, so none is built in. Put text files in TRANSCRIPTS_DIR (default
data/transcripts) named like:

    AAPL_2024-08-01T21-00.txt     (ticker, then New York date and time of the call)

Then run: earnings-sentiment backfill --source transcripts
Each transcript joins the matching earnings event if one exists within two days.
"""

import logging
import re
from collections.abc import Iterator, Sequence
from datetime import date, datetime
from pathlib import Path

from earnings_sentiment.market_time import NEW_YORK
from earnings_sentiment.sources.base import (
    CompanyRef,
    DataSource,
    DocumentRecord,
    register_source,
)
from earnings_sentiment.text import normalize_whitespace

log = logging.getLogger(__name__)

FILE_NAME = re.compile(r"^(?P<ticker>[A-Z.]+)_(?P<when>\d{4}-\d{2}-\d{2}T\d{2}-\d{2})\.txt$")


def parse_file_name(name: str) -> tuple[str, datetime] | None:
    match = FILE_NAME.match(name)
    if match is None:
        return None
    when = datetime.strptime(match.group("when"), "%Y-%m-%dT%H-%M").replace(tzinfo=NEW_YORK)
    return match.group("ticker"), when


@register_source("transcripts")
class LocalTranscriptSource(DataSource):
    @property
    def folder(self) -> Path:
        return self.settings.data_dir / "transcripts"

    def fetch(
        self,
        companies: Sequence[CompanyRef],
        start: date,
        end: date | None,
        known_ids: set[str],
    ) -> Iterator[DocumentRecord]:
        if not self.folder.exists():
            log.info("No transcripts folder at %s", self.folder)
            return
        wanted = {c.ticker for c in companies}
        for path in sorted(self.folder.glob("*.txt")):
            parsed = parse_file_name(path.name)
            if parsed is None:
                log.warning("Skipping %s: name does not match TICKER_YYYY-MM-DDTHH-MM.txt", path)
                continue
            ticker, when = parsed
            if ticker not in wanted or path.stem in known_ids:
                continue
            if when.date() < start or (end is not None and when.date() > end):
                continue
            yield DocumentRecord(
                source=self.name,
                external_id=path.stem,
                doc_type="transcript",
                event_kind="earnings",
                published_at=when,
                text=normalize_whitespace(path.read_text(encoding="utf-8", errors="replace")),
                ticker=ticker,
                title=f"{ticker} earnings call transcript",
            )
