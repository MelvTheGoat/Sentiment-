"""The companies we follow: about 50 large US companies across sectors.

Note: this list is today's large companies. Picking winners after the fact
adds "survivorship bias" (we ignore firms that shrank or disappeared).
The results report says so.
"""

import json
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from earnings_sentiment.db.models import Company
from earnings_sentiment.http import HttpClient

log = logging.getLogger(__name__)

SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
MARKET_BENCHMARK = "SPY"

UNIVERSE: dict[str, str] = {
    # Technology and communication
    "AAPL": "Technology",
    "MSFT": "Technology",
    "NVDA": "Technology",
    "GOOGL": "Communication",
    "META": "Communication",
    "AMZN": "Consumer Discretionary",
    "AVGO": "Technology",
    "ORCL": "Technology",
    "CRM": "Technology",
    "ADBE": "Technology",
    "CSCO": "Technology",
    "INTC": "Technology",
    "AMD": "Technology",
    "QCOM": "Technology",
    "TXN": "Technology",
    "IBM": "Technology",
    # Financials
    "JPM": "Financials",
    "BAC": "Financials",
    "WFC": "Financials",
    "GS": "Financials",
    "MS": "Financials",
    "C": "Financials",
    "V": "Financials",
    "MA": "Financials",
    "AXP": "Financials",
    "BLK": "Financials",
    # Health care
    "JNJ": "Health Care",
    "UNH": "Health Care",
    "PFE": "Health Care",
    "MRK": "Health Care",
    "ABBV": "Health Care",
    "LLY": "Health Care",
    "TMO": "Health Care",
    "ABT": "Health Care",
    # Consumer
    "WMT": "Consumer Staples",
    "PG": "Consumer Staples",
    "KO": "Consumer Staples",
    "PEP": "Consumer Staples",
    "COST": "Consumer Staples",
    "HD": "Consumer Discretionary",
    "MCD": "Consumer Discretionary",
    "NKE": "Consumer Discretionary",
    "DIS": "Communication",
    "SBUX": "Consumer Discretionary",
    # Energy and industrials
    "XOM": "Energy",
    "CVX": "Energy",
    "CAT": "Industrials",
    "HON": "Industrials",
    "UPS": "Industrials",
    "BA": "Industrials",
}


# Companies that moved to a new SEC id. Their older filings sit under the old one.
FORMER_CIKS: dict[str, tuple[str, ...]] = {
    # BlackRock re-registered under a new holding company in October 2024.
    "BLK": ("0001364742",),
    # ExxonMobil moved to a new holding company in 2026.
    "XOM": ("0000034088",),
}


def parse_sec_tickers(raw: str) -> dict[str, tuple[str, str]]:
    """Map ticker -> (10-digit CIK, company name) from SEC's ticker file."""
    out: dict[str, tuple[str, str]] = {}
    for row in json.loads(raw).values():
        ticker = str(row["ticker"]).upper()
        out.setdefault(ticker, (str(row["cik_str"]).zfill(10), str(row["title"])))
    return out


def sync_companies(session: Session, client: HttpClient, tickers: list[str] | None = None) -> int:
    """Add any missing companies from the universe. Return how many were added."""
    lookup = parse_sec_tickers(client.get_text(SEC_TICKERS_URL, max_age_seconds=7 * 86400))
    existing = set(session.scalars(select(Company.ticker)))
    added = 0
    for ticker in tickers or list(UNIVERSE):
        if ticker in existing:
            continue
        if ticker not in lookup:
            log.warning("Ticker %s not found in SEC list, skipping", ticker)
            continue
        cik, name = lookup[ticker]
        session.add(Company(ticker=ticker, cik=cik, name=name, sector=UNIVERSE.get(ticker)))
        added += 1
    session.commit()
    return added
