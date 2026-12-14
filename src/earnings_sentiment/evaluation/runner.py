"""Run the full evaluation for each scorer and collect the numbers."""

import logging
from dataclasses import asdict, dataclass, field
from datetime import date

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from earnings_sentiment.evaluation.backtest import (
    BacktestResult,
    holding_path,
    run_backtest,
    signal_sides,
)
from earnings_sentiment.evaluation.dataset import (
    FEATURES,
    build_dataset,
    price_book,
    target_column,
)
from earnings_sentiment.evaluation.event_study import HORIZONS, PriceBook
from earnings_sentiment.evaluation.metrics import (
    correlation_t_stat,
    information_coefficient,
    quantile_spread,
    spearman,
)

log = logging.getLogger(__name__)

# For these features a high value is expected to be bad news, so the
# backtest goes long the low values. Uncertainty: more hedging, worse news.
FEATURE_DIRECTION = {"tone": 1, "tone_change": 1, "guidance_tone": 1, "uncertainty": -1}
BACKTEST_FEATURES = ("tone", "tone_change")
BACKTEST_HORIZON = 3
RANDOM_RUNS = 200


@dataclass
class MetricRow:
    scorer: str
    feature: str
    kind: str
    horizon: int
    ic: float
    mean_period_ic: float
    ic_t_stat: float
    spread: float
    spread_t_stat: float
    group_means: list[float]
    n_obs: int


@dataclass
class BacktestRow:
    scorer: str
    feature: str
    horizon: int
    n_trades: int
    avg_trade_return: float
    hit_rate: float
    annual_return: float
    annual_volatility: float
    sharpe: float
    max_drawdown: float
    total_return: float


@dataclass
class EvaluationResults:
    created: str
    cost_bps: float
    n_events: dict[str, int] = field(default_factory=dict)
    metrics: list[MetricRow] = field(default_factory=list)
    backtests: list[BacktestRow] = field(default_factory=list)
    random_baseline: dict[str, float] = field(default_factory=dict)
    fomc: list[dict] = field(default_factory=list)
    equity_curves: dict[str, pd.Series] = field(default_factory=dict)

    def to_dict(self) -> dict:
        out = asdict(self)
        out["equity_curves"] = {
            name: {str(k): float(v) for k, v in curve.items()}
            for name, curve in self.equity_curves.items()
        }
        return out


def feature_metrics(data: pd.DataFrame, scorer: str) -> list[MetricRow]:
    rows = []
    for feature in FEATURES:
        if data[feature].notna().sum() < 20:
            continue
        for kind in ("tradable", "reaction"):
            for horizon in HORIZONS:
                target = target_column(kind, horizon)
                ic = information_coefficient(data, feature, target)
                spread = quantile_spread(data, feature, target)
                rows.append(
                    MetricRow(
                        scorer=scorer,
                        feature=feature,
                        kind=kind,
                        horizon=horizon,
                        ic=ic.pooled_ic,
                        mean_period_ic=ic.mean_period_ic,
                        ic_t_stat=ic.ic_t_stat,
                        spread=spread.spread,
                        spread_t_stat=spread.spread_t_stat,
                        group_means=spread.group_means,
                        n_obs=ic.n_obs,
                    )
                )
    return rows


def holding_paths(
    data: pd.DataFrame, book: PriceBook, horizon: int
) -> dict[int, list[tuple[date, float]]]:
    return {
        row.event_id: holding_path(book, row.ticker, row.available_at.to_pydatetime(), horizon)
        for row in data.itertuples(index=False)
    }


def backtest_feature(
    data: pd.DataFrame,
    paths: dict[int, list[tuple[date, float]]],
    feature: str,
    cost_bps: float,
    calendar: list[date],
) -> BacktestResult:
    frame = data[["event_id", "available_at", feature]].copy()
    frame[feature] = frame[feature] * FEATURE_DIRECTION[feature]
    return run_backtest(paths, signal_sides(frame, feature), cost_bps, calendar)


