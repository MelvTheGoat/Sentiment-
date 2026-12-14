import json
from types import SimpleNamespace

import pytest

from earnings_sentiment.config import Settings
from earnings_sentiment.scoring.llm import LlmDisabledError, LlmScorer


class FakeMessages:
    def __init__(self, payload, stop_reason="end_turn"):
        self.payload = payload
        self.stop_reason = stop_reason
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        block = SimpleNamespace(type="text", text=json.dumps(self.payload))
        return SimpleNamespace(stop_reason=self.stop_reason, content=[block])


def fake_client(payload, stop_reason="end_turn"):
    messages = FakeMessages(payload, stop_reason)
    return SimpleNamespace(beta=SimpleNamespace(messages=messages)), messages


DOC = "We delivered record revenue in every one of our business segments this year."


def test_llm_scorer_reads_json_and_clamps_values():
    client, messages = fake_client(
        {
            "tone": 1.7,
            "uncertainty": 0.2,
            "guidance_tone": None,
            "positive_sentences": ["We delivered record revenue."],
            "negative_sentences": [],
        }
    )
    score = LlmScorer(client, model="test-model").score_text(DOC)
    assert score.tone == 1.0
    assert score.guidance_tone is None
    assert score.top_sentences("positive")[0].text == "We delivered record revenue."
    call = messages.calls[0]
    assert call["model"] == "test-model"
    assert call["output_config"]["format"]["type"] == "json_schema"


def test_refusal_raises():
    client, _ = fake_client({}, stop_reason="refusal")
    with pytest.raises(RuntimeError, match="declined"):
        LlmScorer(client, model="m").score_text(DOC)


def test_empty_document_makes_no_call():
    client, messages = fake_client({})
    assert LlmScorer(client, model="m").score_text("").n_sentences == 0
    assert messages.calls == []


def test_scorer_is_off_unless_enabled(monkeypatch):
    monkeypatch.delenv("LLM_SCORER_ENABLED", raising=False)
    with pytest.raises(LlmDisabledError):
        LlmScorer.from_settings(Settings(_env_file=None))
