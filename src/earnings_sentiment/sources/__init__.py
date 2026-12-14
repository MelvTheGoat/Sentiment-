"""Data sources. Each one turns an outside website or folder into DocumentRecords."""

from earnings_sentiment.sources.base import (
    CompanyRef,
    DataSource,
    DocumentRecord,
    available_sources,
    get_source,
    register_source,
)

__all__ = [
    "CompanyRef",
    "DataSource",
    "DocumentRecord",
    "available_sources",
    "get_source",
    "register_source",
]
