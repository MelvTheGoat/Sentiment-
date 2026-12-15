# earnings-sentiment

Read company earnings releases and Federal Reserve statements. Score how
positive, negative or uncertain the language is. Then test, honestly,
whether that score predicts how the stock moves next.

The backend, data pipeline and API are done. The website comes later
(see `frontend/`).

## Why it matters

Companies choose their words with care. A CEO who writes "record results"
sounds different from one who writes "a challenging quarter". Traders have
long asked whether the *tone* of a release says something the numbers do
not. This project measures tone three ways and checks it against real
price moves, with strict rules so the test cannot cheat by peeking at the
future.

## What it does

1. **Collect.** Earnings press releases from SEC filings (8-K, Item 2.02),
   Fed (FOMC) statements, and daily prices for 50 large US companies plus
   SPY, the market benchmark. 2021 to today.
2. **Score.** Three scorers behind one interface:
   - **Loughran-McDonald word lists**: counts finance-specific positive,
     negative and uncertain words. A simple baseline.
   - **FinBERT**: a language model trained on financial text. It scores
     each sentence, then averages them. Runs on a normal CPU.
   - **LLM** (optional, off by default): a large language model reads the
     whole release and returns scores as JSON.
3. **Build features.** Overall tone, uncertainty (hedging words like
   "may" or "could"), guidance tone (tone of sentences about the future),
   and tone change versus the same company's last quarter.
4. **Evaluate.** Measure how each stock moved after its release,
   compared with the market (an "event study"). Check whether higher
   scores came before better moves. Replay a simple buy-the-best,
   short-the-worst strategy with trading costs (a "backtest"). Compare
   everything with random scores.
5. **Serve.** A FastAPI app with events, signals and a live scorecard. A
   daily worker keeps it up to date.

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        SEC[SEC EDGAR<br/>8-K press releases]
        FED[Federal Reserve<br/>FOMC statements]
        YF[Yahoo Finance<br/>daily prices]
        TR[Transcripts<br/>plug-in, later]
    end

    subgraph Pipeline
        ING[Ingest<br/>rate limit + cache]
        SC[Scorers<br/>LM / FinBERT / LLM]
        FE[Features<br/>tone, uncertainty,<br/>guidance, change]
        EV[Event study<br/>+ backtest]
    end

    DB[(SQLite locally<br/>Postgres in production)]
    W[Daily worker]
    API[FastAPI<br/>/events /signals<br/>/performance]
    WEB[Website<br/>coming later]

    SEC --> ING
    FED --> ING
    TR -.-> ING
    YF --> DB
    ING --> DB
    DB --> SC --> FE --> DB
    DB --> EV --> DB
    W -. runs daily .-> ING
    W -. runs daily .-> SC
    W -. runs daily .-> EV
    DB --> API --> WEB
