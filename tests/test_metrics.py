import numpy as np
import pandas as pd
import pytest

from earnings_sentiment.evaluation.metrics import (
    correlation_t_stat,
    information_coefficient,
    quantile_spread,
    spearman,
)


def make_data(signal_strength, n_periods=8, per_period=50, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for p in range(n_periods):
        score = rng.normal(size=per_period)
        ret = signal_strength * score + rng.normal(size=per_period)
        rows += [{"period": p, "score": s, "ret": r} for s, r in zip(score, ret, strict=True)]
    return pd.DataFrame(rows)


def test_spearman_is_rank_based():
    x = pd.Series([1, 2, 3, 4])
    assert spearman(x, x**3) == pytest.approx(1.0)
    assert spearman(x, -x) == pytest.approx(-1.0)


def test_ic_finds_a_real_signal():
    result = information_coefficient(make_data(1.0), "score", "ret")
    assert result.mean_period_ic > 0.5
    assert result.ic_t_stat > 5
    assert result.n_periods == 8
    assert result.n_obs == 400


def test_ic_near_zero_for_noise():
    result = information_coefficient(make_data(0.0), "score", "ret")
    assert abs(result.pooled_ic) < 0.15


def test_quantile_spread_orders_groups():
    result = quantile_spread(make_data(1.0), "score", "ret")
    assert result.group_means == sorted(result.group_means)
    assert result.spread > 1
    assert result.spread_t_stat > 3


def test_missing_values_are_ignored():
    data = make_data(1.0)
    data.loc[:10, "score"] = np.nan
    assert information_coefficient(data, "score", "ret").n_obs == 389


def test_correlation_t_stat():
    assert correlation_t_stat(0.0, 100) == 0.0
    assert correlation_t_stat(0.2, 102) == pytest.approx(0.2 * (100 / 0.96) ** 0.5)
