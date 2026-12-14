"""Turn HTML into clean text and split text into sentences."""

import re
import unicodedata

from bs4 import BeautifulSoup

# Tables where more than this share of characters are digits are financial
# tables. We drop them: they have numbers, not tone.
MAX_TABLE_DIGIT_SHARE = 0.15

_SPACES = re.compile(r"[ \t   ]+")
_BLANK_LINES = re.compile(r"\n\s*\n+")

# Common abbreviations that end with a period but do not end a sentence.
_ABBREVIATIONS = (
    "inc",
    "corp",
    "co",
    "ltd",
    "llc",
    "no",
    "nos",
    "vs",
    "mr",
    "mrs",
    "ms",
    "dr",
    "st",
    "jr",
    "sr",
    "u.s",
    "u.k",
    "e.g",
    "i.e",
    "approx",
    "est",
    "fig",
    "jan",
    "feb",
    "mar",
    "apr",
    "jun",
    "jul",
    "aug",
    "sep",
    "sept",
    "oct",
    "nov",
    "dec",
)
_SENTENCE_END = re.compile(r"(?<=[.!?])[\"')\]]*\s+(?=[\"'(\[]?[A-Z0-9])")


def digit_share(text: str) -> float:
    """Share of non-space characters that are digits."""
    chars = [c for c in text if not c.isspace()]
    if not chars:
        return 0.0
    return sum(c.isdigit() for c in chars) / len(chars)


def html_to_text(html: str | bytes) -> str:
    """Extract readable text from an HTML filing, without number-heavy tables."""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "head", "title", "meta", "noscript"]):
        tag.decompose()
    # Hidden inline XBRL header data is not part of the readable document.
    for tag in soup.find_all(["ix:header"]):
        tag.decompose()
    for table in soup.find_all("table"):
        if digit_share(table.get_text(" ")) > MAX_TABLE_DIGIT_SHARE:
            table.decompose()
    for block in soup.find_all(["p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "table"]):
        block.insert_after("\n")
    return normalize_whitespace(soup.get_text(" "))


def normalize_whitespace(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    lines = [_SPACES.sub(" ", line).strip() for line in text.splitlines()]
    joined = "\n".join(lines)
    return _BLANK_LINES.sub("\n\n", joined).strip()


def _protect_abbreviations(text: str) -> str:
    for abbreviation in _ABBREVIATIONS:
        pattern = re.compile(rf"\b({re.escape(abbreviation)})\.", flags=re.IGNORECASE)
        text = pattern.sub(lambda m: m.group(1) + "<DOT>", text)
    return text


def split_sentences(text: str) -> list[str]:
    """Split text into sentences. Simple rules, no model downloads needed."""
    sentences: list[str] = []
    for paragraph in re.split(r"\n+", text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        protected = _protect_abbreviations(paragraph)
        for piece in _SENTENCE_END.split(protected):
            piece = piece.replace("<DOT>", ".").strip()
            if piece:
                sentences.append(piece)
    return sentences


def is_narrative(sentence: str, min_words: int = 6) -> bool:
    """True for real prose. False for headers, table rows and legal boilerplate fragments."""
    words = re.findall(r"[A-Za-z]{2,}", sentence)
    if len(words) < min_words:
        return False
    return digit_share(sentence) < 0.25


def narrative_sentences(text: str) -> list[str]:
    return [s for s in split_sentences(text) if is_narrative(s)]
