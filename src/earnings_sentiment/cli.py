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


if __name__ == "__main__":
    app()
