"""Optional LLM scorer. Off by default.

A large language model reads the whole release and returns its scores as
JSON. It can catch context that word lists miss, but each document is a
paid API call. Turn it on with LLM_SCORER_ENABLED=true and ANTHROPIC_API_KEY.
"""

import json
import logging
from typing import Any

from pydantic import BaseModel, Field

from earnings_sentiment.config import Settings
from earnings_sentiment.scoring.base import (
    DocumentScore,
    Scorer,
    SentenceScore,
    empty_score,
    prepare_sentences,
)

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a careful equity research analyst. You read company \
earnings press releases and central bank statements and rate their language.

Rate only the wording and the facts in the text. Do not use any knowledge of \
what happened to the stock or the economy afterwards.

Return:
- tone: overall tone from -1 (very negative) to 1 (very positive). 0 is neutral. \
Strong results with confident language are positive; misses, cuts, losses and \
defensive language are negative.
- uncertainty: from 0 (very certain, clear language) to 1 (heavily hedged, many \
risks and conditions).
- guidance_tone: tone of statements about the future (outlook, guidance, plans), \
from -1 to 1. Use null if the text says nothing about the future.
- positive_sentences: up to 3 of the most positive sentences, copied exactly.
- negative_sentences: up to 3 of the most negative sentences, copied exactly. \
Use an empty list if there are none."""


class LlmRating(BaseModel):
    tone: float
    uncertainty: float
    guidance_tone: float | None
    positive_sentences: list[str] = Field(default_factory=list)
    negative_sentences: list[str] = Field(default_factory=list)


RATING_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "tone": {"type": "number"},
        "uncertainty": {"type": "number"},
        "guidance_tone": {"anyOf": [{"type": "number"}, {"type": "null"}]},
        "positive_sentences": {"type": "array", "items": {"type": "string"}},
        "negative_sentences": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "tone",
        "uncertainty",
        "guidance_tone",
        "positive_sentences",
        "negative_sentences",
    ],
    "additionalProperties": False,
}


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class LlmDisabledError(RuntimeError):
    pass


class LlmScorer(Scorer):
    name = "llm"
    version = "1"

    def __init__(self, client: Any, model: str, effort: str = "low") -> None:
        self.client = client
        self.model = model
        self.effort = effort

    @classmethod
    def from_settings(cls, settings: Settings) -> "LlmScorer":
        if not settings.llm_scorer_enabled:
            raise LlmDisabledError(
                "The LLM scorer is off. To use it, set LLM_SCORER_ENABLED=true "
                "and ANTHROPIC_API_KEY."
            )
        import anthropic

        return cls(anthropic.Anthropic(), settings.llm_model, settings.llm_effort)

    def score_texts(self, texts: list[str]) -> list[DocumentScore]:
        return [self._score(text) for text in texts]

    def _score(self, text: str) -> DocumentScore:
        sentences = prepare_sentences(text)
        if not sentences:
            return empty_score()
        rating = self._ask("\n".join(sentences))
        highlights = [SentenceScore(s, 1.0, False) for s in rating.positive_sentences[:3]] + [
            SentenceScore(s, -1.0, False) for s in rating.negative_sentences[:3]
        ]
        tone = clamp(rating.tone, -1.0, 1.0)
        return DocumentScore(
            tone=tone,
            positive=max(tone, 0.0),
            negative=max(-tone, 0.0),
            uncertainty=clamp(rating.uncertainty, 0.0, 1.0),
            guidance_tone=(
                None if rating.guidance_tone is None else clamp(rating.guidance_tone, -1.0, 1.0)
            ),
            n_sentences=len(sentences),
            sentences=highlights,
            details={"model": self.model},
        )

    def _ask(self, document: str) -> LlmRating:
        response = self.client.beta.messages.create(
            model=self.model,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": f"<document>\n{document}\n</document>"}],
            output_config={
                "effort": self.effort,
                "format": {"type": "json_schema", "schema": RATING_SCHEMA},
            },
            # If the main model declines a request, let the service retry it on
            # a fallback model in the same call.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if response.stop_reason == "refusal":
            raise RuntimeError("The model declined to score this document")
        if response.stop_reason == "max_tokens":
            raise RuntimeError("The model ran out of output tokens before finishing")
        text = next(block.text for block in response.content if block.type == "text")
        return LlmRating.model_validate(json.loads(text))
