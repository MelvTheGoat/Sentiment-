# Phase 3: Evaluation

## What I built

An event study and a backtest. For every release I measure the stock's
abnormal return (its return minus the market's). I use two windows:

- **First reaction**: last close before the release to the next close.
  Not tradable, because the price has already jumped at the open.
- **Tradable**: first open after the release to 1, 3 or 5 days later.

Then I rank releases by score and check the information coefficient (IC,
the rank correlation between score and return). I also run a long-short
backtest with trading costs and compare everything with 200 runs of
random scores. Tests make sure no score can see a price from before its
own release time. The full write-up is in `docs/results.md`.

## Interesting finding

FinBERT reads the news the way the market does. Tone change vs the first
reaction has an IC of 0.12 (t-stat 4.3), positive in all six years. But
that move happens overnight. By the next open it is gone: the tradable
IC drops to 0.03 and the backtest loses money like random scores do.

## Number worth sharing

LM word-list tone backtest: Sharpe −1.25, −79% over six years. It is
worse than 95% of random runs. More "positive words" came before slightly
worse returns.
