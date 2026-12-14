"""Baseline scorer: count Loughran-McDonald positive, negative and uncertain words."""

from earnings_sentiment.config import Settings
from earnings_sentiment.scoring.base import (
    DocumentScore,
    Scorer,
    SentenceScore,
    empty_score,
    is_forward_looking,
    prepare_sentences,
)
from earnings_sentiment.scoring.lexicon import (
    Counts,
    Lexicon,
    count_words,
    lexicon_path,
    load_lexicon,
    tokenize,
)


def net_tone(positive: int, negative: int) -> float:
    """(positive - negative) / (positive + negative), or 0 if there are none."""
    total = positive + negative
    return (positive - negative) / total if total else 0.0


class LoughranMcDonaldScorer(Scorer):
    name = "lm"
    version = "1"

    def __init__(self, lexicon: Lexicon) -> None:
        self.lexicon = lexicon

    @classmethod
    def from_settings(cls, settings: Settings) -> "LoughranMcDonaldScorer":
        path = lexicon_path(settings)
        return cls(load_lexicon(path, settings.lm_dictionary_url))

    def score_texts(self, texts: list[str]) -> list[DocumentScore]:
        return [self._score(text) for text in texts]

    def _score(self, text: str) -> DocumentScore:
        sentences = prepare_sentences(text)
        if not sentences:
            return empty_score()
        scored: list[SentenceScore] = []
        totals = Counts(0, 0, 0, 0)
        forward = Counts(0, 0, 0, 0)
        for sentence in sentences:
            counts = count_words(tokenize(sentence), self.lexicon)
            looking_ahead = is_forward_looking(sentence)
            scored.append(
                SentenceScore(sentence, net_tone(counts.positive, counts.negative), looking_ahead)
            )
            totals = _add(totals, counts)
            if looking_ahead:
                forward = _add(forward, counts)
        words = max(totals.words, 1)
        return DocumentScore(
            tone=net_tone(totals.positive, totals.negative),
            positive=totals.positive / words,
            negative=totals.negative / words,
            uncertainty=totals.uncertain / words,
            guidance_tone=(
                net_tone(forward.positive, forward.negative)
                if forward.positive + forward.negative
                else None
            ),
            n_sentences=len(sentences),
            sentences=scored,
            details={"words": totals.words},
        )


def _add(a: Counts, b: Counts) -> Counts:
    return Counts(
        a.words + b.words,
        a.positive + b.positive,
        a.negative + b.negative,
        a.uncertain + b.uncertain,
    )
