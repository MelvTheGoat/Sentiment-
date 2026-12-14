import pytest

from earnings_sentiment.scoring.finbert import FinBertScorer
from earnings_sentiment.scoring.lexicon import Lexicon


def fake_predictor(sentences):
    """Positive if the sentence says "record", negative if it says "loss"."""
    out = []
    for s in sentences:
        if "record" in s:
            out.append((0.9, 0.05, 0.05))
        elif "loss" in s:
            out.append((0.1, 0.8, 0.1))
        else:
            out.append((0.1, 0.1, 0.8))
    return out


DOC = (
    "We delivered record revenue in every one of our business segments.\n"
    "The company booked a loss on the sale of its older equipment business.\n"
    "We expect demand to stay about the same over the coming year overall."
)


def test_sentence_scores_are_combined_per_document():
    score = FinBertScorer(fake_predictor).score_text(DOC)
    assert score.n_sentences == 3
    assert score.tone == pytest.approx(((0.85) + (-0.7) + 0.0) / 3)
    assert score.positive == pytest.approx((0.9 + 0.1 + 0.1) / 3)
    assert score.guidance_tone == pytest.approx(0.0)
    assert score.top_sentences("positive")[0].text.startswith("We delivered record")
    assert score.top_sentences("negative")[0].text.startswith("The company booked a loss")


def test_many_documents_are_split_back_correctly():
    scorer = FinBertScorer(fake_predictor)
    good = "We delivered record revenue in every one of our business segments."
    bad = "The company booked a loss on the sale of its older equipment business."
    scores = scorer.score_texts([good, "", bad])
    assert scores[0].tone > 0
    assert scores[1].n_sentences == 0
    assert scores[2].tone < 0


def test_uncertainty_uses_lexicon_when_given():
    lexicon = Lexicon.from_csv(
        "Word,Negative,Positive,Uncertainty,Weak_Modal\nLOSS,2009,0,0,0\nGOOD,0,2009,0,0\n"
        "ABOUT,0,0,2009,0\n"
    )
    score = FinBertScorer(fake_predictor, lexicon).score_text(DOC)
    assert score.uncertainty > 0
    assert FinBertScorer(fake_predictor).score_text(DOC).uncertainty == 0
