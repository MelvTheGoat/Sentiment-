"""The Loughran-McDonald finance word lists.

Tim Loughran and Bill McDonald built word lists for financial text. General
word lists get finance wrong: "liability" or "tax" are not negative in a
10-K. Their lists are the standard simple baseline in finance research.

The lists are free for academic research. Commercial use needs a license
from the authors. We download the file at run time and never commit it.
"""

import csv
import io
import logging
import re
from dataclasses import dataclass
from pathlib import Path

import httpx

from earnings_sentiment.config import Settings

log = logging.getLogger(__name__)

_WORD = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
# A positive word right after one of these is not positive ("not strong").
NEGATIONS = {"not", "no", "never", "neither", "nor", "none", "nobody", "without", "nothing"}
NEGATION_WINDOW = 3


@dataclass(frozen=True)
class Lexicon:
    positive: frozenset[str]
    negative: frozenset[str]
    # "Uncertainty" plus "Weak_Modal" lists: hedging words like may, could, possibly.
    uncertainty: frozenset[str]

    @classmethod
    def from_csv(cls, raw: str) -> "Lexicon":
        reader = csv.DictReader(io.StringIO(raw))
        positive, negative, uncertain = set(), set(), set()
        for row in reader:
            word = row["Word"].strip().lower()
            if _flag(row, "Positive"):
                positive.add(word)
            if _flag(row, "Negative"):
                negative.add(word)
            if _flag(row, "Uncertainty") or _flag(row, "Weak_Modal"):
                uncertain.add(word)
        if not positive or not negative:
            raise ValueError("Word list file has no positive or negative words")
        return cls(frozenset(positive), frozenset(negative), frozenset(uncertain))


def _flag(row: dict[str, str], column: str) -> bool:
    """Columns hold 0 when a word is not in the list, or the year it was added."""
    value = (row.get(column) or "0").strip()
    return value not in {"", "0"}


def tokenize(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text)]


@dataclass(frozen=True)
class Counts:
    words: int
    positive: int
    negative: int
    uncertain: int


def count_words(tokens: list[str], lexicon: Lexicon) -> Counts:
    positive = negative = uncertain = 0
    for index, token in enumerate(tokens):
        if token in lexicon.positive:
            window = tokens[max(0, index - NEGATION_WINDOW) : index]
            if any(word in NEGATIONS for word in window):
                negative += 1
            else:
                positive += 1
        elif token in lexicon.negative:
            negative += 1
        if token in lexicon.uncertainty:
            uncertain += 1
    return Counts(len(tokens), positive, negative, uncertain)


def lexicon_path(settings: Settings) -> Path:
    """Kept next to the model weights, so a Docker image can ship with it."""
    return settings.model_dir / "loughran_mcdonald.csv"


def load_lexicon(cache_path: Path, url: str) -> Lexicon:
    """Read the word list from disk, downloading it first if needed."""
    if not cache_path.exists():
        log.info("Downloading Loughran-McDonald word list")
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        response = httpx.get(url, follow_redirects=True, timeout=120)
        response.raise_for_status()
        cache_path.write_bytes(response.content)
    return Lexicon.from_csv(cache_path.read_text(encoding="utf-8", errors="replace"))
