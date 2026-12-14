"""Daily worker: keep the data, scores and scorecard up to date.

Each run:
1. Look for new SEC filings and Fed statements.
2. Refresh daily prices.
3. Score anything new.
4. Fill in returns for events whose holding window has now passed.

Run it as a long-lived process (`earnings-sentiment worker`), or once from a
scheduler such as cron (`earnings-sentiment update`).
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from earnings_sentiment import pipeline
from earnings_sentiment.config import Settings
from earnings_sentiment.db.models import Document
from earnings_sentiment.db.session import init_db, session_scope
from earnings_sentiment.evaluation.dataset import update_event_returns
from earnings_sentiment.market_time import NEW_YORK
from earnings_sentiment.scoring.registry import enabled_scorers, get_scorer
from earnings_sentiment.scoring.runner import score_documents

log = logging.getLogger(__name__)

# Look this far back for filings on each run, so a few missed days are caught up.
LOOKBACK = timedelta(days=14)


@dataclass
class RunReport:
    started: datetime
    steps: dict[str, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return all(not value.startswith("failed") for value in self.steps.values())


def collection_start(session: Session, settings: Settings) -> date:
    """Start a little before the newest stored document, or at the history start."""
    newest = session.scalar(select(func.max(Document.published_at)))
    if newest is None:
        return date.fromisoformat(settings.history_start)
    return (newest - LOOKBACK).date()


def _step(report: RunReport, name: str, action: Callable[[], object]) -> None:
    try:
        result = action()
        report.steps[name] = f"ok ({result})"
    except Exception as error:  # keep going: one failed step should not stop the rest
        log.exception("Step %s failed", name)
        report.steps[name] = f"failed: {error}"


def run_once(settings: Settings) -> RunReport:
    report = RunReport(started=datetime.now(NEW_YORK))
    init_db()
    with session_scope() as session:
        start = collection_start(session, settings)
        _step(report, "companies", lambda: pipeline.ensure_companies(session, settings))
        for source in ("sec_edgar", "fed"):
            _step(
                report,
                source,
                lambda source=source: pipeline.collect_documents(session, settings, source, start),
            )
        _step(
            report,
            "prices",
            lambda: pipeline.collect_prices(session, date.fromisoformat(settings.history_start)),
        )
        for name in enabled_scorers(settings):
            cap = settings.llm_max_documents if name == "llm" else None
            _step(
                report,
                f"score_{name}",
                lambda name=name, cap=cap: score_documents(
                    session, get_scorer(name, settings), limit=cap
                ),
            )
        _step(report, "returns", lambda: update_event_returns(session))
    for name, outcome in report.steps.items():
        log.info("%s: %s", name, outcome)
    return report


def next_run_time(now: datetime, run_at: str) -> datetime:
    """The next time of day `run_at` (HH:MM, New York time) after `now`."""
    hour, minute = (int(part) for part in run_at.split(":"))
    local = now.astimezone(NEW_YORK)
    candidate = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if candidate <= local:
        candidate = (local + timedelta(days=1)).replace(
            hour=hour, minute=minute, second=0, microsecond=0
        )
    return candidate


def run_forever(
    settings: Settings,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], datetime] = lambda: datetime.now(NEW_YORK),
    max_runs: int | None = None,
) -> None:
    """Run once at start, then every day at WORKER_RUN_AT (New York time)."""
    runs = 0
    while True:
        run_once(settings)
        runs += 1
        if max_runs is not None and runs >= max_runs:
            return
        wake = next_run_time(clock(), settings.worker_run_at)
        log.info("Next run at %s", wake.isoformat())
        sleep(max(0.0, (wake - clock()).total_seconds()))
