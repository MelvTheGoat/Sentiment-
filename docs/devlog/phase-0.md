# Phase 0: Setup

## What I built

The empty shell of the project. There is a Python package in `src/`, a
`tests/` folder, a `docs/` folder for results and notes, and an empty
`frontend/` folder for the website I will build later. Dependencies are
managed with uv and pinned in a lock file, so every machine installs the same
versions. Ruff checks style and common bugs. Pytest runs the tests.
Pre-commit runs these checks before every commit, plus a check that blocks
private keys and large files.

## One thing worth noting

I chose to keep secrets and data out of git from the very first commit.
The `.gitignore` already lists `.env`, `data/` and `models/`. Downloaded
filings and model weights can get large. Keys must never leak. It is much
easier to set this up on day one than to clean up a leaked key later.

## Number worth sharing

1 test, 0 lint errors, 8 automated checks on every commit. Small, but the
habits are in place before the real code arrives.
