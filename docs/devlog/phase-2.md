# Phase 2: Scoring

## What I built

Three scorers behind one interface. Each reads a document and gives back
the same set of numbers.

- **Loughran-McDonald (LM)**: counts words from a finance word list.
  Tone = (positive − negative) / (positive + negative). A positive word
  right after "not" or "no" counts as negative. Fast: all 1,275
  documents take a few seconds.
- **FinBERT**: a small language model trained on financial news. It
  rates each sentence as positive, negative or neutral. Runs on a normal
  CPU at about 60 sentences a second, so the full set took 44 minutes.
- **LLM scorer**: rates the document with a hosted model. It is off by
  default because it needs a paid API key, and it has not been run yet.

From every score I build four features. **Tone** is the overall mood.
**Uncertainty** is the share of words like "may" or "uncertain".
**Guidance tone** is the tone of forward-looking sentences only, such as
"we expect". **Tone change** is tone minus the same company's previous
release.

## Interesting problem

Press releases are full of legal fine print ("forward-looking statements
involve risks..."). It is very negative in word-list terms and says
nothing about the quarter. I drop that section and keep only narrative
sentences, so tables and boilerplate do not swamp the score.

## Number worth sharing

The two scorers agree only loosely: the rank correlation of their tone
scores is 0.47. FinBERT calls 88% of releases positive. LM is closer to
neutral (median 0.04). Companies write upbeat releases, and FinBERT
picks that up.
