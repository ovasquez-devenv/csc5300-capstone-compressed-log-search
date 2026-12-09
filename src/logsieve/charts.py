"""Charts for the Week 15 experiments.

Each figure has a title, axis labels, and a note with the seed and the
trial count. Error bars are the sample standard deviation. On a log scale
the lower bar is clipped so it stays positive.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

matplotlib.rcParams.update(
    {
        "font.size": 11,
        "axes.titlesize": 13,
        "axes.labelsize": 11,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "axes.grid": True,
        "grid.alpha": 0.35,
    }
)

_COLORS = ("#1B3A4B", "#2F6F7E", "#B0862C", "#8C4A3A", "#4D6A4B", "#5C6B73")


def _annotate(ax: "plt.Axes", seed: int, repeats: int) -> None:
    """Write the seed and the trial count in the corner of a chart."""

    ax.text(
        0.01,
        0.02,
        "seed %d, trials %d" % (seed, repeats),
        transform=ax.transAxes,
        fontsize=8,
        color="#444444",
    )


def _save(fig: "plt.Figure", path: Path) -> str:
    """Lay out, save at 140 dots per inch, and close one figure."""

    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)
    return str(path)


def _yerr(medians: list[float], stds: list[float]) -> list[list[float]]:
    low = []
    high = []
    for median, std in zip(medians, stds):
        std = max(0.0, float(std))
        low.append(min(std, float(median) * 0.999) if median else 0.0)
        high.append(std)
    return [low, high]


def chart_sa_build(path: Path, rows: list[dict], seed: int, repeats: int) -> str | None:
    """Median suffix array build time against text bytes, one line per builder."""

    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(8, 5))
    algorithms = []
    for row in rows:
        if row["algorithm"] not in algorithms:
            algorithms.append(row["algorithm"])
    for color, algorithm in zip(_COLORS, algorithms):
        subset = sorted(
            (row for row in rows if row["algorithm"] == algorithm),
            key=lambda row: row["text_bytes"],
        )
        xs = [row["text_bytes"] for row in subset]
        ys = [row["median_seconds"] for row in subset]
        yerr = _yerr(ys, [row["std_seconds"] for row in subset])
        ax.errorbar(
            xs,
            ys,
            yerr=yerr,
            marker="o",
            color=color,
            label=algorithm,
            capsize=3,
        )
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("text bytes")
    ax.set_ylabel("median build time (seconds)")
    ax.set_title("Suffix array build time")
    ax.legend(title="builder")
    _annotate(ax, seed, repeats)
    return _save(fig, path)


def chart_fm_phases(
    path: Path, rows: list[dict], seed: int, repeats: int
) -> str | None:
    """Median FM-index build time by phase."""

    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(8, 5))
    phases = []
    for row in rows:
        if row["phase"] not in phases:
            phases.append(row["phase"])
    for color, phase in zip(_COLORS, phases):
        subset = sorted(
            (row for row in rows if row["phase"] == phase),
            key=lambda row: row["text_bytes"],
        )
        ax.plot(
            [row["text_bytes"] for row in subset],
            [row["median_seconds"] for row in subset],
            marker="o",
            color=color,
            label=phase,
        )
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("text bytes")
    ax.set_ylabel("median seconds")
    ax.set_title("FM-index build time by phase")
    ax.legend()
    _annotate(ax, seed, repeats)
    return _save(fig, path)


def chart_space(path: Path, rows: list[dict], seed: int, repeats: int) -> str | None:
    """Allocated bytes for the text, the int32 suffix array, and the FM-index."""

    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(8.5, 5))
    labels = ["%s\n%d B" % (row["label"], row["text_bytes"]) for row in rows]
    xpos = np.arange(len(labels))
    width = 0.25
    ax.bar(
        xpos - width,
        [row["text_bytes"] for row in rows],
        width,
        label="text",
        color=_COLORS[0],
    )
    ax.bar(
        xpos,
        [row["sa_numpy_bytes"] for row in rows],
        width,
        label="suffix array int32",
        color=_COLORS[1],
    )
    ax.bar(
        xpos + width,
        [row["fm_index_bytes"] for row in rows],
        width,
        label="FM-index",
        color=_COLORS[2],
    )
    ax.set_xticks(xpos, labels)
    ax.set_ylabel("bytes")
    ax.set_title("Space of the text, the suffix array, and the FM-index")
    ax.legend()
    _annotate(ax, seed, repeats)
    return _save(fig, path)


def chart_count_vs_size(
    path: Path, rows: list[dict], seed: int, repeats: int
) -> str | None:
    """Workload median count time against text bytes."""

    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(8, 5))
    methods = []
    for row in rows:
        if row["method"] not in methods:
            methods.append(row["method"])
    for color, method in zip(_COLORS, methods):
        subset = sorted(
            (row for row in rows if row["method"] == method),
            key=lambda row: row["text_bytes"],
        )
        ax.plot(
            [row["text_bytes"] for row in subset],
            [row["workload_median_seconds"] for row in subset],
            marker="o",
            color=color,
            label=method,
        )
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("text bytes")
    ax.set_ylabel("median count time (seconds)")
    ax.set_title("Count time against text size")
    ax.legend()
    _annotate(ax, seed, repeats)
    return _save(fig, path)


def chart_count_vs_length(
    path: Path, rows: list[dict], seed: int, repeats: int
) -> str | None:
    """Median count time against pattern length at one text size."""

    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(8, 5))
    methods = []
    for row in rows:
        if row["method"] not in methods:
            methods.append(row["method"])
    for color, method in zip(_COLORS, methods):
        subset = sorted(
            (row for row in rows if row["method"] == method),
            key=lambda row: row["pattern_len"],
        )
        ys = [row["median_seconds"] for row in subset]
        yerr = _yerr(ys, [row["std_seconds"] for row in subset])
        ax.errorbar(
            [row["pattern_len"] for row in subset],
            ys,
            yerr=yerr,
            marker="o",
            color=color,
            label=method,
            capsize=3,
        )
    label = rows[0].get("label", "")
    nbytes = rows[0].get("text_bytes", 0)
    ax.set_xlabel("pattern length (bytes)")
    ax.set_ylabel("median count time (seconds)")
    ax.set_title("Count time by pattern length (%s, %d bytes)" % (label, nbytes))
    ax.legend()
    _annotate(ax, seed, repeats)
    return _save(fig, path)


def chart_sample_rate(
    path: Path, rows: list[dict], seed: int, repeats: int
) -> str | None:
    """Locate time and sample bytes against the sample rate k."""

    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(8, 5))
    subset = sorted(rows, key=lambda row: row["sample_rate"])
    xs = [row["sample_rate"] for row in subset]
    ys = [row["median_seconds"] for row in subset]
    yerr = _yerr(ys, [row["std_seconds"] for row in subset])
    ax.errorbar(
        xs,
        ys,
        yerr=yerr,
        marker="o",
        color=_COLORS[0],
        label="median locate time",
        capsize=3,
    )
    ax.set_xlabel("suffix array sample rate k")
    ax.set_ylabel("median locate time (seconds)")
    ax2 = ax.twinx()
    ax2.plot(
        xs,
        [row["sample_bytes"] for row in subset],
        marker="s",
        color=_COLORS[2],
        label="sample bytes",
    )
    ax2.set_ylabel("suffix array sample bytes")
    ax2.grid(False)
    handles, labels = ax.get_legend_handles_labels()
    handles2, labels2 = ax2.get_legend_handles_labels()
    # Both lines start high on the left and the locate line drops on the right,
    # so the open space is along the top middle.
    ax2.legend(handles + handles2, labels + labels2, loc="upper center")
    hits = subset[0].get("matches", "")
    ax.set_title("Locate time and sample bytes (pattern hits: %s)" % hits)
    _annotate(ax, seed, repeats)
    return _save(fig, path)


def watch_series_names(rows: list[dict]) -> list[str]:
    """One series name per method, or per method and prefix when sizes differ."""

    labels = {str(row.get("label", "")) for row in rows if row.get("label")}
    split = len(labels) > 1
    series = []
    for row in rows:
        name = str(row["method"])
        if split:
            name = "%s (%s)" % (name, row.get("label", ""))
        if name not in series:
            series.append(name)
    return series


def chart_watch(path: Path, rows: list[dict], seed: int, repeats: int) -> str | None:
    """Watch list time against the number of patterns.

    Rows from more than one prefix are separate series. Joining them on
    pattern count alone draws a vertical line between two sizes.
    """

    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(8, 5))
    series = watch_series_names(rows)
    split = len({str(row.get("label", "")) for row in rows if row.get("label")}) > 1
    for index, name in enumerate(series):
        color = _COLORS[index % len(_COLORS)]
        subset = sorted(
            (
                row
                for row in rows
                if (
                    ("%s (%s)" % (row["method"], row.get("label", "")) == name)
                    if split
                    else str(row["method"]) == name
                )
            ),
            key=lambda row: row["patterns"],
        )
        ys = [row["median_seconds"] for row in subset]
        yerr = _yerr(ys, [row["std_seconds"] for row in subset])
        ax.errorbar(
            [row["patterns"] for row in subset],
            ys,
            yerr=yerr,
            marker="o",
            color=color,
            label=name,
            capsize=3,
        )
    ax.set_xlabel("patterns in the watch list")
    ax.set_ylabel("median seconds")
    ax.set_title("Many patterns: Aho-Corasick, repeated FM-index, repeated KMP")
    ax.legend()
    _annotate(ax, seed, repeats)
    return _save(fig, path)


def chart_sketch(path: Path, rows: list[dict], seed: int, repeats: int) -> str | None:
    """Sketch overestimate and heavy-hitter recall against table width."""

    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(8, 5))
    subset = sorted(rows, key=lambda row: row["width"])
    ax.plot(
        [row["width"] for row in subset],
        [row["max_overestimate"] for row in subset],
        marker="o",
        color=_COLORS[0],
        label="max overestimate",
    )
    ax.set_xlabel("sketch width")
    ax.set_ylabel("max overestimate (counts)")
    ax2 = ax.twinx()
    ax2.plot(
        [row["width"] for row in subset],
        [row["recall"] for row in subset],
        marker="s",
        color=_COLORS[2],
        label="top-k recall",
    )
    ax2.set_ylabel("recall of the exact top keys")
    ax2.set_ylim(-0.05, 1.05)
    ax2.grid(False)
    handles, labels = ax.get_legend_handles_labels()
    handles2, labels2 = ax2.get_legend_handles_labels()
    # The recall line sits at the top, so keep the legend in the open middle.
    ax2.legend(handles + handles2, labels + labels2, loc="center right")
    ax.set_title("Count-Min error and candidate recall")
    _annotate(ax, seed, repeats)
    return _save(fig, path)


def chart_blocks(path: Path, rows: list[dict], seed: int, repeats: int) -> str | None:
    """Block index build time and query time against block size."""

    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(8, 5))
    subset = sorted(rows, key=lambda row: row["block_bytes"])
    xs = [row["block_bytes"] for row in subset]
    ys = [row["build_median_seconds"] for row in subset]
    yerr = _yerr(ys, [row["build_std_seconds"] for row in subset])
    ax.errorbar(
        xs,
        ys,
        yerr=yerr,
        marker="o",
        color=_COLORS[0],
        label="median build time",
        capsize=3,
    )
    ax.set_xlabel("block size (bytes)")
    ax.set_ylabel("median build time (seconds)")
    ax2 = ax.twinx()
    ax2.plot(
        xs,
        [row["query_median_seconds"] for row in subset],
        marker="s",
        color=_COLORS[2],
        label="median query time",
    )
    ax2.set_ylabel("median query time (seconds)")
    ax2.grid(False)
    handles, labels = ax.get_legend_handles_labels()
    handles2, labels2 = ax2.get_legend_handles_labels()
    ax.legend(handles + handles2, labels + labels2, loc="best")
    ax.set_title("Block FM-index build and query time")
    _annotate(ax, seed, repeats)
    return _save(fig, path)


_METHOD_NAMES = {
    "fm": "FM-index",
    "sa": "suffix array",
    "find": "str.find",
    "naive": "naive scan",
    "kmp": "KMP",
}


def chart_build_variance(
    path: Path, rows: list[dict], seed: int, repeats: int
) -> str | None:
    """Coefficient of variation of each suffix array build, grouped by size.

    The bar height is the sample standard deviation over the mean, as a
    percent, so a reader can see how much the trials moved at each size.
    """

    if not rows:
        return None
    labels: list[str] = []
    for row in sorted(rows, key=lambda row: row["text_bytes"]):
        if row["label"] not in labels:
            labels.append(row["label"])
    algorithms: list[str] = []
    for row in rows:
        if row["algorithm"] not in algorithms:
            algorithms.append(row["algorithm"])
    fig, ax = plt.subplots(figsize=(8.5, 5))
    xpos = np.arange(len(labels))
    width = 0.8 / max(1, len(algorithms))
    for index, (color, algorithm) in enumerate(zip(_COLORS, algorithms)):
        lookup = {
            row["label"]: row["cv_pct"] for row in rows if row["algorithm"] == algorithm
        }
        heights = [lookup.get(label, 0.0) for label in labels]
        ax.bar(
            xpos + (index - (len(algorithms) - 1) / 2) * width,
            heights,
            width,
            label=algorithm,
            color=color,
        )
    ax.set_xticks(xpos, [label.replace("mb", " MB") for label in labels])
    ax.set_xlabel("prefix size target")
    ax.set_ylabel("coefficient of variation (percent of the mean)")
    ax.set_title("Run to run spread of the suffix array build")
    ax.legend(title="builder", loc="upper right")
    _annotate(ax, seed, repeats)
    return _save(fig, path)


def chart_count_methods(
    path: Path, rows: list[dict], seed: int, repeats: int
) -> str | None:
    """Every count method at one prefix, on a log scale, with error bars."""

    if not rows:
        return None
    order = ["sa", "fm", "find", "naive", "kmp"]
    rows = sorted(
        rows,
        key=lambda row: order.index(row["method"]) if row["method"] in order else 99,
    )
    names = [_METHOD_NAMES.get(row["method"], row["method"]) for row in rows]
    medians = [row["median_seconds"] * 1000.0 for row in rows]
    stds = [row["std_seconds"] * 1000.0 for row in rows]
    workload = [row["workload_median_seconds"] * 1000.0 for row in rows]
    fig, ax = plt.subplots(figsize=(8.5, 5))
    xpos = np.arange(len(names))
    ax.bar(
        xpos - 0.2,
        medians,
        0.4,
        yerr=_yerr(medians, stds),
        capsize=4,
        color=_COLORS[1],
        label="focus pattern median (error bar is the standard deviation)",
    )
    ax.bar(xpos + 0.2, workload, 0.4, color=_COLORS[2], label="workload median")
    ax.set_yscale("log")
    ax.set_xticks(xpos, names)
    ax.set_ylabel("count time (milliseconds, log scale)")
    ax.set_title("Count time by method at the 5 MB prefix")
    ax.legend(loc="upper left", fontsize=9)
    _annotate(ax, seed, repeats)
    return _save(fig, path)


def chart_breakeven(
    path: Path, rows: list[dict], seed: int, repeats: int
) -> str | None:
    """Queries needed before the FM-index build pays for itself, by size."""

    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(8, 5))
    baselines: list[str] = []
    for row in rows:
        if row["baseline"] not in baselines:
            baselines.append(row["baseline"])
    for color, baseline in zip(_COLORS, baselines):
        subset = sorted(
            (row for row in rows if row["baseline"] == baseline),
            key=lambda row: row["text_bytes"],
        )
        ax.plot(
            [row["text_bytes"] for row in subset],
            [row["queries"] for row in subset],
            marker="o",
            color=color,
            label="against %s" % _METHOD_NAMES.get(baseline, baseline),
        )
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("text bytes (log scale)")
    ax.set_ylabel("count queries to repay the build (log scale)")
    ax.set_title("Break even point of the FM-index build")
    ax.legend(loc="upper left")
    _annotate(ax, seed, repeats)
    return _save(fig, path)
