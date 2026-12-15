# Results

This page answers one question: does the tone of an earnings release
help predict how the stock moves next? Short answer: tone tells you a
lot about the move that has already happened by the time you can trade.
It tells you very little about the move after that. None of the trading
strategies made money after costs.

## Words used here

- **Abnormal return**: the stock's return minus the return of SPY (an
  S&P 500 fund) over the same days. It removes moves that hit the whole
  market.
- **First reaction**: from the last close before the release to the close
  after it. Most releases come out when the market is shut, so the stock
  has already jumped at the open. You cannot trade this move. It shows
  whether the score agrees with what the market thought.
- **Tradable return**: from the first market open after the release to
  the close 1, 3 or 5 trading days later. This is what a real strategy
  could earn.
- **Information coefficient (IC)**: the rank correlation between a score
  and the return that came after it. 0 means no link. 1 means a perfect
  ranking. In stock prediction, 0.02 to 0.05 is already useful.
- **t-stat**: how many "standard errors" a result is away from zero.
  Above 2 or below −2 is unlikely to be pure luck in a single test.
- **Top-minus-bottom**: the average abnormal return of the 20% most
  positive releases minus the 20% most negative ones.
- **Long-short backtest**: a replay of history where you buy stocks with
  the most positive releases and bet against (short) those with the most
  negative ones.
- **bp (basis point)**: 0.01%. 10 bp is 0.1%.
- **Sharpe ratio**: yearly return divided by yearly ups and downs. Above
  1 is good. Below 0 means you lost money.
- **Max drawdown**: the largest fall from a peak to a later low.

## Data

- 1,227 earnings releases from 50 large US companies, January 2021 to
  December 2026, plus 48 Fed statements.
- Each release is timed to the second using SEC's acceptance time.
- Two scorers: Loughran-McDonald (LM, a finance word list) and FinBERT
  (a small language model). The third scorer (a hosted LLM) needs a paid
  key and has not been run.

## What worked

**FinBERT agrees with the market's first reaction.** When a release is
more upbeat than the company's last one ("tone change"), the stock tends
to beat the market on the first day. The IC is 0.12 (t-stat 4.3). In 200 runs
with random scores, 95% stayed below 0.06, so this is twice that level. The link
is positive in every year from 2021 to 2026 (IC between 0.06 and 0.20).
FinBERT's plain tone and its tone on forward-looking sentences ("we
expect...") also line up with the first reaction, more weakly (IC about
0.06).

So the scorer does read the news the way investors do. The tone *change*
matters more than the tone level. Every company writes cheerful releases,
so what counts is whether this one is more or less cheerful than usual.

## What did not work

**The move is mostly over before you can trade.** Most releases come out
before 9:30 a.m. or after 4 p.m., so the price jumps at the next open.
The first-day move is more than twice as volatile as the tradable
first day (standard deviation 5.9% vs 2.6%). Once you can trade, the
FinBERT tone links shrink to IC 0.01 to 0.04, and none pass the t-stat
bar of 2.

**The word-list tone points the wrong way.** More positive LM tone came
before slightly *worse* returns over the next 3 to 5 days (IC −0.06,
t-stat −2.5 to −2.9). It was negative in 5 of 6 years. One reading: LM
counts words like "strong" and "record", which every company uses, so it
mostly measures how promotional a release is. Promotional releases may
disappoint later. This is a guess, not a tested result.

**No strategy made money after costs.** Every long-short backtest lost
money once trading costs of 10 bp per trade were charged:

- LM tone: −1.25 Sharpe, −79% over the period. That is worse than 95%
  of runs with random scores, which matches its negative IC.
- FinBERT tone, FinBERT tone change and LM tone change: Sharpe between
  −0.30 and −0.44. Random scores average −0.39, so these are no better
  than a coin flip.

Random scores lose money too. Each trade pays costs twice, and with
only a few open positions at a time the results swing a lot.

