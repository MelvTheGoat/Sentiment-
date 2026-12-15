"""Write the results tables and charts into docs/results.md.

Only the part between the GENERATED markers is replaced, so hand-written
notes elsewhere in the file are kept.
"""

import math
from pathlib import Path

from earnings_sentiment.evaluation.runner import EvaluationResults, MetricRow

BEGIN = "<!-- BEGIN GENERATED -->"
END = "<!-- END GENERATED -->"
SCORER_LABELS = {"lm": "Loughran-McDonald", "finbert": "FinBERT", "llm": "LLM"}
FEATURE_LABELS = {
    "tone": "Tone",
    "tone_change": "Tone change vs last quarter",
    "guidance_tone": "Guidance tone",
    "uncertainty": "Uncertainty",
}

# Chart colors: a tested color-blind-safe order. Text never uses series colors.
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]
TEXT = "#191919"
TEXT_MUTED = "#666666"
GRID = "#e6e6e6"
NEUTRAL = "#9c9c9c"


def fmt(value: float, digits: int = 3) -> str:
    return "n/a" if value is None or not math.isfinite(value) else f"{value:.{digits}f}"


def pct(value: float, digits: int = 2) -> str:
    return "n/a" if value is None or not math.isfinite(value) else f"{value * 100:.{digits}f}%"


def find(
    rows: list[MetricRow], scorer: str, feature: str, kind: str, horizon: int
) -> MetricRow | None:
    for row in rows:
        if (row.scorer, row.feature, row.kind, row.horizon) == (scorer, feature, kind, horizon):
            return row
    return None


