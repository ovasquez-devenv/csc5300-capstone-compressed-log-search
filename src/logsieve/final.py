"""Build the final submission files from the saved Week 15 measurement.

Nothing in this module times anything. It reads the processed tables that
the measurement run already wrote under ``analysis/tables``, derives a few
numbers from them (break even query counts and the run to run spread),
draws three extra charts, copies the plots and tables under ``results/``,
and writes ``docs/final_report.pdf`` and ``slides/final_presentation.pptx``.

Every derived number is arithmetic on a measured median, mean, or standard
deviation. A table that is missing leaves its tokens in place, the same
rule the Week 15 publisher follows.
"""

from __future__ import annotations

import csv
import math
import shutil
from pathlib import Path

from logsieve.office_pptx import Deck, fit_in_frame, png_pixel_size

SIZE_LABELS: tuple[str, ...] = ("1mb", "2mb", "5mb", "10mb", "20mb")
BUILDERS: tuple[str, ...] = ("doubling", "radix", "dc3")
FINAL_TITLE = "LogSieve: Final Technical Report"

NAVY = "1B3A4B"
TEAL = "2F6F7E"
GOLD = "B0862C"
INK = "1F2933"
MUTED = "5C6B73"
WHITE = "FFFFFF"
PAPER = "F4F7F8"
PALE = "D5DEE2"


def read_table(path: Path) -> list[dict[str, str]]:
    """Read one processed CSV table, or return an empty list if it is absent.

    Args:
        path: The CSV file written by the measurement run.

    Returns:
        One dict per row, keyed by the header, with the raw strings.
    """

    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _float(row: dict[str, str], key: str) -> float | None:
    """Return ``row[key]`` as a float, or None when it is blank or not a number."""

    raw = (row.get(key) or "").replace(",", "").strip()
    if raw == "":
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def breakeven_rows(tables_dir: Path) -> list[dict[str, float | str]]:
    """Queries needed before the FM-index build pays for itself.

    For each size label the build cost is the median FM-index total build
    time from ``fm_phases.csv``. The saving per query is the workload median
    count time of the baseline minus the workload median of the FM-index,
    both from ``count_latency.csv``. The break even point is the build cost
    divided by that saving, rounded up. A baseline that is not faster to
    beat (saving of zero or less) gets no row.

    Args:
        tables_dir: The ``analysis/tables`` folder.

    Returns:
        Rows with the label, text bytes, baseline name, build seconds,
        saving per query in seconds, and the break even query count.
    """

    phases = read_table(tables_dir / "fm_phases.csv")
    counts = read_table(tables_dir / "count_latency.csv")
    build = {
        row["label"]: _float(row, "median_seconds")
        for row in phases
        if row.get("phase") == "total"
    }
    sizes = {row["label"]: _float(row, "text_bytes") for row in phases}
    workload: dict[tuple[str, str], float | None] = {
        (row["method"], row["label"]): _float(row, "workload_median_seconds")
        for row in counts
    }
    rows: list[dict[str, float | str]] = []
    for label in SIZE_LABELS:
        build_s = build.get(label)
        fm_q = workload.get(("fm", label))
        if build_s is None or fm_q is None:
            continue
        for baseline in ("find", "naive"):
            base_q = workload.get((baseline, label))
            if base_q is None:
                continue
            saving = base_q - fm_q
            if saving <= 0:
                continue
            rows.append(
                {
                    "label": label,
                    "text_bytes": sizes.get(label) or 0.0,
                    "baseline": baseline,
                    "build_seconds": build_s,
                    "saving_seconds": saving,
                    # The tiny offset keeps float noise such as 999.9999999 from rounding up.
                    "queries": float(math.ceil(build_s / saving - 1e-9)),
                }
            )
    return rows


