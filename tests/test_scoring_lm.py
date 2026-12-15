import httpx
import pytest

from earnings_sentiment.scoring.base import (
    is_boilerplate,
    is_forward_looking,
    prepare_sentences,
    strip_legal_section,
)
from earnings_sentiment.scoring.lexicon import Lexicon, count_words, load_lexicon, tokenize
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


GOOD_CSV = "Word,Positive,Negative,Uncertainty,Weak_Modal\nSTRONG,2009,0,0,0\nWEAK,0,2009,0,0\n"


def _response(body: str, status: int = 200) -> httpx.Response:
    return httpx.Response(status, text=body, request=httpx.Request("GET", "https://example.com"))


def test_bad_download_is_retried_and_not_cached(tmp_path):
    replies = [_response("<html>quota exceeded</html>"), _response("", 503), _response(GOOD_CSV)]
    waits: list[float] = []
    path = tmp_path / "lm.csv"
    lexicon = load_lexicon(
        path, "https://example.com", get=lambda _: replies.pop(0), sleep=waits.append
    )
    assert lexicon.positive == {"strong"}
    assert waits == [5.0, 10.0]
    assert "STRONG" in path.read_text()


def test_download_gives_up_without_caching_bad_file(tmp_path):
    path = tmp_path / "lm.csv"
    with pytest.raises(RuntimeError, match="Could not download"):
        load_lexicon(
            path,
            "https://example.com",
            get=lambda _: _response("<html></html>"),
            sleep=lambda _: None,
        )
    assert not path.exists()


def test_word_list_can_come_from_a_local_file(tmp_path):
    source = tmp_path / "my_copy.csv"
    source.write_text(GOOD_CSV)
    cache = tmp_path / "cache" / "lm.csv"
    lexicon = load_lexicon(cache, str(source))
    assert lexicon.negative == {"weak"}
    assert cache.exists()
