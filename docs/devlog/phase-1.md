# Phase 1: Data

## What I built

A data pipeline that collects three things and stores them in one database:

- **Earnings press releases** from SEC EDGAR. When a company reports
  results it must file an 8-K form tagged "Item 2.02", with the press
  release attached. I downloaded 1,227 releases from 50 large US companies
  (2021 to 2026).
- **48 Fed (FOMC) statements**, the short notes the Fed publishes after
  each interest-rate meeting.
- **Daily prices** for all 50 stocks and SPY (the market benchmark).

Sources plug into one interface, so earnings-call transcripts can be added
later. Every download is cached and rate-limited, as SEC requires.

## Interesting problem

SEC stamps each filing with the exact second it was accepted. That tells
me whether news came out before the market opened or after it closed. The
catch: two companies changed their SEC id (BlackRock in 2024, Exxon in
2026), so their old filings sat under a different id. Without a fix,
Exxon showed only 2 releases instead of 24.

## Number worth sharing

56% of releases come out before the 9:30 open (mostly 6 to 8 a.m.).
43% come out right after the 4 p.m. close. Almost none come out during
trading hours.
