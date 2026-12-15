# Phase 7: Docs

## What I built

The final README. It explains what the project does and why tone might
matter, shows the architecture as a diagram, and leads with the honest
results and two charts. It also covers how to run it locally, the API,
and how to deploy. Finance words (IC, abnormal return, t-stat, Sharpe)
are explained in one line each before the results use them.

## Interesting problem

While checking the licenses for the README, I found that the FinBERT
weights are licensed CC BY-NC-SA 4.0: non-commercial use only. The
Loughran-McDonald word list is free for academic use only too. Both are
fine for a research project, but anyone who wants to sell this needs
other models. The README and deploy guide now say so plainly.

## Number worth sharing

The whole pipeline, from an empty database to the results page, takes
about an hour on a 4-core CPU. Downloading takes about 15 minutes, FinBERT is
44 minutes, and the evaluation takes 9 seconds. The project has 137
tests, and CI runs lint, tests and a Docker build with a health check
on every push.
