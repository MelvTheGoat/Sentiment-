import pytest

from earnings_sentiment.scoring.base import (
    is_boilerplate,
    is_forward_looking,
    prepare_sentences,
    strip_legal_section,
)
from earnings_sentiment.scoring.lexicon import Lexicon, count_words, tokenize
from earnings_sentiment.scoring.lm import LoughranMcDonaldScorer, net_tone

CSV = """Word,Seq_num,Negative,Positive,Uncertainty,Weak_Modal
STRONG,1,0,2009,0,0
RECORD,2,0,2009,0,0
DECLINE,3,2009,0,0,0
WEAK,4,2009,0,0,0
MAY,5,0,0,0,2009
UNCERTAIN,6,2009,0,2009,0
GROWTH,7,0,0,0,0
"""


@pytest.fixture
def lexicon():
    return Lexicon.from_csv(CSV)


def test_lexicon_reads_flags(lexicon):
    assert lexicon.positive == {"strong", "record"}
    assert lexicon.negative == {"decline", "weak", "uncertain"}
    assert lexicon.uncertainty == {"may", "uncertain"}


def test_negation_flips_positive_words(lexicon):
    counts = count_words(tokenize("results were not strong this quarter"), lexicon)
    assert (counts.positive, counts.negative) == (0, 1)


def test_net_tone():
    assert net_tone(3, 1) == 0.5
    assert net_tone(0, 0) == 0.0


def test_scorer_on_simple_document(lexicon):
    text = (
        "We delivered record revenue and strong margins across the business this quarter.\n"
        "Sales in one region saw a decline because demand was weak during the period.\n"
        "We expect results may stay uncertain in the coming quarter for the industry."
    )
    score = LoughranMcDonaldScorer(lexicon).score_text(text)
    assert score.n_sentences == 3
    # 2 positive (record, strong), 3 negative (decline, weak, uncertain)
    assert score.tone == pytest.approx(-1 / 5)
    assert score.uncertainty > 0
    # Only the last sentence looks ahead: 0 positive, 1 negative.
    assert score.guidance_tone == -1.0
    assert score.top_sentences("positive")[0].text.startswith("We delivered record")
    assert score.top_sentences("negative")[0].score == -1.0


def test_empty_document_scores_zero(lexicon):
    score = LoughranMcDonaldScorer(lexicon).score_text("")
    assert score.n_sentences == 0
    assert score.guidance_tone is None


def test_boilerplate_is_dropped():
    assert is_boilerplate(
        "This press release contains forward-looking statements within the meaning of the act."
    )
    assert not is_boilerplate("Revenue grew 10 percent compared with last year in every region.")


def test_forward_looking_detection():
    assert is_forward_looking("For the full year we now expect revenue growth of about 8 percent.")
    assert not is_forward_looking(
        "Revenue grew 10 percent compared with the same quarter last year."
    )


def test_legal_section_at_the_end_is_cut():
    body = "Revenue grew strongly in the quarter across all of our segments today.\n" * 5
    text = body + "Forward-Looking Statements\nThis release has risks and uncertainties galore."
    assert "galore" not in strip_legal_section(text)
    # A legal heading near the top is not treated as the end section.
    early = "Forward-Looking Statements\n" + body
    assert strip_legal_section(early) == early


def test_prepare_sentences_filters_noise():
    text = "Q3 2024\nWe delivered record revenue across all of our product categories this year."
    assert prepare_sentences(text) == [
        "We delivered record revenue across all of our product categories this year."
    ]
