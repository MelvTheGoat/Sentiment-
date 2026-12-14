from datetime import date

import pandas as pd
import pytest

pytest.importorskip("matplotlib")

from earnings_sentiment.evaluation.report import BEGIN, END, write_report  # noqa: E402
from earnings_sentiment.evaluation.runner import (  # noqa: E402
    BacktestRow,
    EvaluationResults,
    MetricRow,
)


def fake_results():
    results = EvaluationResults(created="2026-01-01T00:00:00", cost_bps=10)
    results.n_events = {"lm": 100, "finbert": 100}
    for scorer in ("lm", "finbert"):
        for feature in ("tone", "tone_change"):
            for kind in ("tradable", "reaction"):
                for horizon in (1, 3, 5):
                    results.metrics.append(
                        MetricRow(
                            scorer,
                            feature,
                            kind,
                            horizon,
                            0.05,
                            0.04,
                            2.0,
                            0.01,
                            1.5,
                            [-0.01, 0, 0, 0, 0.01],
                            100,
                        )
                    )
        results.backtests.append(
            BacktestRow(scorer, "tone", 3, 40, 0.001, 0.55, 0.05, 0.1, 0.5, -0.1, 0.2)
        )
        results.equity_curves[f"{scorer}:tone"] = pd.Series(
            [1.0, 1.01, 1.02], index=[date(2024, 1, 1), date(2024, 1, 2), date(2024, 1, 3)]
        )
    results.random_baseline = {
        "runs": 10,
        "ic_mean": 0.0,
        "ic_p95": 0.05,
        "reaction_ic_p95": 0.05,
        "spread_mean": 0.0,
        "spread_p95": 0.005,
        "sharpe_mean": -0.3,
        "sharpe_p95": 0.3,
        "sharpe_p5": -1.0,
    }
    return results


def test_report_writes_tables_and_charts(tmp_path):
    path = tmp_path / "results.md"
    write_report(fake_results(), path)
    text = path.read_text()
    assert "| FinBERT | Tone | 3d |" in text
    for image in ("ic_by_scorer.png", "quintiles_finbert.png", "backtest.png"):
        assert (tmp_path / "img" / image).exists()


def test_report_keeps_hand_written_notes(tmp_path):
    path = tmp_path / "results.md"
    path.write_text(f"# Results\n\nMy notes.\n\n{BEGIN}\nold\n{END}\n\nMore notes.\n")
    write_report(fake_results(), path)
    text = path.read_text()
    assert "My notes." in text and "More notes." in text
    assert "old" not in text
