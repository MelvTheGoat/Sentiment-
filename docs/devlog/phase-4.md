# Phase 4: API

## What I built

A FastAPI app that a website can plug into. It has six endpoints:

- `/health`: is the service up, and how much data does it have?
- `/companies`: the 50 companies, with event counts.
- `/events`: every earnings release and Fed statement, newest first, with
  filters (ticker, sector, type, dates) and pagination.
- `/events/{id}`: one event, with every scorer's numbers, the most positive
  and most negative sentences, and the returns that followed.
- `/signals/latest`: the newest long and short calls.
- `/performance`: a live scorecard of how well each scorer has done.

Allowed website addresses (CORS) come from an environment variable. Every
endpoint has a named operation and typed responses, so a typed client for
the website can be generated straight from `/openapi.json`.

## Interesting problem

Signals had to be fair. A score is only "high" compared with other scores,
but comparing it with scores from later in the year would leak the future.
So each signal is ranked only against scores published before it. A test
checks that adding a future score never changes a past signal.

## Number worth sharing

Every endpoint answers in 60 ms or less on the full dataset, except the
scorecard (about 0.6 s), which is cached for 10 minutes.