def variance_rows(tables_dir: Path) -> list[dict[str, float | str]]:
    """Coefficient of variation of each suffix array build series.

    The coefficient of variation is the sample standard deviation divided by
    the mean, written as a percent. It shows how much the five trials moved
    relative to their own size.

    Args:
        tables_dir: The ``analysis/tables`` folder.

    Returns:
        Rows with the builder, label, text bytes, mean, standard deviation,
        and the percent.
    """

    rows: list[dict[str, float | str]] = []
    for row in read_table(tables_dir / "sa_build.csv"):
        mean = _float(row, "mean_seconds")
        std = _float(row, "std_seconds")
        if not mean or std is None:
            continue
        rows.append(
            {
                "algorithm": row.get("algorithm", ""),
                "label": row.get("label", ""),
                "text_bytes": _float(row, "text_bytes") or 0.0,
                "mean_seconds": mean,
                "std_seconds": std,
                "cv_pct": 100.0 * std / mean,
            }
        )
    return rows


def derived_metrics(tables_dir: Path) -> dict[str, str]:
    """Tokens for the final report that are arithmetic on measured values.

    Keys look like ``breakeven_find_20mb_queries`` and
    ``cv_doubling_20mb_pct``. Percent values are already formatted with one
    decimal place.
    """

    metrics: dict[str, str] = {}
    for row in breakeven_rows(tables_dir):
        key = "breakeven_%s_%s_queries" % (row["baseline"], row["label"])
        metrics[key] = str(int(float(row["queries"])))
    cvs: list[float] = []
    for row in variance_rows(tables_dir):
        key = "cv_%s_%s_pct" % (row["algorithm"], row["label"])
        metrics[key] = "%.1f" % float(row["cv_pct"])
        cvs.append(float(row["cv_pct"]))
    if cvs:
        metrics["cv_min_pct"] = "%.1f" % min(cvs)
        metrics["cv_max_pct"] = "%.1f" % max(cvs)
    return metrics


def markdown_table(tables_dir: Path, name: str) -> str | None:
    """Return the Markdown table the measurement run saved as ``name.md``.

    Any heading or note lines above the table are dropped so the report
    keeps its own caption.
    """

    path = tables_dir / ("%s.md" % name)
    if not path.is_file():
        return None
    lines = [
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip().startswith("|")
    ]
    return "\n".join(lines) if lines else None


def fill_tables(text: str, tables_dir: Path) -> str:
    """Replace ``{{RESULT:table:name}}`` with the saved Markdown table."""

    import re

    def replace(match: "re.Match[str]") -> str:
        table = markdown_table(tables_dir, match.group(1))
        return table if table is not None else match.group(0)

    return re.sub(r"\{\{RESULT:table:([a-z0-9_]+)\}\}", replace, text)


