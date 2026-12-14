"""The common interface for every scorer, plus shared text helpers.

Every scorer turns a document into a DocumentScore with the same fields:
- tone: overall tone from -1 (very negative) to +1 (very positive)
- positive / negative: how much positive and negative language there is
- uncertainty: share of uncertain or hedging words ("may", "could", "risk")
- guidance_tone: tone of forward-looking sentences only (the company's outlook)
"""

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from earnings_sentiment.text import narrative_sentences

# Sentences about the future: the company's outlook or guidance.
_FORWARD = re.compile(
    r"\b(expect|expects|expected|expecting|anticipate|anticipates|outlook|guidance|"
    r"forecast|forecasts|project|projects|projected|intend|intends|plan|plans|"
    r"will|going forward|next quarter|coming (?:quarter|year|months)|"
    r"full[- ]year|fiscal (?:year )?20\d\d|remainder of (?:the )?year|target|targets)\b",
    re.IGNORECASE,
)

# Legal boilerplate. These sentences are full of risk words but say nothing
# about how the quarter went, so we drop them before scoring.
_BOILERPLATE = re.compile(
    r"forward[- ]looking statement|safe harbor|private securities litigation reform act|"
    r"undertakes? no (?:obligation|duty)|actual results (?:could|may|might) differ|"
    r"risks and uncertainties|form 10-[kq]|annual report on form|"
    r"non-gaap (?:financial )?measures? (?:should|are not|is not|does not)|"
    r"reconciliation of (?:gaap|non-gaap)|is not intended to be a substitute|"
    r"webcast|conference call|investor relations|press release (?:is|was) furnished",
    re.IGNORECASE,
)

# A heading that starts the legal section at the end of a press release.
_BOILERPLATE_HEADING = re.compile(
    r"^(cautionary (?:statement|note|language)|forward[- ]looking (?:statements|information)|"
    r"safe harbor|about non-gaap|non-gaap financial measures|use of non-gaap)",
    re.IGNORECASE,
)

MAX_SENTENCES = 400


def is_forward_looking(sentence: str) -> bool:
    return bool(_FORWARD.search(sentence))


def is_boilerplate(sentence: str) -> bool:
    return bool(_BOILERPLATE.search(sentence))


def strip_legal_section(text: str) -> str:
    """Cut the text at a legal heading if it is in the second half of the document."""
    position = 0
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if (
            position > len(text) / 2
            and len(stripped) < 100
            and _BOILERPLATE_HEADING.match(stripped)
        ):
            return text[:position]
        position += len(line)
    return text


def prepare_sentences(text: str, limit: int = MAX_SENTENCES) -> list[str]:
    """The sentences every scorer reads: real prose, no legal boilerplate."""
    sentences = [s for s in narrative_sentences(strip_legal_section(text)) if not is_boilerplate(s)]
    return sentences[:limit]


@dataclass
class SentenceScore:
    text: str
    # From -1 (negative) to +1 (positive).
    score: float
    forward_looking: bool


@dataclass
class DocumentScore:
    tone: float
    positive: float
    negative: float
    uncertainty: float
    guidance_tone: float | None
    n_sentences: int
    sentences: list[SentenceScore] = field(default_factory=list)
    details: dict = field(default_factory=dict)

    def top_sentences(self, kind: str, count: int = 3) -> list[SentenceScore]:
        """The most positive (kind="positive") or most negative sentences."""
        if kind == "positive":
            ranked = sorted(self.sentences, key=lambda s: s.score, reverse=True)
            return [s for s in ranked if s.score > 0][:count]
        ranked = sorted(self.sentences, key=lambda s: s.score)
        return [s for s in ranked if s.score < 0][:count]


def empty_score() -> DocumentScore:
    return DocumentScore(
        tone=0.0, positive=0.0, negative=0.0, uncertainty=0.0, guidance_tone=None, n_sentences=0
    )


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


class Scorer(ABC):
    """Base class for scorers. Subclasses set `name` and implement `score_texts`."""

    name: str = ""
    # Bump this when scoring logic changes, so old scores can be redone.
    version: str = "1"

    @abstractmethod
    def score_texts(self, texts: list[str]) -> list[DocumentScore]:
        """Score many documents at once (lets model-based scorers batch work)."""

    def score_text(self, text: str) -> DocumentScore:
        return self.score_texts([text])[0]