def metrics_table(results: EvaluationResults, kind: str) -> str:
    lines = [
        "| Scorer | Feature | Horizon | IC, all events | IC, quarterly average "
        "| IC t-stat | Top-minus-bottom | Spread t-stat | Events |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for row in results.metrics:
        if row.kind != kind:
            continue
        lines.append(
            f"| {SCORER_LABELS.get(row.scorer, row.scorer)} | {FEATURE_LABELS[row.feature]} "
            f"| {row.horizon}d | {fmt(row.ic)} | {fmt(row.mean_period_ic)} "
            f"| {fmt(row.ic_t_stat, 2)} | {pct(row.spread)} "
            f"| {fmt(row.spread_t_stat, 2)} | {row.n_obs} |"
        )
    return "\n".join(lines)


def backtest_table(results: EvaluationResults) -> str:
    lines = [
        "| Strategy | Trades | Avg trade (after costs) | Hit rate | Annual return "
        "| Annual volatility | Sharpe | Max drawdown |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in results.backtests:
        lines.append(
            f"| {SCORER_LABELS.get(row.scorer, row.scorer)}: {FEATURE_LABELS[row.feature]} "
            f"| {row.n_trades} | {pct(row.avg_trade_return)} | {pct(row.hit_rate, 0)} "
            f"| {pct(row.annual_return, 1)} | {pct(row.annual_volatility, 1)} "
            f"| {fmt(row.sharpe, 2)} | {pct(row.max_drawdown, 1)} |"
        )
    base = results.random_baseline
    if base:
        lines.append(
            f"| Random scores (no signal), average of {base['runs']} runs | | | | | "
            f"| {fmt(base['sharpe_mean'], 2)} (95% of runs below {fmt(base['sharpe_p95'], 2)}) | |"
        )
    return "\n".join(lines)


def fomc_table(results: EvaluationResults) -> str:
    lines = ["| Scorer | Feature | Window | IC | t-stat | Meetings |", "|---|---|---|---|---|---|"]
    for row in results.fomc:
        if row["feature"] != "tone":
            continue
        lines.append(
            f"| {SCORER_LABELS.get(row['scorer'], row['scorer'])} "
            f"| {FEATURE_LABELS[row['feature']]} | {row['kind']} {row['horizon']}d "
            f"| {fmt(row['ic'])} | {fmt(row['t_stat'], 2)} | {row['n_obs']} |"
        )
    return "\n".join(lines)


def _pyplot():  # noqa: ANN202 - returns the matplotlib.pyplot module
    """Load matplotlib in file-only mode, so charts work on servers with no screen."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def _style_axes(ax) -> None:  # noqa: ANN001 - matplotlib type
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(NEUTRAL)
    ax.tick_params(colors=TEXT_MUTED, length=0)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _bar_labels(ax, bars, values: list[float]) -> None:  # noqa: ANN001
    for bar, value in zip(bars, values, strict=True):
        if not math.isfinite(value):
            continue
        ax.annotate(
            f"{value:+.2f}",
            (bar.get_x() + bar.get_width() / 2, value),
            xytext=(0, 3 if value >= 0 else -10),
            textcoords="offset points",
            ha="center",
            fontsize=7.5,
            color=TEXT,
        )


def chart_ic(results: EvaluationResults, path: Path) -> None:
    plt = _pyplot()
    from matplotlib.patches import Patch

    scorers = [s for s in ("lm", "finbert", "llm") if s in results.n_events]
    windows = [
        ("reaction", 1, "First-day reaction (not tradable)"),
        ("tradable", 3, "Tradable, 3 days"),
    ]
    features = [f for f in ("tone", "tone_change") if any(m.feature == f for m in results.metrics)]
    base = results.random_baseline
    band = max(base.get("ic_p95", 0.0), base.get("reaction_ic_p95", 0.0))
    fig, axes = plt.subplots(1, len(features), figsize=(9, 4), dpi=150, sharey=True, squeeze=False)
    width = 0.36
    everything = [band]
    for ax, feature in zip(axes[0], features, strict=True):
        if band:
            ax.axhspan(-band, band, color="#efefef", zorder=0)
        for w, (kind, horizon, _name) in enumerate(windows):
            values = []
            for scorer in scorers:
                row = find(results.metrics, scorer, feature, kind, horizon)
                values.append(row.ic if row else float("nan"))
            everything += [abs(v) for v in values if math.isfinite(v)]
            xs = [i + (w - 0.5) * width for i in range(len(scorers))]
            bars = ax.bar(xs, values, width=width - 0.04, color=SERIES[w], zorder=2)
            _bar_labels(ax, bars, values)
        ax.axhline(0, color=NEUTRAL, linewidth=0.8, zorder=1)
        ax.set_xticks(range(len(scorers)), [SCORER_LABELS[s] for s in scorers], color=TEXT)
        ax.set_title(FEATURE_LABELS[feature], loc="left", color=TEXT, fontsize=10)
        _style_axes(ax)
    limit = max(everything) * 1.35
    axes[0][0].set_ylim(-limit, limit)
    axes[0][0].set_ylabel("Information coefficient", color=TEXT_MUTED, fontsize=9)
    handles = [Patch(color=SERIES[i], label=name) for i, (_k, _h, name) in enumerate(windows)]
    if band:
        handles.append(Patch(color="#efefef", label="95% range of random scores"))
    fig.legend(
        handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=8, labelcolor=TEXT
    )
    fig.suptitle(
        "Rank correlation between score and abnormal return",
        x=0.01,
        ha="left",
        color=TEXT,
        fontsize=11,
    )
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def chart_quintiles(results: EvaluationResults, scorer: str, path: Path) -> None:
    plt = _pyplot()

    panels = [
        ("reaction", 1, "First-day reaction (not tradable)"),
        ("tradable", 3, "Tradable, 3 days"),
    ]
    fig, axes = plt.subplots(1, 2, figsize=(8, 3.6), dpi=150, sharey=True)
    for ax, (kind, horizon, title) in zip(axes, panels, strict=True):
        row = find(results.metrics, scorer, "tone", kind, horizon)
        values = [v * 10_000 for v in row.group_means] if row else []
        bars = ax.bar(range(1, len(values) + 1), values, color=SERIES[0], width=0.7, zorder=2)
        for bar, value in zip(bars, values, strict=True):
            ax.annotate(
                f"{value:.0f}",
                (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                xytext=(0, 3 if value >= 0 else -11),
                textcoords="offset points",
                ha="center",
                fontsize=8,
                color=TEXT,
            )
        ax.axhline(0, color=NEUTRAL, linewidth=0.8)
        ax.margins(y=0.18)
        ax.set_xticks(range(1, 6), ["1\nmost\nnegative", "2", "3", "4", "5\nmost\npositive"])
        ax.set_title(title, loc="left", color=TEXT, fontsize=10)
        _style_axes(ax)
    axes[0].set_ylabel("Avg abnormal return (bp)", color=TEXT_MUTED, fontsize=9)
    fig.suptitle(
        f"{SCORER_LABELS[scorer]} tone groups: average move vs. the market",
        x=0.01,
        ha="left",
        color=TEXT,
        fontsize=11,
    )
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def spread_labels(positions: list[float], min_gap: float) -> list[float]:
    """Move label heights apart so no two are closer than min_gap.

    Labels that crowd together are spread evenly around their average
    height. Labels with room to spare stay where they are.
    """
    order = sorted(range(len(positions)), key=lambda i: positions[i])
    groups: list[list[int]] = []
    for i in order:
        groups.append([i])
        while len(groups) > 1 and _group_bottom(groups[-1], positions, min_gap) < (
            _group_bottom(groups[-2], positions, min_gap) + len(groups[-2]) * min_gap
        ):
            last = groups.pop()
            groups[-1].extend(last)
    result = [0.0] * len(positions)
    for group in groups:
        bottom = _group_bottom(group, positions, min_gap)
        for k, i in enumerate(group):
            result[i] = bottom + k * min_gap
    return result


def _group_bottom(group: list[int], positions: list[float], min_gap: float) -> float:
    centre = sum(positions[i] for i in group) / len(group)
    return centre - (len(group) - 1) * min_gap / 2


def chart_backtest(results: EvaluationResults, path: Path) -> None:
    plt = _pyplot()

    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
    ends: list[tuple[object, float]] = []
    for i, (name, curve) in enumerate(list(results.equity_curves.items())[: len(SERIES)]):
        scorer, feature = name.split(":")
        label = f"{SCORER_LABELS[scorer]}: {FEATURE_LABELS[feature].lower()}"
        values = (curve - 1) * 100
        ax.plot(list(values.index), list(values.values), color=SERIES[i], linewidth=2, label=label)
        ends.append((values.index[-1], float(values.iloc[-1])))
    low, high = ax.get_ylim()
    heights = spread_labels([y for _, y in ends], min_gap=(high - low) * 0.05)
    for (x, y), label_y in zip(ends, heights, strict=True):
        ax.annotate(
            f"{y:+.0f}%",
            (x, label_y),
            xytext=(4, 0),
            textcoords="offset points",
            va="center",
            fontsize=8,
            color=TEXT,
        )
    ax.axhline(0, color=NEUTRAL, linewidth=0.8)
    ax.set_ylabel("Cumulative return after costs (%)", color=TEXT_MUTED, fontsize=9)
    ax.set_title(
        f"Long-short backtest, 3-day hold, {results.cost_bps:.0f} bp per trade",
        loc="left",
        color=TEXT,
        fontsize=11,
    )
    _style_axes(ax)
    ax.legend(
        frameon=False,
        fontsize=8,
        labelcolor=TEXT,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.08),
        ncol=2,
    )
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def generated_section(results: EvaluationResults, image_dir: str) -> str:
    counts = ", ".join(f"{SCORER_LABELS.get(k, k)}: {v}" for k, v in results.n_events.items())
    base = results.random_baseline
    parts = [
        BEGIN,
        "",
        f"_Generated {results.created[:10]} by `earnings-sentiment evaluate`. "
        f"Scored earnings releases per scorer: {counts}. "
        f"Trading cost: {results.cost_bps:.0f} bp per trade, paid on entry and on exit._",
        "",
        f"![IC by scorer]({image_dir}/ic_by_scorer.png)",
        "",
        'How to read the tables: "IC, all events" ranks every event together. '
        '"IC, quarterly average" computes the IC within each calendar quarter and '
        "averages them; its t-stat says how steady that average is across quarters "
        "(above 2 or below -2 is unlikely to be luck alone). The top-minus-bottom "
        "gap and its t-stat are also measured within quarters.",
        "",
        "### Tradable returns (enter at the first open after the release)",
        "",
        metrics_table(results, "tradable"),
        "",
        "### First reaction (close before the release to close after; not tradable)",
        "",
        metrics_table(results, "reaction"),
        "",
    ]
    if "finbert" in results.n_events:
        parts += [f"![FinBERT tone groups]({image_dir}/quintiles_finbert.png)", ""]
    parts += [
        "### Long-short backtest",
        "",
        f"![Backtest]({image_dir}/backtest.png)",
        "",
        backtest_table(results),
        "",
    ]
    if base:
        parts += [
            f"No-signal baseline ({base['runs']} runs with random scores): average IC "
            f"{fmt(base['ic_mean'])}; 95% of runs had |IC| below {fmt(base['ic_p95'])} and a "
            f"top-minus-bottom gap smaller than {pct(base['spread_p95'])} in size. "
            f"A real signal should beat these.",
            "",
        ]
    if results.fomc:
        parts += ["### Fed statements vs. the market (SPY)", "", fomc_table(results), ""]
    parts.append(END)
    return "\n".join(parts)


def write_report(
    results: EvaluationResults, path: Path = Path("docs/results.md"), image_dir: str = "img"
) -> Path:
    images = path.parent / image_dir
    images.mkdir(parents=True, exist_ok=True)
    chart_ic(results, images / "ic_by_scorer.png")
    if "finbert" in results.n_events:
        chart_quintiles(results, "finbert", images / "quintiles_finbert.png")
    if results.equity_curves:
        chart_backtest(results, images / "backtest.png")
    section = generated_section(results, image_dir)
    if path.exists() and BEGIN in path.read_text():
        text = path.read_text()
        start, end = text.index(BEGIN), text.index(END) + len(END)
        path.write_text(text[:start] + section + text[end:])
    else:
        path.write_text("# Results\n\n" + section + "\n")
    return path
