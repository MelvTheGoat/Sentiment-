"""The common interface every text source follows.

To add a new source (for example earnings-call transcripts):
1. Subclass DataSource and implement `fetch`.
2. Decorate the class with @register_source("your_name").
3. Import the module in `earnings_sentiment/sources/registry.py`.
Then run `earnings-sentiment backfill --source your_name`.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime

from earnings_sentiment.config import Settings


@dataclass(frozen=True)
class CompanyRef:
    ticker: str
    cik: str
    name: str
    # Older SEC ids, for companies that re-registered (e.g. after a merger).
    former_ciks: tuple[str, ...] = ()


@dataclass(frozen=True)
class DocumentRecord:
    """One document, ready to be saved."""

    source: str
    external_id: str
    doc_type: str
    # "earnings" or "fomc": the kind of event this document belongs to.
    event_kind: str
    published_at: datetime
    text: str
    ticker: str | None = None
    url: str | None = None
    title: str | None = None

    def __post_init__(self) -> None:
        if self.published_at.tzinfo is None:
            raise ValueError("published_at must have a time zone")


class DataSource(ABC):
    """Base class for text sources."""

    name: str = ""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @abstractmethod
    def fetch(
        self,
        companies: Sequence[CompanyRef],
        start: date,
        end: date | None,
        known_ids: set[str],
    ) -> Iterator[DocumentRecord]:
        """Yield new documents published between start and end.

        Skip any document whose external_id is in `known_ids`: it is already stored.
        Sources that are not about companies (like the Fed) can ignore `companies`.
        """

    def close(self) -> None:  # noqa: B027 - optional hook for subclasses
        """Free network connections and other resources."""


_REGISTRY: dict[str, type[DataSource]] = {}


def register_source(name: str) -> Callable[[type[DataSource]], type[DataSource]]:
    def decorator(cls: type[DataSource]) -> type[DataSource]:
        cls.name = name
        _REGISTRY[name] = cls
        return cls

    return decorator


def available_sources() -> list[str]:
    from earnings_sentiment.sources import registry  # noqa: F401 - loads built-in sources

    return sorted(_REGISTRY)


def get_source(name: str, settings: Settings) -> DataSource:
    available = available_sources()
    if name not in _REGISTRY:
        raise KeyError(f"Unknown source {name!r}. Choose from: {', '.join(available)}")
    return _REGISTRY[name](settings)