**Uncertainty is a maybe.** Releases with more uncertain words did
slightly better over the next 3 days (top-minus-bottom 0.97%, t-stat 2.6).
But that is one good result out of many tests, so treat it with care.

**Fed statements: too few to say.** 48 meetings is a small sample. The
best IC (LM tone vs SPY on the day, 0.24) has a t-stat of only 1.6.

## Caveats

- **Many tests.** This page reports 42 earnings tests. By luck alone,
  about 2 would pass a t-stat of 2. Among tradable returns, 3 of 21
  passed. That is close to what luck would give. The first-reaction
  results (10 of 21 passed, the best at t-stat 4.3) are much harder to
  explain by luck.
- **Survivor bias.** The 50 companies are large today. Companies that
  shrank or vanished since 2021 are not in the set.
- **Extra 8-Ks.** A few companies file a second "results" 8-K a few weeks
  later, for example with a guidance update. 27 such filings are kept as
  their own events.
- **Simple costs.** The backtest charges 10 bp per trade. It ignores the
  cost of borrowing shares to short and the cost of the SPY hedge.
- **Free price data.** Prices come from Yahoo Finance. It is good enough
  for research but has no guarantees.
- **FinBERT and LM share the uncertainty number.** FinBERT only rates
  positive and negative, so both use the LM word list for uncertainty.
  That is why their uncertainty rows are the same.

## How to reproduce

```bash
uv run earnings-sentiment backfill
uv run earnings-sentiment score
uv run earnings-sentiment evaluate
```

`evaluate` rewrites the section below and the charts in `docs/img/`.
Everything above this line is written by hand.

<!-- BEGIN GENERATED -->

_Generated 2026-12-15 by `earnings-sentiment evaluate`. Scored earnings releases per scorer: Loughran-McDonald: 1227, FinBERT: 1227. Trading cost: 10 bp per trade, paid on entry and on exit._

![IC by scorer](img/ic_by_scorer.png)

How to read the tables: "IC, all events" ranks every event together. "IC, quarterly average" computes the IC within each calendar quarter and averages them; its t-stat says how steady that average is across quarters (above 2 or below -2 is unlikely to be luck alone). The top-minus-bottom gap and its t-stat are also measured within quarters.

### Tradable returns (enter at the first open after the release)

