"""Simple, standard ways to judge a trading signal.

- Information coefficient (IC): the rank correlation between the score and
  the return that followed. 0 means no link. In practice an IC of 0.02 to
  0.05 is already useful for a real signal.
- Quintile spread: split events into 5 equal groups by score. The spread is
  the average return of the top group minus the bottom group.
- t-stat: how many standard errors an average is away from zero. Roughly,
  above 2 is unlikely to be luck.
"""

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

MIN_OBS_PER_PERIOD = 8


def spearman(x: pd.Series, y: pd.Series) -> float:
    """Rank correlation, ignoring rows where either value is missing."""
    frame = pd.concat([x, y], axis=1).dropna()
    if len(frame) < 3:
        return float("nan")
    ranked = frame.rank()
    return float(ranked.iloc[:, 0].corr(ranked.iloc[:, 1]))


def t_stat(values: pd.Series) -> float:
    values = values.dropna()
    if len(values) < 2 or values.std(ddof=1) == 0:
        return float("nan")
    return float(values.mean() / (values.std(ddof=1) / math.sqrt(len(values))))


def correlation_t_stat(r: float, n: int) -> float:
    """t-stat of a single correlation measured on n points."""
    if n < 3 or not math.isfinite(r) or abs(r) >= 1:
        return float("nan")
    return r * math.sqrt((n - 2) / (1 - r * r))


@dataclass(frozen=True)
class IcResult:
    pooled_ic: float
    mean_period_ic: float
    ic_t_stat: float
    n_periods: int
    n_obs: int


def information_coefficient(
    data: pd.DataFrame, feature: str, target: str, period: str = "period"
) -> IcResult:
    """IC per period (calendar quarter), then averaged. Also the pooled IC over all events."""
    usable = data[[feature, target, period]].dropna()
    per_period = (
        usable.groupby(period)
        .filter(lambda g: len(g) >= MIN_OBS_PER_PERIOD)
        .groupby(period)
        .apply(lambda g: spearman(g[feature], g[target]), include_groups=False)
    )
    return IcResult(
        pooled_ic=spearman(usable[feature], usable[target]),
        mean_period_ic=float(per_period.mean()) if len(per_period) else float("nan"),
        ic_t_stat=t_stat(per_period),
        n_periods=len(per_period),
        n_obs=len(usable),
    )


@dataclass(frozen=True)
class SpreadResult:
    # Average return of each score group, from lowest (1) to highest (n).
    group_means: list[float]
    spread: float
    spread_t_stat: float


def quantile_spread(
    data: pd.DataFrame, feature: str, target: str, groups: int = 5, period: str = "period"
) -> SpreadResult:
    """Group events by score within each period, then compare top and bottom groups."""
    usable = data[[feature, target, period]].dropna().copy()
    usable = usable.groupby(period).filter(lambda g: len(g) >= groups * 2)
    if usable.empty:
        return SpreadResult([float("nan")] * groups, float("nan"), float("nan"))
    usable["group"] = (
        usable.groupby(period)[feature]
        .transform(lambda s: np.ceil(s.rank(method="first") / len(s) * groups).clip(1, groups))
        .astype(int)
    )
    means = usable.groupby("group")[target].mean().reindex(range(1, groups + 1))
    per_period = usable.groupby([period, "group"])[target].mean().unstack()
    period_spread = per_period[groups] - per_period[1]
    return SpreadResult(
        group_means=[float(v) for v in means],
        spread=float(means[groups] - means[1]),
        spread_t_stat=t_stat(period_spread),
    )
