# Phase 5: Keeping it live

## What I built

A daily worker. Once a day (18:30 New York time by default) it:

1. checks SEC and the Fed for anything new,
2. refreshes prices,
3. scores the new documents,
4. fills in returns for events whose holding window has now ended.

That last step is what makes the scorecard update itself. A release from
today has no 3-day return yet. Three trading days later, the worker fills
it in, and `/performance` includes it.

There are also CLI commands to run each step by hand: `backfill`, `score`,
`evaluate`, `prices`, `update` (one daily run) and `worker` (run forever).

## Interesting problem

Hosting platforms differ. Some like an always-on worker, others prefer a
scheduled job. So the same code runs both ways: `worker` sleeps until the
next run time, and `update` runs once and exits with an error code if any
step failed. One failed step (say, the Fed site is down) does not stop the
others. A test checks that.

## Number worth sharing

After the first load, a daily run takes about a minute. Most days have only
a handful of new releases.