def write_derived_tables(tables_dir: Path) -> list[str]:
    """Save the break even and spread rows as CSV and Markdown tables.

    These sit next to the other processed tables so the report can embed
    them with ``{{RESULT:table:breakeven}}`` and ``{{RESULT:table:build_variance}}``.
    """

    names = {"find": "str.find", "naive": "naive scan"}
    written: list[str] = []
    breakeven = breakeven_rows(tables_dir)
    if breakeven:
        with (tables_dir / "breakeven.csv").open(
            "w", encoding="utf-8", newline=""
        ) as handle:
            writer = csv.writer(handle)
            writer.writerow(
                [
                    "label",
                    "text_bytes",
                    "baseline",
                    "build_median_seconds",
                    "saving_per_query_seconds",
                    "breakeven_queries",
                ]
            )
            for row in breakeven:
                writer.writerow(
                    [
                        row["label"],
                        int(float(row["text_bytes"])),
                        row["baseline"],
                        row["build_seconds"],
                        row["saving_seconds"],
                        int(float(row["queries"])),
                    ]
                )
        lines = [
            "| Label | Text bytes | Baseline | FM-index build median s | Saving per query ms | Break even queries |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for row in breakeven:
            lines.append(
                "| %s | {:,} | %s | %.3f | %.4f | {:,} |".format(
                    int(float(row["text_bytes"])), int(float(row["queries"]))
                )
                % (
                    row["label"],
                    names.get(str(row["baseline"]), row["baseline"]),
                    float(row["build_seconds"]),
                    1000.0 * float(row["saving_seconds"]),
                )
            )
        (tables_dir / "breakeven.md").write_text(
            "\n".join(lines) + "\n", encoding="utf-8"
        )
        written += ["breakeven.csv", "breakeven.md"]
    variance = variance_rows(tables_dir)
    if variance:
        with (tables_dir / "build_variance.csv").open(
            "w", encoding="utf-8", newline=""
        ) as handle:
            writer = csv.writer(handle)
            writer.writerow(
                [
                    "algorithm",
                    "label",
                    "text_bytes",
                    "mean_seconds",
                    "std_seconds",
                    "cv_percent",
                ]
            )
            for row in variance:
                writer.writerow(
                    [
                        row["algorithm"],
                        row["label"],
                        int(float(row["text_bytes"])),
                        row["mean_seconds"],
                        row["std_seconds"],
                        row["cv_pct"],
                    ]
                )
        lines = [
            "| Builder | Label | Mean s | Std s | Coefficient of variation, percent |",
            "| --- | --- | --- | --- | --- |",
        ]
        for row in variance:
            lines.append(
                "| %s | %s | %.3f | %.4f | %.1f |"
                % (
                    row["algorithm"],
                    row["label"],
                    float(row["mean_seconds"]),
                    float(row["std_seconds"]),
                    float(row["cv_pct"]),
                )
            )
        (tables_dir / "build_variance.md").write_text(
            "\n".join(lines) + "\n", encoding="utf-8"
        )
        written += ["build_variance.csv", "build_variance.md"]
    return written


def draw_extra_charts(output_root: Path, seed: int, repeats: int) -> list[str]:
    """Draw the three charts that only re-plot saved tables.

    ``e9_build_variance`` is the coefficient of variation per builder and
    size, ``e10_count_methods`` is every count method at the 5 MB prefix,
    and ``e11_breakeven`` is the break even query count against size.
    """

    from logsieve.charts import (
        chart_breakeven,
        chart_build_variance,
        chart_count_methods,
    )

    tables_dir = output_root / "analysis" / "tables"
    chart_dir = output_root / "analysis" / "charts"
    written: list[str] = []
    variance = variance_rows(tables_dir)
    if variance:
        out = chart_build_variance(
            chart_dir / "e9_build_variance.png", variance, seed, repeats
        )
        if out:
            written.append(out)
    counts = []
    for row in read_table(tables_dir / "count_latency.csv"):
        if row.get("label") != "5mb":
            continue
        median = _float(row, "median_seconds")
        std = _float(row, "std_seconds")
        workload = _float(row, "workload_median_seconds")
        if median is None:
            continue
        counts.append(
            {
                "method": row.get("method", ""),
                "median_seconds": median,
                "std_seconds": std or 0.0,
                "workload_median_seconds": workload or 0.0,
            }
        )
    if counts:
        out = chart_count_methods(
            chart_dir / "e10_count_methods.png", counts, seed, repeats
        )
        if out:
            written.append(out)
    breakeven = breakeven_rows(tables_dir)
    if breakeven:
        out = chart_breakeven(chart_dir / "e11_breakeven.png", breakeven, seed, repeats)
        if out:
            written.append(out)
    return written


def copy_results(output_root: Path) -> dict[str, int]:
    """Copy the charts to ``results/plots`` and the tables to ``results/processed``.

    The measurement run keeps its own copies under ``analysis/``. The final
    submission asks for the plots and the processed tables under
    ``results/``, so they are copied there byte for byte.
    """

    chart_dir = output_root / "analysis" / "charts"
    tables_dir = output_root / "analysis" / "tables"
    plots = output_root / "results" / "plots"
    processed = output_root / "results" / "processed"
    plots.mkdir(parents=True, exist_ok=True)
    processed.mkdir(parents=True, exist_ok=True)
    n_plots = 0
    for png in sorted(chart_dir.glob("*.png")):
        shutil.copyfile(png, plots / png.name)
        n_plots += 1
    n_tables = 0
    for table in sorted(tables_dir.glob("*")):
        if table.suffix in (".csv", ".md") and table.name != "README.md":
            shutil.copyfile(table, processed / table.name)
            n_tables += 1
    return {"plots": n_plots, "tables": n_tables}


def build_final_slides(
    target: Path,
    metrics: dict[str, str],
    chart_dir: Path,
    figure: Path,
) -> int:
    """Write the 16 slide final presentation and return the slide count.

    Slides 1 to 15 follow the structure in the final project guide, and
    slide 16 is the Questions slide. Numbers come from ``metrics`` and stay
    as tokens when a key is missing.

    Args:
        target: Where to write ``final_presentation.pptx``.
        metrics: Saved metrics, already merged with the derived ones.
        chart_dir: The folder of chart PNGs.
        figure: The architecture diagram PNG.
    """

    from logsieve.publish import format_count_phrase, format_metric

    deck = Deck()

    def value(key: str) -> str:
        """Formatted metric, or the token if the run did not record it."""
        if key in metrics and metrics[key] != "":
            return format_metric(key, str(metrics[key]))
        return "{{RESULT:%s}}" % key

    def count_value(key: str) -> str:
        """Count time phrase in microseconds, or the token."""
        if key in metrics and metrics[key] != "":
            return format_count_phrase(str(metrics[key]))
        return "{{RESULT:%s}}" % key

    def page(title: str, number: int):
        """A content slide with the header bar, the title, and the footer."""
        slide = deck.add_slide()
        slide.rect(0, 0, 13.333, 7.5, PAPER)
        slide.rect(0, 0, 0.18, 7.5, NAVY)
        slide.text(0.5, 0.28, 12.2, 0.55, title, size=30, bold=True, color=NAVY)
        slide.rect(0.5, 0.95, 2.2, 0.03, GOLD)
        slide.text(
            0.45,
            7.08,
            10.5,
            0.32,
            "LogSieve  |  CSC 5300  |  Omar Vasquez  |  Final presentation",
            size=12,
            color=MUTED,
        )
        slide.text(
            12.2, 7.08, 0.8, 0.32, str(number), size=12, color=MUTED, align="right"
        )
        return slide

    def picture(slide, path: Path, x: float, y: float, w: float, h: float) -> None:
        """Place a PNG inside the frame without stretching it."""
        if path.is_file():
            x, y, w, h = fit_in_frame(x, y, w, h, *png_pixel_size(path.read_bytes()))
            slide.picture(str(path), x, y, w, h)
            return
        slide.rect(x, y, w, h, WHITE, line=TEAL, rounded=True)
        slide.text(
            x + 0.3,
            y + 0.35,
            w - 0.6,
            h - 0.5,
            "{{RESULT:chart:%s}}" % path.stem,
            size=16,
            color=MUTED,
        )

    def chart(name: str) -> Path:
        """Path of one chart PNG by name."""
        return chart_dir / ("%s.png" % name)

    # 1. Title and overview
    slide = deck.add_slide()
    slide.rect(0, 0, 13.333, 7.5, NAVY)
    slide.text(
        0.8,
        1.3,
        11.5,
        0.4,
        "CSC 5300 Advanced Algorithms  |  Fall 2026",
        size=16,
        color=GOLD,
    )
    slide.text(0.8, 1.85, 11.5, 1.1, "LogSieve", size=54, bold=True, color=WHITE)
    slide.text(
        0.8,
        3.1,
        11.5,
        1.0,
        "A compressed full text index for fast security log search",
        size=26,
        color=WHITE,
    )
    slide.text(
        0.8,
        4.2,
        11.5,
        0.6,
        "Build the index once, then answer every exact question from the index instead of the log.",
        size=18,
        color=PALE,
    )
    slide.text(
        0.8,
        5.2,
        11,
        1.5,
        "Omar Vasquez\nAdvisor: Dr. Moody Amakobe\nConcordia University Texas\nFinal presentation",
        size=18,
        color=PALE,
    )

    # 2. Motivation
    slide = page("Motivation: exact questions about big logs", 2)
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.5,
        [
            "Who cares: anyone who answers questions from logs, like the analyst or the admin on call. A big part of my own workday is exactly that.",
            "Each answer has to be exact. Did this address show up? Did this user fail a password? Is this short token anywhere in yesterday's log?",
            "The strings are usually pieces of a line, so an index built on whole words cannot find them.",
            "Why the naive approach fails: a full scan works, but it rereads the whole file for every new question, and logs keep growing.",
            "The need: build an index once, keep it small, and answer every later question from it, with the line number of each hit.",
        ],
        size=21,
    )

    # 3. Problem definition
    slide = page("Problem definition", 3)
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.5,
        [
            "Input: a log file read as bytes, lines joined with one newline, plus one sentinel byte that may not occur in the file.",
            "Output: the exact count of a byte pattern, overlaps allowed, and on request the 1 based line number and line text of every hit.",
            "Constraints: one normal Windows PC with 8 to 16 GB of RAM, plain Python 3.14.7 with numpy, and every answer must match a naive scan.",
            "Performance goals: count time that does not grow with the log, an index smaller than a plain suffix array, and a build of seconds, not hours.",
            "Questions measured: count time against size, space, the sample rate tradeoff for locate, and when a one pass watch list scan wins.",
        ],
        size=20,
    )

    # 4. Related work: algorithms
    slide = page("Related work: the algorithms", 4)
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.5,
        [
            "Online scans: Knuth, Morris, and Pratt (1977) find one pattern in O(n + m); Aho and Corasick (1975) find a whole set in one pass.",
            "Suffix arrays: Manber and Myers (1993) answer a substring query in O(m log n) after an O(n log squared n) doubling build.",
            "Linear time construction: the skew algorithm, DC3, from Kärkkäinen, Sanders, and Burkhardt (2006).",
            "Compression: the Burrows and Wheeler (1994) transform, and the FM-index of Ferragina and Manzini (2000), which counts in O(m log sigma).",
            "Streaming summaries: the Count-Min sketch of Cormode and Muthukrishnan (2005) never underestimates a frequency.",
            "Course base: Amakobe section 10.3, section 10.5, section 12.5.2, and section 13.4.2.",
        ],
        size=19,
    )

    # 5. Related work: systems and limitations
    slide = page("Related work: industry systems and the gap", 5)
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.5,
        [
            "Bowtie (Langmead and colleagues, 2009) runs DNA alignment on an FM-index: a long repetitive reference and many short queries.",
            "The Elasticsearch wildcard field (Harwood, 2020) exists because people search for strings inside strings in operational data.",
            "The Succinct Data Structure Library (Gog and colleagues, 2014) is the fast C++ engineering of these structures.",
            "Ferragina and colleagues (2009) showed that measured constants, not the asymptotics, decide the winner.",
            "The gap I aim at: most published timings are on general text or genomes in C++. Few are on security logs, in Python, with the seed, the machine, and the variance written down.",
        ],
        size=19,
    )

    # 6. Solution: suffix array builders
    slide = page("My solution: three suffix array builders", 6)
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.5,
        [
            "Everything starts with the suffix array, so I built it three ways and timed all three on the same bytes.",
            "Prefix doubling: sort suffixes by a pair of ranks with numpy.lexsort, doubling the window each pass. O(n log squared n).",
            "Radix doubling: the same rank update with two stable counting sorts per pass. O(n log n).",
            "DC3: sort the positions not divisible by three, recurse if names repeat, then merge in constant time per step. T(n) = T(2n/3) + O(n), so O(n).",
            "All three are checked against a direct sort of the suffixes in the tests.",
        ],
        size=20,
    )

    # 7. Solution: FM-index
    slide = page("My solution: the FM-index and the controls", 7)
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.5,
        [
            "The BWT is one pass over the suffix array, and a wavelet tree on byte values answers rank in O(log sigma).",
            "Backward search matches the pattern from the right: one C table lookup and two rank calls per character, so count is O(m log sigma), no matter how many hits.",
            "Locate walks the LF map to a sampled row. With sample rate k, one hit costs O(k log sigma).",
            "The rank directory samples the 1 bit count every 512 bits (Amakobe section 12.5.2 and section 12.5.3).",
            "Controls stay in the program: naive scan, KMP, str.find, binary search on the suffix array, and Aho-Corasick for watch lists.",
        ],
        size=20,
    )

    # 8. Architecture diagram
    slide = page("Architecture", 8)
    picture(slide, figure, 0.5, 1.2, 8.2, 5.6)
    slide.bullets(
        8.9,
        1.3,
        4.1,
        5.5,
        [
            "Data layer: Loghub OpenSSH log, ingest, sentinel, line offsets.",
            "Index layer: suffix array, BWT, wavelet tree, samples.",
            "Query layer: backward search, then the line table.",
            "Evaluation layer: seeded workload, CSV tables, charts, report.",
        ],
        size=17,
    )

    # 9. Implementation highlights
    slide = page("Implementation highlights", 9)
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.5,
        [
            "Modules: src/logsieve for the index, src/algorithms for DC3, radix doubling, and the block index, src/data_structures for the sketch, src/utils for config and timing.",
            "Scalability: int32 numpy arrays instead of Python lists, and the full suffix array is dropped once the samples exist.",
            "A block index splits a long log into FM-indexes with an overlap, and a pattern longer than the overlap falls back to a scan, so it stays exact.",
            "New this term: a Count-Min sketch that keeps its own candidate list of heavy keys while it reads the stream.",
            "Reproducible: one command reads analysis/config.yaml, times everything with seed 5300, and rebuilds the tables, charts, report, and slides. Tests run with pytest -v.",
        ],
        size=19,
    )

    # 10. Results: build time
    slide = page("Results: suffix array build time", 10)
    slide.bullets(
        0.45,
        1.25,
        5.6,
        5.6,
        [
            "At 20 MB the medians were %s for doubling, %s for radix, and %s for DC3."
            % (
                value("sa_doubling_20mb_median_s"),
                value("sa_radix_20mb_median_s"),
                value("sa_dc3_20mb_median_s"),
            ),
            "Doubling has standard deviation %s over five trials at that size."
            % value("sa_doubling_20mb_std_s"),
            "The linear time builder lost on constants: numpy sorts in C, while my counting sorts loop in Python.",
            "The suffix array is still most of the FM-index build.",
        ],
        size=17,
    )
    picture(slide, chart("e1_sa_build_time"), 6.2, 1.2, 6.8, 5.6)

    # 11. Results: count and memory
    slide = page("Results: count time and memory", 11)
    slide.bullets(
        0.45,
        1.25,
        5.6,
        5.6,
        [
            "Workload median count at 20 MB: suffix array %s, FM-index %s, str.find %s."
            % (
                count_value("count_sa_20mb_workload_median_s"),
                count_value("count_fm_20mb_workload_median_s"),
                count_value("count_find_20mb_workload_median_s"),
            ),
            "Space at 20 MB: FM-index %s bytes against %s bytes for the int32 suffix array."
            % (value("space_20mb_fm_bytes"), value("space_20mb_sa_numpy_bytes")),
            "Against str.find the build pays for itself after %s queries at 20 MB."
            % value("breakeven_find_20mb_queries"),
        ],
        size=17,
    )
    picture(slide, chart("e3_count_vs_size"), 6.2, 1.15, 6.8, 2.85)
    picture(slide, chart("e2_space"), 6.2, 4.05, 6.8, 2.85)

    # 12. Results: locate, watch list, sketch, blocks
    slide = page("Results: locate, watch lists, sketch, blocks", 12)
    slide.bullets(
        0.45,
        1.25,
        5.6,
        5.6,
        [
            "Watch list of 500 patterns at 5 MB: repeated FM-index counts %s, one Aho-Corasick pass %s."
            % (
                value("watch_5mb_fm_500_median_s"),
                value("watch_5mb_aho_500_median_s"),
            ),
            "Locate at 5 MB went from %s at k = 4 to %s at k = 64."
            % (value("locate_k4_median_s"), value("locate_k64_median_s")),
            "The sketch at width 64 recalled %s of the top keys, with a worst overestimate of %s."
            % (value("sketch_w64_recall"), value("sketch_w64_max_overestimate")),
            "Blocks: one index took %s for the query, %s smaller indexes took %s."
            % (
                value("block_single_query_median_s"),
                value("block_small_blocks"),
                value("block_small_query_median_s"),
            ),
        ],
        size=16,
    )
    picture(slide, chart("e5_watch"), 6.2, 1.2, 6.8, 5.6)

    # 13. Discussion
    slide = page("Discussion", 13)
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.5,
        [
            "Why it works: logs repeat themselves, and backward search cost depends on the pattern length, not on the log size or the hit count.",
            "Unexpected: locate got faster as the sample got sparser at 5 MB, the opposite of Week 14. I checked the timer and have not isolated the cause.",
            "Unexpected: one big block was far slower to answer than many small blocks, more than a smaller wavelet rank explains on its own.",
            "What changed: I added radix doubling and DC3 because doubling was the Week 14 bottleneck, and the sketch now finds heavy keys on its own.",
            "In Python, where the inner loop runs matters as much as the bound on paper.",
        ],
        size=20,
    )

    # 14. Limitations and future work
    slide = page("Limitations and future work", 14)
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.5,
        [
            "What did not work: the linear time builder never beat doubling, and the byte shaped wavelet does not shrink on repetition.",
            "Threats to validity (Amakobe section 15.5): CPU frequency not pinned, warm file cache, one PC, one family of logs, five trials.",
            "With more time: suffix array induced sorting (SA-IS), a Huffman shaped wavelet, and a compiled inner loop for rank.",
            "Real deployment would need incremental indexing for a growing log, an index saved to disk per file or per day, and many files at once.",
        ],
        size=20,
    )

    # 15. Conclusion
    slide = page("Conclusion", 15)
    slide.bullets(
        0.55,
        1.3,
        12.2,
        5.5,
        [
            "Impact: an exact substring index for security logs that runs on one normal PC and answers from the index instead of rereading the log.",
            "Success: the FM-index is smaller than the int32 suffix array and its count stays in microseconds as the log grows to 20 MB.",
            "Success: every timing was checked against a naive scan, and every table keeps the seed, the trials, and the spread.",
            "Lessons: measure before trusting the asymptotics, write down the variance, and keep the failures in the report.",
        ],
        size=21,
    )

    # 16. Questions
    slide = page("Questions", 16)
    slide.text(
        0.55,
        1.6,
        12,
        1.2,
        "Thank you. I can walk through backward search, the three builders, or any of the results.",
        size=26,
        color=NAVY,
    )
    slide.text(
        0.55,
        3.2,
        12,
        1.0,
        "Repository: github.com/ovasquez-devenv/csc5300-capstone-compressed-log-search",
        size=18,
        color=INK,
    )
    deck.save(target)
    return len(deck.slides)


