"""Response shapes. These become the OpenAPI schema the website is built from."""

from datetime import date, datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")

EventKind = Literal["earnings", "fomc"]
ScorerName = Literal["lm", "finbert", "llm"]
SignalSide = Literal["long", "short", "neutral"]


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Health(ApiModel):
    status: Literal["ok", "degraded"]
    version: str
    database: bool = Field(description="True if the database answered.")
    companies: int
    events: int
    documents: int
    latest_event_time: datetime | None = Field(description="Newest event in the database.")


class Company(ApiModel):
    id: int
    ticker: str
    name: str
    cik: str
    sector: str | None
    event_count: int = 0
    latest_event_time: datetime | None = None


class Highlight(ApiModel):
    kind: Literal["positive", "negative"]
    rank: int
    sentence: str
    value: float = Field(description="Sentence score from -1 (negative) to +1 (positive).")


class ScoreSummary(ApiModel):
    scorer: ScorerName
    tone: float = Field(description="Overall tone from -1 (negative) to +1 (positive).")
    tone_change: float | None = Field(description="Tone minus the same company's last quarter.")
    guidance_tone: float | None = Field(description="Tone of forward-looking sentences.")
    uncertainty: float = Field(description="Share of uncertain or hedging language.")


class ScoreDetail(ScoreSummary):
    positive: float
    negative: float
    n_sentences: int
    document_id: int
    highlights: list[Highlight]


class EventReturn(ApiModel):
    kind: Literal["tradable", "reaction"] = Field(
        description="tradable: from the first open after the news. "
        "reaction: from the last close before the news (not tradable)."
    )
    horizon_days: int
    entry_date: date
    entry_at: Literal["open", "close"]
    exit_date: date
    stock_return: float
    market_return: float
    abnormal_return: float = Field(description="Stock return minus market (SPY) return.")


class CompanyRef(ApiModel):
    id: int
    ticker: str
    name: str
    sector: str | None


class EventSummary(ApiModel):
    id: int
    kind: EventKind
    event_time: datetime = Field(description="When the text became public (UTC).")
    session: Literal["pre_market", "market_hours", "after_close", "non_trading_day"]
    title: str | None
    company: CompanyRef | None = Field(description="Empty for Fed statements.")
    score: ScoreSummary | None = Field(description="Score from the requested scorer, if any.")


class Document(ApiModel):
    id: int
    source: str
    doc_type: str
    title: str | None
    url: str | None
    published_at: datetime
    n_chars: int


class EventDetail(EventSummary):
    documents: list[Document]
    scores: list[ScoreDetail]
    returns: list[EventReturn]


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int = Field(description="Matching items across all pages.")
    limit: int
    offset: int


class Signal(ApiModel):
    event: EventSummary
    feature: Literal["tone", "tone_change"]
    value: float
    percentile: float = Field(
        description="Share of earlier scores at or below this one (0 to 1). "
        "Only scores published before this event are used."
    )
    side: SignalSide = Field(description="long if in the top 20%, short if in the bottom 20%.")
    history_size: int


class SignalList(BaseModel):
    scorer: ScorerName
    feature: Literal["tone", "tone_change"]
    as_of: datetime
    items: list[Signal]


class IcStat(BaseModel):
    ic: float | None = Field(description="Rank correlation between score and later return.")
    t_stat: float | None
    n_obs: int


class ScorerPerformance(BaseModel):
    scorer: ScorerName
    feature: Literal["tone", "tone_change"]
    events_with_returns: int
    tradable_3d: IcStat
    reaction_1d: IcStat
    last_4_quarters_tradable_3d: IcStat
    quintile_returns_3d: list[float | None] = Field(
        description="Average tradable 3-day abnormal return per score group, lowest to highest."
    )
    top_minus_bottom_3d: float | None


class RecentOutcome(BaseModel):
    event_id: int
    ticker: str
    event_time: datetime
    tone: float
    side: SignalSide
    abnormal_return_3d: float | None


class Performance(BaseModel):
    as_of: datetime
    horizon_note: str
    scorers: list[ScorerPerformance]
    recent: list[RecentOutcome] = Field(description="Latest signals and how they turned out.")