```

## Words you will see

- **Abnormal return**: the stock's return minus the market's (SPY) return
  over the same days. It strips out moves that hit every stock at once.
- **Information coefficient (IC)**: the rank correlation between a score
  and the return that followed. 0 means no link; 0.02 to 0.05 is already
  useful in practice.
- **t-stat**: how far a result is from zero, measured in units of its
  own noise. Above 2 (or below −2) is unlikely to be luck in one test.
- **Long-short**: buy the stocks with the best scores and sell short the
  ones with the worst, so the portfolio does not depend on the market's
  direction.
- **Basis point (bp)**: one hundredth of a percent. 10 bp = 0.10%.
- **Sharpe ratio**: average return divided by how much it swings, scaled to
  a year. Above 1 is good.
- **Look-ahead bias**: accidentally using information that was not public
  yet. The most common way backtests lie.

## Key results

1,227 earnings releases from 50 large US companies (2021 to 2026), scored
by a finance word list (Loughran-McDonald) and by FinBERT.

- **The scores read the news like the market does.** When FinBERT finds a
  release more upbeat than the company's last one, the stock tends to
  beat the market that first day (IC 0.12, t-stat 4.3). This held in
  every year from 2021 to 2026.
- **But you cannot trade that move.** Most releases come out when the
  market is shut, so the price jumps at the next open. From that open
  on, the link mostly fades (IC 0.01 to 0.04).
- **No strategy made money after costs.** The long-short backtests lost
  money, about as much as random scores did. The word-list tone did
  worse than random.

![IC by scorer](docs/img/ic_by_scorer.png)

Blue bars are the first-day reaction. Orange bars are what you could
actually trade. The gray band is where 95% of random scores land.

![Backtest](docs/img/backtest.png)

Full tables, caveats and what each number means:
[docs/results.md](docs/results.md).

## How timing works (no peeking)

SEC stamps every filing with the exact second it went public. A release at
16:30 New York time comes after the 16:00 close, so the first price you
could trade at is the **next morning's open**, not that day's close. A
release at 7:00 can be traded at the same day's open. Releases during
trading hours wait for the next open too. Tests check this rule for every
15-minute slot of the day, and check that no signal ever uses a score
published after it.

## Run it locally

You need Python 3.11 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --all-extras                 # install everything (CPU-only PyTorch)
cp .env.example .env                 # then set SEC_USER_AGENT to your name + email

uv run earnings-sentiment backfill   # download companies, filings, Fed statements, prices
uv run earnings-sentiment score      # word lists + FinBERT (about 45 min on a laptop CPU)
uv run earnings-sentiment evaluate   # metrics, docs/results.md and charts
uv run earnings-sentiment serve      # API on http://localhost:8000 (docs at /docs)
```

Other commands: `update` (one daily run), `worker` (daily runs forever),
`prices`, `download-models`. Add `--help` to any command for options.

Checks:

```bash
uv run pytest                        # tests
uv run ruff check . && uv run ruff format --check .
uv run pre-commit install            # run the checks before each commit
```

## API

| Endpoint | What it returns |
|---|---|
| `GET /health` | Status and data counts. |
| `GET /companies` | The companies, with event counts. Filter: `sector`. |
| `GET /events` | Events, newest first. Filters: `ticker`, `kind`, `sector`, `start`, `end`, `scorer`. Paging: `limit`, `offset`. |
| `GET /events/{id}` | Every scorer's numbers, the most positive and negative sentences, and the returns after the event. |
| `GET /signals/latest` | Newest long/short signals, each ranked only against earlier scores. |
| `GET /performance` | Live scorecard per scorer, updated as returns come in. |

Interactive docs are at `/docs`. The OpenAPI schema at `/openapi.json` has
named operations, so a typed client can be generated for the website.

## Deploy

One Docker image runs both the API and the worker. Add a Postgres database
and set two variables (`DATABASE_URL`, `SEC_USER_AGENT`). Works on Render,
Railway, Fly.io or any VPS with no code changes. Step-by-step guide:
[docs/deploy.md](docs/deploy.md).

```bash
docker compose up --build            # api + worker + postgres, locally
```

## Project layout

```
src/earnings_sentiment/
  sources/        SEC, Fed and transcript sources (one shared interface)
  scoring/        word list, FinBERT and LLM scorers (one shared interface)
  evaluation/     event study, metrics, backtest, report
  api/            FastAPI app
  worker.py       daily job
  cli.py          command line
tests/            tests, including the no-look-ahead checks
docs/             results, deploy guide, build notes (devlog/)
frontend/         website (coming later)
```

## Data and licenses

- SEC EDGAR and Federal Reserve data are public. The app follows SEC's
  rules: a User-Agent with a contact email and at most 10 requests per
  second (it uses 5).
- Prices come from Yahoo Finance through the `yfinance` package, for
  personal and research use.
- The Loughran-McDonald word lists are free for academic research.
  Commercial use needs a license from the authors. The app downloads the
  list at run time; it is not stored in this repository.
- The FinBERT model (ProsusAI/finbert) is licensed CC BY-NC-SA 4.0:
  free for non-commercial use only. The Docker image includes it, so the
  same terms apply to the image. Commercial use needs a different model.

## License

MIT. See [LICENSE](LICENSE).
