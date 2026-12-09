"""Checks on the final submission files and the numbers derived for them.

The derived numbers are arithmetic on saved medians, so these tests build a
tiny table fixture and check the arithmetic by hand. The repository checks
confirm the files the final project guide asks for are present.
"""

from __future__ import annotations

import csv
import re
import zipfile
from pathlib import Path

from logsieve.final import (
    breakeven_rows,
    build_final_slides,
    derived_metrics,
    fill_tables,
    variance_rows,
)

ROOT = Path(__file__).resolve().parents[1]


def _write(path: Path, header: list[str], rows: list[list[object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def _fixture(tables: Path) -> None:
    tables.mkdir(parents=True, exist_ok=True)
    _write(
        tables / "fm_phases.csv",
        ["phase", "label", "text_bytes", "median_seconds"],
        [["total", "1mb", 1000, 2.0], ["total", "5mb", 5000, 10.0]],
    )
    _write(
        tables / "count_latency.csv",
        ["method", "label", "workload_median_seconds"],
        [
            ["fm", "1mb", 0.001],
            ["find", "1mb", 0.003],
            ["naive", "1mb", 0.0005],
            ["fm", "5mb", 0.001],
            ["find", "5mb", 0.011],
        ],
    )
    _write(
        tables / "sa_build.csv",
        ["algorithm", "label", "text_bytes", "mean_seconds", "std_seconds"],
        [["doubling", "1mb", 1000, 2.0, 0.5], ["dc3", "1mb", 1000, 4.0, 0.2]],
    )
    (tables / "space.md").write_text(
        "| Label | Bytes |\n| --- | --- |\n| 1mb | 1,000 |\n", encoding="utf-8"
    )


def test_breakeven_divides_build_by_the_saving_and_rounds_up(tmp_path: Path):
    tables = tmp_path / "tables"
    _fixture(tables)
    rows = {(r["baseline"], r["label"]): r for r in breakeven_rows(tables)}
    # 2.0 s build, 0.002 s saved per query -> 1000 queries.
    assert rows[("find", "1mb")]["queries"] == 1000.0
    # 10.0 s build, 0.010 s saved per query -> 1000 queries.
    assert rows[("find", "5mb")]["queries"] == 1000.0
    # The naive scan is faster than the index here, so there is no break even.
    assert ("naive", "1mb") not in rows


def test_variance_is_std_over_mean_and_same_input_gives_same_output(tmp_path: Path):
    tables = tmp_path / "tables"
    _fixture(tables)
    rows = variance_rows(tables)
    assert [round(float(r["cv_pct"]), 6) for r in rows] == [25.0, 5.0]
    first = derived_metrics(tables)
    second = derived_metrics(tables)
    assert first == second
    assert first["cv_doubling_1mb_pct"] == "25.0"
    assert first["cv_min_pct"] == "5.0" and first["cv_max_pct"] == "25.0"


def test_table_tokens_are_filled_or_left_alone(tmp_path: Path):
    tables = tmp_path / "tables"
    _fixture(tables)
    text = "A\n\n{{RESULT:table:space}}\n\n{{RESULT:table:missing}}\n"
    filled = fill_tables(text, tables)
    assert "| 1mb | 1,000 |" in filled
    assert "{{RESULT:table:missing}}" in filled


def test_final_slides_have_fifteen_slides_and_questions(tmp_path: Path):
    target = tmp_path / "final_presentation.pptx"
    count = build_final_slides(target, {"seed": "5300"}, tmp_path, tmp_path / "x.png")
    assert count == 16
    deck = zipfile.ZipFile(target)
    names = deck.namelist()
    assert "ppt/slides/slide16.xml" in names
    assert "ppt/slides/slide17.xml" not in names
    last = deck.read("ppt/slides/slide16.xml").decode("utf-8")
    assert "Questions" in last


def test_final_report_source_has_every_required_section():
    text = (ROOT / "docs" / "final_report.md").read_text(encoding="utf-8")
    for heading in (
        "## Abstract",
        "Introduction and motivation",
        "Related work and literature review",
        "Problem definition",
        "Algorithms and data structures",
        "System architecture",
        "Experimental setup",
        "Results and evaluation",
        "## 8. Discussion",
        "Strengths",
        "Weaknesses",
        "Limitations",
        "Future work",
        "## 9. Conclusion",
        "## References",
        "Appendix",
    ):
        assert heading in text, heading
    assert not re.search("[\u2013\u2014\u201c\u201d\u2018\u2019]", text)


def test_final_submission_files_are_in_the_repository():
    assert (ROOT / "docs" / "final_report.pdf").is_file()
    assert (ROOT / "slides" / "final_presentation.pptx").is_file()
    assert (ROOT / "docs" / "final_report_draft.pdf").is_file()
    assert (ROOT / "slides" / "draft_presentation.pptx").is_file()
    assert (ROOT / "docs" / "proposal.pdf").is_file()
    assert (ROOT / "results" / "summary.md").is_file()
    plots = list((ROOT / "results" / "plots").glob("*.png"))
    assert len(plots) >= 8
    assert list((ROOT / "results" / "processed").glob("*.csv"))
    assert (ROOT / "results" / "raw" / "trials.csv").is_file()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for section in (
        "## Install",
        "## Run",
        "## Dependencies",
        "## Data",
        "## Benchmarks",
        "## Expected outputs",
        "## AI disclosure",
    ):
        assert section in readme, section
    assert "I used AI to help me format this documentation." in readme
