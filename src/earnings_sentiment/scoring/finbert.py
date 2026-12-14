"""FinBERT scorer: a language model trained on financial news.

FinBERT (ProsusAI/finbert) reads one sentence at a time and gives three
probabilities: positive, negative and neutral. We score every sentence and
then average them into one score per document. It runs on a normal CPU.
"""

import logging
from collections.abc import Callable
from pathlib import Path

from earnings_sentiment.config import Settings
from earnings_sentiment.scoring.base import (
    DocumentScore,
    Scorer,
    SentenceScore,
    empty_score,
    is_forward_looking,
    mean,
    prepare_sentences,
)
from earnings_sentiment.scoring.lexicon import Lexicon, count_words, load_lexicon, tokenize

log = logging.getLogger(__name__)

# Takes sentences, returns (p_positive, p_negative, p_neutral) for each.
Predictor = Callable[[list[str]], list[tuple[float, float, float]]]
MAX_TOKENS = 256


class TransformerPredictor:
    """Runs the FinBERT model with PyTorch on the CPU."""

    def __init__(self, model_name: str, cache_dir: Path, batch_size: int = 32) -> None:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self._torch = torch
        self.batch_size = batch_size
        self.tokenizer = AutoTokenizer.from_pretrained(model_name, cache_dir=cache_dir)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            model_name, cache_dir=cache_dir
        )
        self.model.eval()
        labels = {name.lower(): idx for idx, name in self.model.config.id2label.items()}
        self.order = [labels["positive"], labels["negative"], labels["neutral"]]

    def __call__(self, sentences: list[str]) -> list[tuple[float, float, float]]:
        # Sorting by length makes batches with similar lengths, which is much faster.
        order = sorted(range(len(sentences)), key=lambda i: len(sentences[i]))
        results: list[tuple[float, float, float]] = [(0.0, 0.0, 1.0)] * len(sentences)
        with self._torch.inference_mode():
            for start in range(0, len(order), self.batch_size):
                batch_ids = order[start : start + self.batch_size]
                inputs = self.tokenizer(
                    [sentences[i] for i in batch_ids],
                    padding=True,
                    truncation=True,
                    max_length=MAX_TOKENS,
                    return_tensors="pt",
                )
                probs = self._torch.softmax(self.model(**inputs).logits, dim=-1).tolist()
                for i, row in zip(batch_ids, probs, strict=True):
                    results[i] = (row[self.order[0]], row[self.order[1]], row[self.order[2]])
        return results


def download_model(settings: Settings) -> None:
    """Fetch the model weights ahead of time (used when building the Docker image)."""
    TransformerPredictor(settings.finbert_model, settings.model_dir)


class FinBertScorer(Scorer):
    name = "finbert"
    version = "1"

    def __init__(self, predictor: Predictor, lexicon: Lexicon | None = None) -> None:
        self.predict = predictor
        # FinBERT has no "uncertain" label, so hedging is measured with the
        # Loughran-McDonald uncertainty words when they are available.
        self.lexicon = lexicon

    @classmethod
    def from_settings(cls, settings: Settings) -> "FinBertScorer":
        predictor = TransformerPredictor(
            settings.finbert_model, settings.model_dir, settings.finbert_batch_size
        )
        lexicon = load_lexicon(
            settings.data_dir / "lexicons" / "loughran_mcdonald.csv", settings.lm_dictionary_url
        )
        return cls(predictor, lexicon)

    def score_texts(self, texts: list[str]) -> list[DocumentScore]:
        # Score all sentences from all documents in one go, then split them back.
        per_doc = [prepare_sentences(text) for text in texts]
        flat = [s for sentences in per_doc for s in sentences]
        probs = self.predict(flat) if flat else []
        out = []
        position = 0
        for sentences in per_doc:
            chunk = probs[position : position + len(sentences)]
            position += len(sentences)
            out.append(self._combine(sentences, chunk))
        return out

    def _combine(
        self, sentences: list[str], probs: list[tuple[float, float, float]]
    ) -> DocumentScore:
        if not sentences:
            return empty_score()
        scored = [
            SentenceScore(text, pos - neg, is_forward_looking(text))
            for text, (pos, neg, _neutral) in zip(sentences, probs, strict=True)
        ]
        forward = [s.score for s in scored if s.forward_looking]
        return DocumentScore(
            tone=mean([s.score for s in scored]) or 0.0,
            positive=mean([p[0] for p in probs]) or 0.0,
            negative=mean([p[1] for p in probs]) or 0.0,
            uncertainty=self._uncertainty(sentences),
            guidance_tone=mean(forward),
            n_sentences=len(sentences),
            sentences=scored,
            details={
                "share_positive_sentences": sum(p[0] > 0.5 for p in probs) / len(probs),
                "share_negative_sentences": sum(p[1] > 0.5 for p in probs) / len(probs),
            },
        )

    def _uncertainty(self, sentences: list[str]) -> float:
        if self.lexicon is None:
            return 0.0
        tokens = [t for s in sentences for t in tokenize(s)]
        return count_words(tokens, self.lexicon).uncertain / max(len(tokens), 1)
