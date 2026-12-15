"""Command line tool. Run `earnings-sentiment --help` to see every command."""

from datetime import date
from typing import Annotated

import typer

from earnings_sentiment.config import get_settings
from earnings_sentiment.db.session import init_db, session_scope
from earnings_sentiment.logging_setup import setup_logging

app = typer.Typer(help="Score earnings releases and Fed statements, and test the signal.")

Start = Annotated[
    str | None, typer.Option(help="First date to collect (YYYY-MM-DD). Default: HISTORY_START.")
]
Tickers = Annotated[
    list[str] | None, typer.Option("--ticker", "-t", help="Limit to these tickers.")
]


@app.callback()
def main() -> None:
    setup_logging(get_settings().log_level)


@app.command("init-db")
def init_db_command() -> None:
    """Create database tables if they do not exist yet."""
    init_db()
    typer.echo("Database ready.")


@app.command()
def backfill(
    source: Annotated[
        list[str] | None,
        typer.Option(
            help="Sources to collect: sec_edgar, fed, transcripts. Default: sec_edgar and fed."
        ),
    ] = None,
    start: Start = None,
    ticker: Tickers = None,
    prices: Annotated[bool, typer.Option(help="Also download daily prices.")] = True,
) -> None:
    """Download companies, documents and prices for the history window."""
    from earnings_sentiment import pipeline

    settings = get_settings()
    first = date.fromisoformat(start or settings.history_start)
    init_db()
    with session_scope() as session:
        added = pipeline.ensure_companies(session, settings)
        typer.echo(f"Companies added: {added}")
        for name in source or ["sec_edgar", "fed"]:
            count = pipeline.collect_documents(session, settings, name, first, tickers=ticker)
            typer.echo(f"{name}: {count} new documents")
        if prices:
            rows = pipeline.collect_prices(session, first)
            typer.echo(f"Price rows saved: {rows}")


@app.command()
def score(
    scorer: Annotated[
        list[str] | None,
        typer.Option(
            help="Scorers to run: lm, finbert, llm. Default: lm and finbert (+llm if on)."
        ),
    ] = None,
    doc_type: Annotated[
        list[str] | None, typer.Option(help="Only these document types, e.g. earnings_release.")
    ] = None,
    limit: Annotated[int | None, typer.Option(help="Score at most this many documents.")] = None,
    rescore: Annotated[bool, typer.Option(help="Score again even if already scored.")] = False,
) -> None:
    """Score documents that have not been scored yet."""
    from earnings_sentiment.scoring.registry import enabled_scorers, get_scorer
    from earnings_sentiment.scoring.runner import score_documents

    settings = get_settings()
    init_db()
    for name in scorer or enabled_scorers(settings):
        cap = limit
        if name == "llm":
            cap = min(limit or settings.llm_max_documents, settings.llm_max_documents)
        with session_scope() as session:
            count = score_documents(
                session, get_scorer(name, settings), doc_type, limit=cap, rescore=rescore
            )
        typer.echo(f"{name}: scored {count} documents")


@app.command()
def evaluate(
    scorer: Annotated[
        list[str] | None, typer.Option(help="Scorers to evaluate. Default: all with scores.")
    ] = None,
    report: Annotated[bool, typer.Option(help="Write docs/results.md and charts.")] = True,
) -> None:
    """Measure how well each scorer predicted returns, and update stored returns."""
    import json

    from earnings_sentiment.evaluation.dataset import update_event_returns
    from earnings_sentiment.evaluation.runner import evaluate as run_evaluation
    from earnings_sentiment.scoring.registry import SCORER_NAMES

    settings = get_settings()
    init_db()
    with session_scope() as session:
        stored = update_event_returns(session)
        typer.echo(f"Stored {stored} event return rows")
        results = run_evaluation(session, list(scorer or SCORER_NAMES), settings.trading_cost_bps)
    out = settings.data_dir / "results.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results.to_dict(), indent=2, default=str))
    typer.echo(f"Saved {out}")
    if report:
        from earnings_sentiment.evaluation.report import write_report

        path = write_report(results)
        typer.echo(f"Wrote {path}")


@app.command()
def prices(start: Start = None) -> None:
    """Download daily prices for every company and SPY."""
    from earnings_sentiment import pipeline

    settings = get_settings()
    init_db()
    with session_scope() as session:
        rows = pipeline.collect_prices(session, date.fromisoformat(start or settings.history_start))
    typer.echo(f"Price rows saved: {rows}")


@app.command()
def update() -> None:
    """Run the daily job once: new filings, prices, scores and returns."""
    from earnings_sentiment.worker import run_once

    report = run_once(get_settings())
    for step, outcome in report.steps.items():
        typer.echo(f"{step}: {outcome}")
    if not report.ok:
        raise typer.Exit(code=1)


@app.command()
def worker() -> None:
    """Run the daily job now and then every day at WORKER_RUN_AT (New York time)."""
    from earnings_sentiment.worker import run_forever

    run_forever(get_settings())


@app.command()
def serve(
    host: Annotated[str, typer.Option(help="Address to listen on.")] = "0.0.0.0",
    port: Annotated[int | None, typer.Option(help="Port. Default: the PORT variable.")] = None,
) -> None:
    """Start the API server."""
    import uvicorn

    settings = get_settings()
    init_db()
    uvicorn.run(
        "earnings_sentiment.api.app:app",
        host=host,
        port=port or settings.port,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )


@app.command("download-models")
def download_models(
    word_list_optional: Annotated[
        bool,
        typer.Option(
            help="Carry on if the word list cannot be downloaded. "
            "The app then downloads it on first use."
        ),
    ] = False,
) -> None:
    """Download FinBERT weights and the word list ahead of time."""
    from earnings_sentiment.scoring.finbert import download_model
    from earnings_sentiment.scoring.lexicon import lexicon_path, load_lexicon

    settings = get_settings()
    download_model(settings)
    try:
        load_lexicon(lexicon_path(settings), settings.lm_dictionary_url)
    except (RuntimeError, OSError) as error:
        if not word_list_optional:
            raise
        typer.echo(f"Word list skipped, will download on first use: {error}", err=True)
    typer.echo("Models ready.")


if __name__ == "__main__":
    app()
