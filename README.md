# earnings-sentiment

Read company earnings releases and Federal Reserve statements. Score how
positive, negative or uncertain the language is. Then test if that score
predicts how the stock moves next.

> Status: early build. This README is a skeleton and will grow with each phase.

## What it does

1. **Collect** earnings press releases (from SEC filings), Fed statements and
   daily stock prices.
2. **Score** the text with three methods: a finance word list, a finance
   language model (FinBERT) and an optional large language model.
3. **Test** whether the score predicts the stock's move in the days after the
   release.
4. **Serve** the results through an API, so a website can show them.

## Project layout

```
src/earnings_sentiment/   Python package: data, scoring, evaluation, API
tests/                    Automated tests
docs/                     Results, deploy guide and build notes
frontend/                 Website (coming later)
```

## Run it locally

You need Python 3.11 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync                          # install everything
uv run pytest                    # run the tests
uv run ruff check .              # check code style
uv run pre-commit install        # run checks before each commit
```

## Results

Coming in a later phase.

## Deploy

Coming in a later phase.

## License

MIT. See [LICENSE](LICENSE).
