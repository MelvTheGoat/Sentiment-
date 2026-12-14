from earnings_sentiment.text import (
    html_to_text,
    is_narrative,
    narrative_sentences,
    split_sentences,
)


def test_html_to_text_drops_number_tables_and_keeps_prose():
    html = """
    <html><head><title>x</title><style>p{}</style></head><body>
    <p>Revenue grew strongly this quarter.</p>
    <table><tr><td>Revenue</td><td>1,234</td><td>5,678</td></tr>
    <tr><td>Net income</td><td>234</td><td>567</td></tr></table>
    <table><tr><td>We are proud of our team and our customers.</td></tr></table>
    </body></html>
    """
    text = html_to_text(html)
    assert "Revenue grew strongly" in text
    assert "1,234" not in text
    assert "proud of our team" in text
    assert "p{}" not in text


def test_split_sentences_handles_abbreviations():
    text = "Apple Inc. reported results. Revenue rose 5% vs. last year! Margins fell."
    assert split_sentences(text) == [
        "Apple Inc. reported results.",
        "Revenue rose 5% vs. last year!",
        "Margins fell.",
    ]


def test_split_sentences_keeps_decimals_together():
    assert split_sentences("EPS was $1.25 per share. Good.") == [
        "EPS was $1.25 per share.",
        "Good.",
    ]


def test_paragraph_breaks_split_sentences():
    assert split_sentences("Heading\nBody text here.") == ["Heading", "Body text here."]


def test_is_narrative():
    assert is_narrative("We expect demand to remain strong in the coming year.")
    assert not is_narrative("Total revenue 1,234 5,678 9,012 3,456")
    assert not is_narrative("CONTACT:")


def test_narrative_sentences_filters_short_lines():
    text = "Q3 2024\nWe delivered record revenue across all of our product categories."
    assert narrative_sentences(text) == [
        "We delivered record revenue across all of our product categories."
    ]