def random_baseline(
    data: pd.DataFrame,
    paths: dict[int, list[tuple[date, float]]],
    cost_bps: float,
    calendar: list[date],
    runs: int = RANDOM_RUNS,
    seed: int = 7,
) -> dict[str, float]:
    """The "no signal" baseline: give each event a random score and run everything the same way."""
    rng = np.random.default_rng(seed)
    target = target_column("tradable", BACKTEST_HORIZON)
    reaction = target_column("reaction", 1)
    ics, reaction_ics, sharpes, spreads = [], [], [], []
    frame = data[["event_id", "available_at", "period", target, reaction]].copy()
    for _ in range(runs):
        frame["random"] = rng.normal(size=len(frame))
        ics.append(spearman(frame["random"], frame[target]))
        reaction_ics.append(spearman(frame["random"], frame[reaction]))
        spreads.append(quantile_spread(frame, "random", target).spread)
        sides = signal_sides(frame, "random")
        sharpes.append(run_backtest(paths, sides, cost_bps, calendar).sharpe)
    ics_a, sharpes_a, spreads_a = np.array(ics), np.array(sharpes), np.array(spreads)
    return {
        "runs": runs,
        "ic_mean": float(np.nanmean(ics_a)),
        "ic_p95": float(np.nanpercentile(np.abs(ics_a), 95)),
        "reaction_ic_p95": float(np.nanpercentile(np.abs(np.array(reaction_ics)), 95)),
        "spread_mean": float(np.nanmean(spreads_a)),
        "spread_p95": float(np.nanpercentile(np.abs(spreads_a), 95)),
        "sharpe_mean": float(np.nanmean(sharpes_a)),
        "sharpe_p95": float(np.nanpercentile(sharpes_a, 95)),
        "sharpe_p5": float(np.nanpercentile(sharpes_a, 5)),
    }


def fomc_metrics(session: Session, scorer: str, book: PriceBook) -> list[dict]:
    """Fed statements vs. the market's next moves. Small sample: read with care."""
    data = build_dataset(session, scorer, "fomc_statement", book)
    rows: list[dict] = []
    if data.empty:
        return rows
    for feature in ("tone", "tone_change", "uncertainty"):
        for kind in ("tradable", "reaction"):
            for horizon in HORIZONS:
                target = target_column(kind, horizon)
                usable = data[[feature, target]].dropna()
                ic = spearman(usable[feature], usable[target])
                rows.append(
                    {
                        "scorer": scorer,
                        "feature": feature,
                        "kind": kind,
                        "horizon": horizon,
                        "ic": ic,
                        "t_stat": correlation_t_stat(ic, len(usable)),
                        "n_obs": len(usable),
                    }
                )
    return rows


def evaluate(session: Session, scorers: list[str], cost_bps: float) -> EvaluationResults:
    book = price_book(session)
    results = EvaluationResults(created=pd.Timestamp.now(tz="UTC").isoformat(), cost_bps=cost_bps)
    paths = None
    baseline_data = None
    for scorer in scorers:
        data = build_dataset(session, scorer, "earnings_release", book)
        if data.empty:
            log.warning("No scored earnings releases for %s", scorer)
            continue
        log.info("Evaluating %s on %d events", scorer, len(data))
        results.n_events[scorer] = len(data)
        results.metrics.extend(feature_metrics(data, scorer))
        if paths is None:
            paths = holding_paths(data, book, BACKTEST_HORIZON)
            baseline_data = data
        for feature in BACKTEST_FEATURES:
            bt = backtest_feature(data, paths, feature, cost_bps, book.days)
            if bt.n_trades == 0:
                continue
            results.backtests.append(
                BacktestRow(
                    scorer=scorer,
                    feature=feature,
                    horizon=BACKTEST_HORIZON,
                    n_trades=bt.n_trades,
                    avg_trade_return=bt.avg_trade_return,
                    hit_rate=bt.hit_rate,
                    annual_return=bt.annual_return,
                    annual_volatility=bt.annual_volatility,
                    sharpe=bt.sharpe,
                    max_drawdown=bt.max_drawdown,
                    total_return=bt.total_return,
                )
            )
            results.equity_curves[f"{scorer}:{feature}"] = (1 + bt.daily_returns).cumprod()
        results.fomc.extend(fomc_metrics(session, scorer, book))
    if paths is not None and baseline_data is not None:
        results.random_baseline = random_baseline(baseline_data, paths, cost_bps, book.days)
    return results