def publish_final(
    repo: Path, output_root: Path, metrics: dict[str, str], chart_dir: Path
) -> dict[str, str]:
    """Write the final report PDF, the final slides, and the results copies.

    Args:
        repo: Repository root, where ``docs/final_report.md`` is read.
        output_root: Where the outputs go. For a normal run this is ``repo``.
        metrics: Saved metrics, already merged with the narrative sentences.
        chart_dir: The folder of chart PNGs.

    Returns:
        Paths of the files written, keyed by name.
    """

    from logsieve.publish import build_pdf, fill_text

    template_path = repo / "docs" / "final_report.md"
    if not template_path.is_file():
        return {}
    seed_text = str(metrics.get("seed", "5300")).replace(",", "")
    repeat_text = str(metrics.get("repeats", "5")).replace(",", "")
    try:
        seed, repeats = int(float(seed_text)), int(float(repeat_text))
    except ValueError:
        seed, repeats = 5300, 5
    tables_dir = output_root / "analysis" / "tables"
    write_derived_tables(tables_dir)
    draw_extra_charts(output_root, seed, repeats)
    merged = dict(metrics)
    merged.update(derived_metrics(tables_dir))
    counts = copy_results(output_root)

    text = fill_tables(template_path.read_text(encoding="utf-8"), tables_dir)
    report = fill_text(
        text, merged, chart_dir, image_prefix="analysis/charts", image_mode="html"
    )
    pdf_path = output_root / "docs" / "final_report.pdf"
    build_pdf(report, pdf_path, output_root, title=FINAL_TITLE, image_scale=0.6)

    figure = repo / "docs" / "figures" / "architecture.png"
    slides_path = output_root / "slides" / "final_presentation.pptx"
    build_final_slides(slides_path, merged, chart_dir, figure)
    return {
        "final_report_pdf": str(pdf_path),
        "final_slides": str(slides_path),
        "plots_copied": str(counts["plots"]),
        "tables_copied": str(counts["tables"]),
    }