| Scorer | Feature | Horizon | IC, all events | IC, quarterly average | IC t-stat | Top-minus-bottom | Spread t-stat | Events |
|---|---|---|---|---|---|---|---|---|
| Loughran-McDonald | Tone | 1d | -0.019 | -0.027 | -1.57 | -0.00% | 0.03 | 1226 |
| Loughran-McDonald | Tone | 3d | -0.056 | -0.057 | -2.50 | -0.56% | -1.58 | 1225 |
| Loughran-McDonald | Tone | 5d | -0.062 | -0.071 | -2.90 | -0.88% | -2.38 | 1223 |
| Loughran-McDonald | Tone change vs last quarter | 1d | 0.060 | 0.062 | 2.28 | 0.37% | 1.90 | 1176 |
| Loughran-McDonald | Tone change vs last quarter | 3d | 0.013 | 0.022 | 0.72 | 0.23% | 0.68 | 1175 |
| Loughran-McDonald | Tone change vs last quarter | 5d | -0.000 | 0.007 | 0.21 | -0.00% | -0.05 | 1173 |
| Loughran-McDonald | Guidance tone | 1d | -0.005 | -0.000 | -0.02 | -0.10% | -0.35 | 1115 |
| Loughran-McDonald | Guidance tone | 3d | -0.035 | -0.023 | -0.68 | -0.38% | -0.87 | 1115 |
| Loughran-McDonald | Guidance tone | 5d | -0.051 | -0.045 | -1.52 | -0.47% | -0.96 | 1113 |
| Loughran-McDonald | Uncertainty | 1d | 0.053 | 0.050 | 1.71 | 0.47% | 1.91 | 1226 |
| Loughran-McDonald | Uncertainty | 3d | 0.045 | 0.035 | 1.39 | 0.97% | 2.62 | 1225 |
| Loughran-McDonald | Uncertainty | 5d | 0.034 | 0.034 | 1.16 | 0.85% | 1.90 | 1223 |
| FinBERT | Tone | 1d | 0.007 | -0.011 | -0.56 | -0.02% | -0.05 | 1226 |
| FinBERT | Tone | 3d | 0.012 | 0.001 | 0.05 | 0.13% | 0.49 | 1225 |
| FinBERT | Tone | 5d | 0.015 | 0.013 | 0.49 | 0.06% | 0.16 | 1223 |
| FinBERT | Tone change vs last quarter | 1d | 0.042 | 0.047 | 1.39 | 0.34% | 1.49 | 1176 |
| FinBERT | Tone change vs last quarter | 3d | 0.026 | 0.039 | 1.16 | 0.43% | 1.47 | 1175 |
| FinBERT | Tone change vs last quarter | 5d | 0.015 | 0.037 | 1.07 | 0.36% | 0.83 | 1173 |
| FinBERT | Guidance tone | 1d | 0.018 | 0.018 | 0.69 | 0.04% | 0.22 | 1209 |
| FinBERT | Guidance tone | 3d | 0.028 | 0.023 | 0.88 | 0.32% | 1.08 | 1208 |
| FinBERT | Guidance tone | 5d | 0.017 | 0.008 | 0.28 | 0.19% | 0.56 | 1206 |
| FinBERT | Uncertainty | 1d | 0.053 | 0.050 | 1.71 | 0.47% | 1.91 | 1226 |
| FinBERT | Uncertainty | 3d | 0.045 | 0.035 | 1.39 | 0.97% | 2.62 | 1225 |
| FinBERT | Uncertainty | 5d | 0.034 | 0.034 | 1.16 | 0.85% | 1.90 | 1223 |

### First reaction (close before the release to close after; not tradable)

| Scorer | Feature | Horizon | IC, all events | IC, quarterly average | IC t-stat | Top-minus-bottom | Spread t-stat | Events |
|---|---|---|---|---|---|---|---|---|
| Loughran-McDonald | Tone | 1d | -0.003 | -0.007 | -0.27 | 0.22% | 0.49 | 1226 |
| Loughran-McDonald | Tone | 3d | -0.020 | -0.019 | -0.71 | -0.32% | -0.51 | 1225 |
| Loughran-McDonald | Tone | 5d | -0.035 | -0.033 | -1.18 | -0.61% | -1.02 | 1223 |
| Loughran-McDonald | Tone change vs last quarter | 1d | 0.067 | 0.076 | 2.70 | 0.83% | 1.26 | 1176 |
| Loughran-McDonald | Tone change vs last quarter | 3d | 0.052 | 0.063 | 2.11 | 0.65% | 0.87 | 1175 |
| Loughran-McDonald | Tone change vs last quarter | 5d | 0.038 | 0.048 | 1.40 | 0.37% | 0.36 | 1173 |
| Loughran-McDonald | Guidance tone | 1d | 0.003 | -0.002 | -0.06 | 0.53% | 0.96 | 1115 |
| Loughran-McDonald | Guidance tone | 3d | -0.003 | -0.000 | -0.00 | 0.24% | 0.43 | 1115 |
| Loughran-McDonald | Guidance tone | 5d | -0.019 | -0.011 | -0.36 | 0.23% | 0.40 | 1113 |
| Loughran-McDonald | Uncertainty | 1d | -0.009 | -0.013 | -0.47 | 0.08% | 0.20 | 1226 |
| Loughran-McDonald | Uncertainty | 3d | -0.007 | -0.009 | -0.29 | 0.56% | 1.18 | 1225 |
| Loughran-McDonald | Uncertainty | 5d | -0.002 | -0.010 | -0.33 | 0.41% | 0.77 | 1223 |
| FinBERT | Tone | 1d | 0.059 | 0.060 | 2.37 | 1.08% | 2.55 | 1226 |
| FinBERT | Tone | 3d | 0.060 | 0.060 | 2.34 | 1.26% | 2.84 | 1225 |
| FinBERT | Tone | 5d | 0.056 | 0.058 | 1.96 | 1.16% | 2.24 | 1223 |
| FinBERT | Tone change vs last quarter | 1d | 0.119 | 0.118 | 4.33 | 2.00% | 4.10 | 1176 |
| FinBERT | Tone change vs last quarter | 3d | 0.106 | 0.109 | 3.57 | 2.11% | 3.89 | 1175 |
| FinBERT | Tone change vs last quarter | 5d | 0.086 | 0.091 | 2.52 | 2.05% | 3.00 | 1173 |
| FinBERT | Guidance tone | 1d | 0.054 | 0.057 | 2.29 | 0.99% | 2.21 | 1209 |
| FinBERT | Guidance tone | 3d | 0.064 | 0.066 | 2.56 | 1.30% | 2.48 | 1208 |
| FinBERT | Guidance tone | 5d | 0.055 | 0.052 | 2.18 | 1.10% | 1.90 | 1206 |
| FinBERT | Uncertainty | 1d | -0.009 | -0.013 | -0.47 | 0.08% | 0.20 | 1226 |
| FinBERT | Uncertainty | 3d | -0.007 | -0.009 | -0.29 | 0.56% | 1.18 | 1225 |
| FinBERT | Uncertainty | 5d | -0.002 | -0.010 | -0.33 | 0.41% | 0.77 | 1223 |

