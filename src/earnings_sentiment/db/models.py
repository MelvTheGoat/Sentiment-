"""Database tables.

The same models work on SQLite (local) and Postgres (production).
All timestamps are stored in UTC.
"""

from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator[datetime]):
    """Store datetimes as naive UTC and always return them as aware UTC.

    SQLite has no time zone support, so this keeps both databases consistent.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Datetimes must have a time zone before they are saved")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC)


class Base(DeclarativeBase):
    pass


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticker: Mapped[str] = mapped_column(String(16), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    cik: Mapped[str] = mapped_column(String(10), unique=True)
    sector: Mapped[str | None] = mapped_column(String(100))

    events: Mapped[list["Event"]] = relationship(back_populates="company")


class Event(Base):
    """Something that happened at a known time: an earnings release or a Fed decision."""

    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint("kind", "company_id", "event_time", name="uq_event"),
        Index("ix_events_time", "event_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"))
    # "earnings" or "fomc"
    kind: Mapped[str] = mapped_column(String(20))
    # The exact moment the text became public (UTC).
    event_time: Mapped[datetime] = mapped_column(UTCDateTime())
    # When it came out relative to US trading hours:
    # "pre_market", "market_hours", "after_close" or "non_trading_day".
    session: Mapped[str] = mapped_column(String(20))
    title: Mapped[str | None] = mapped_column(String(300))

    company: Mapped[Company | None] = relationship(back_populates="events")
    documents: Mapped[list["Document"]] = relationship(back_populates="event")
    returns: Mapped[list["EventReturn"]] = relationship(back_populates="event")


class Document(Base):
    """One piece of text tied to an event, e.g. a press release or a transcript."""

    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("source", "external_id", name="uq_document_source_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"))
    # Name of the data source that produced it, e.g. "sec_edgar" or "fed".
    source: Mapped[str] = mapped_column(String(40))
    # The source's own id, e.g. the SEC accession number. Used to skip repeats.
    external_id: Mapped[str] = mapped_column(String(120))
    # "earnings_release", "fomc_statement" or "transcript"
    doc_type: Mapped[str] = mapped_column(String(40))
    url: Mapped[str | None] = mapped_column(String(500))
    title: Mapped[str | None] = mapped_column(String(300))
    published_at: Mapped[datetime] = mapped_column(UTCDateTime())
    text: Mapped[str] = mapped_column(Text)
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    event: Mapped[Event] = relationship(back_populates="documents")
    scores: Mapped[list["Score"]] = relationship(back_populates="document")


class Price(Base):
    """Daily prices, adjusted for splits and dividends."""

    __tablename__ = "prices"

    ticker: Mapped[str] = mapped_column(String(16), primary_key=True)
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    open: Mapped[float] = mapped_column(Float)
    high: Mapped[float] = mapped_column(Float)
    low: Mapped[float] = mapped_column(Float)
    close: Mapped[float] = mapped_column(Float)
    volume: Mapped[float | None] = mapped_column(Float)


class Score(Base):
    """The output of one scorer for one document."""

    __tablename__ = "scores"
    __table_args__ = (UniqueConstraint("document_id", "scorer", name="uq_score_doc_scorer"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"))
    # "lm", "finbert" or "llm"
    scorer: Mapped[str] = mapped_column(String(20))
    # Overall tone, from -1 (very negative) to +1 (very positive).
    tone: Mapped[float] = mapped_column(Float)
    positive: Mapped[float] = mapped_column(Float)
    negative: Mapped[float] = mapped_column(Float)
    # Share of uncertain or hedging language.
    uncertainty: Mapped[float] = mapped_column(Float)
    # Tone of forward-looking sentences only (guidance). None if there are none.
    guidance_tone: Mapped[float | None] = mapped_column(Float)
    # Tone minus the same company's tone last quarter. None for the first one.
    tone_change: Mapped[float | None] = mapped_column(Float)
    n_sentences: Mapped[int] = mapped_column(Integer)
    details: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    document: Mapped[Document] = relationship(back_populates="scores")
    highlights: Mapped[list["Highlight"]] = relationship(
        back_populates="score", cascade="all, delete-orphan"
    )


class Highlight(Base):
    """One of the most positive or most negative sentences in a document."""

    __tablename__ = "highlights"

    id: Mapped[int] = mapped_column(primary_key=True)
    score_id: Mapped[int] = mapped_column(ForeignKey("scores.id"))
    # "positive" or "negative"
    kind: Mapped[str] = mapped_column(String(10))
    rank: Mapped[int] = mapped_column(Integer)
    sentence: Mapped[str] = mapped_column(Text)
    value: Mapped[float] = mapped_column(Float)

    score: Mapped[Score] = relationship(back_populates="highlights")


class EventReturn(Base):
    """How the stock moved after an event, compared with the market.

    kind "tradable": starts at the first price you could really trade at.
    kind "reaction": close before the news to close after. Not tradable,
    but shows how big the market's first reaction was.
    """

    __tablename__ = "event_returns"
    __table_args__ = (UniqueConstraint("event_id", "kind", "horizon_days", name="uq_event_return"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"))
    kind: Mapped[str] = mapped_column(String(10))
    horizon_days: Mapped[int] = mapped_column(Integer)
    entry_date: Mapped[date] = mapped_column(Date)
    # "open" or "close" of entry_date
    entry_at: Mapped[str] = mapped_column(String(5))
    exit_date: Mapped[date] = mapped_column(Date)
    stock_return: Mapped[float] = mapped_column(Float)
    market_return: Mapped[float] = mapped_column(Float)
    # Abnormal return: the stock's return minus the market's (SPY) return.
    abnormal_return: Mapped[float] = mapped_column(Float)

    event: Mapped[Event] = relationship(back_populates="returns")
