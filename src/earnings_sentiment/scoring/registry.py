"""Build scorers by name."""

from earnings_sentiment.config import Settings
from earnings_sentiment.scoring.base import Scorer

SCORER_NAMES = ("lm", "finbert", "llm")


def enabled_scorers(settings: Settings) -> list[str]:
    """Scorers that run by default. The LLM scorer only runs when switched on."""
    names = ["lm", "finbert"]
    if settings.llm_scorer_enabled:
        names.append("llm")
    return names


def get_scorer(name: str, settings: Settings) -> Scorer:
    if name == "lm":
        from earnings_sentiment.scoring.lm import LoughranMcDonaldScorer

        return LoughranMcDonaldScorer.from_settings(settings)
    if name == "finbert":
        from earnings_sentiment.scoring.finbert import FinBertScorer

        return FinBertScorer.from_settings(settings)
    if name == "llm":
        from earnings_sentiment.scoring.llm import LlmScorer

        return LlmScorer.from_settings(settings)
    raise KeyError(f"Unknown scorer {name!r}. Choose from: {', '.join(SCORER_NAMES)}")