![FinBERT tone groups](img/quintiles_finbert.png)

### Long-short backtest

![Backtest](img/backtest.png)

| Strategy | Trades | Avg trade (after costs) | Hit rate | Annual return | Annual volatility | Sharpe | Max drawdown |
|---|---|---|---|---|---|---|---|
| Loughran-McDonald: Tone | 440 | -0.45% | 44% | -26.6% | 21.2% | -1.25 | -82.9% |
| Loughran-McDonald: Tone change vs last quarter | 411 | -0.21% | 48% | -6.8% | 22.5% | -0.30 | -51.2% |
| FinBERT: Tone | 419 | -0.09% | 47% | -8.9% | 20.5% | -0.44 | -57.8% |
| FinBERT: Tone change vs last quarter | 397 | -0.22% | 47% | -6.9% | 21.0% | -0.33 | -61.6% |
| Random scores (no signal), average of 200 runs | | | | | | -0.39 (95% of runs below 0.34) | |

No-signal baseline (200 runs with random scores): average IC -0.002; 95% of runs had |IC| below 0.064 and a top-minus-bottom gap smaller than 0.64% in size. A real signal should beat these.

### Fed statements vs. the market (SPY)

| Scorer | Feature | Window | IC | t-stat | Meetings |
|---|---|---|---|---|---|
| Loughran-McDonald | Tone | tradable 1d | 0.077 | 0.53 | 48 |
| Loughran-McDonald | Tone | tradable 3d | -0.144 | -0.99 | 48 |
| Loughran-McDonald | Tone | tradable 5d | 0.002 | 0.01 | 47 |
| Loughran-McDonald | Tone | reaction 1d | 0.235 | 1.64 | 48 |
| Loughran-McDonald | Tone | reaction 3d | 0.001 | 0.01 | 48 |
| Loughran-McDonald | Tone | reaction 5d | 0.092 | 0.62 | 47 |
| FinBERT | Tone | tradable 1d | -0.016 | -0.11 | 48 |
| FinBERT | Tone | tradable 3d | -0.182 | -1.25 | 48 |
| FinBERT | Tone | tradable 5d | -0.104 | -0.70 | 47 |
| FinBERT | Tone | reaction 1d | 0.059 | 0.40 | 48 |
| FinBERT | Tone | reaction 3d | -0.065 | -0.44 | 48 |
| FinBERT | Tone | reaction 5d | -0.032 | -0.22 | 47 |

<!-- END GENERATED -->
