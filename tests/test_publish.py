"""Publish the saved metrics without timing, and without python-pptx.

The fixture is a few stand-in strings and one tiny chart. It is not a
benchmark run.
"""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def test_publish_module_does_not_load_pptx_lxml_or_weasyprint():
    import logsieve.publish

    assert "pptx" not in sys.modules
    assert "lxml" not in sys.modules
    assert "lxml.etree" not in sys.modules
    assert "weasyprint" not in sys.modules
    assert not hasattr(logsieve.publish, "Presentation")


def test_publish_only_fills_summary_pdf_and_slides(tmp_path: Path):
    raw = tmp_path / "results" / "raw"
    charts = tmp_path / "analysis" / "charts"
    raw.mkdir(parents=True)
    charts.mkdir(parents=True)
    fig, ax = plt.subplots(figsize=(2, 1.2))
    ax.plot([0, 1], [0, 1])
    ax.set_title("fixture")
    fig.savefig(charts / "e1_sa_build_time.png")
    plt.close(fig)
    metrics = {
        "seed": "5300",
        "sa_doubling_20mb_median_s": "9.5",
        "sa_doubling_20mb_std_s": "0.2",
        "sa_radix_20mb_median_s": "8.5",
        "sa_radix_20mb_std_s": "0.2",
        "sa_dc3_20mb_median_s": "12.0",
        "sa_dc3_20mb_std_s": "0.3",
        "sa_doubling_20mb_actual_bytes": "100",
        "block_small_build_median_s": "3.25",
        "block_small_build_std_s": "0.01",
        "block_single_build_median_s": "4.00",
        "block_single_build_std_s": "0.02",
    }
    (raw / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")

    from logsieve.experiment import main, publish_saved

    published = publish_saved(output_root=tmp_path)
    summary = Path(published["summary_md"]).read_text(encoding="utf-8")
    assert "3.25" in summary
    assert "9.5" in summary
    assert "{{RESULT:block_small_build_median_s}}" not in summary
    assert "{{RESULT:repeats}}" in summary

    pdf = Path(published["report_pdf"]).read_bytes()
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 1000

    deck = zipfile.ZipFile(published["slides"])
    names = deck.namelist()
    assert "ppt/slides/slide1.xml" in names
    assert "ppt/slides/slide12.xml" in names
    assert "ppt/slides/slide13.xml" not in names
    slide10 = deck.read("ppt/slides/slide10.xml").decode("utf-8")
    assert "9.5" in slide10
    assert "DC3 in 12" in slide10
    assert "ppt/media/image1.png" in names
    ElementTree.fromstring(slide10)
    ElementTree.fromstring(deck.read("[Content_Types].xml"))

    code = main(["--publish-only", "--output-root", str(tmp_path / "missing")])
    assert code == 1


def test_publish_only_cli_on_a_saved_fixture(tmp_path: Path, capsys):
    raw = tmp_path / "results" / "raw"
    (tmp_path / "analysis" / "charts").mkdir(parents=True)
    raw.mkdir(parents=True)
    (raw / "metrics.json").write_text(
        json.dumps({"seed": "5300", "block_small_build_median_s": "1.5"}),
        encoding="utf-8",
    )
    from logsieve.experiment import main

    code = main(["--publish-only", "--output-root", str(tmp_path)])
    assert code == 0
    out = capsys.readouterr().out
    assert "summary.md" in out
    text = (tmp_path / "results" / "summary.md").read_text(encoding="utf-8")
    assert "1.5" in text
    assert "ODIS_LLC" not in text
    assert "hostname" not in text.lower()


def test_formatting_commas_microseconds_and_wrapping():
    from logsieve.publish import (
        _text_width_in,
        format_count_phrase,
        format_duration,
        format_metric,
        format_microseconds,
        format_seconds_3,
        narrative_metrics,
        wrap_to_width,
    )

    assert format_metric("sketch_updates", "172606") == "172,606"
    assert format_metric("sketch_w64_max_overestimate", "43627") == "43,627"
    assert format_metric("sketch_distinct", "2368") == "2,368"
    assert format_metric("sketch_w64_mean_overestimate", "2217.5000") == "2,217.5"
    assert format_metric("sketch_w64_bytes", "2048") == "2,048"
    assert format_metric("sketch_exact_bytes", "54270") == "54,270"
    assert format_metric("sketch_w64_recall", "1.0000") == "1.0"
    assert (
        format_metric("dataset_path", r"C:\Users\Omar\data\raw\SSH.log")
        == "data/raw/SSH.log, relative to the repository root"
    )
    assert format_metric("hostname", "ODIS_LLC") == ""
    assert format_microseconds("0.000009") == "9.0"
    assert format_microseconds("0.000000") == "0.0 ns"
    assert format_duration("0.000138") == "138 microseconds"
    assert format_duration("0.000012") == "12 microseconds"
    assert format_count_phrase("0.0087") == "8,700 microseconds (0.0087 seconds)"
    assert format_count_phrase("0.000138") == "138 microseconds"
    assert format_seconds_3("10.2") == "10.200"
    url = (
        "https://www.elastic.co/blog/find-strings-within-strings-faster-"
        "with-the-new-elasticsearch-wildcard-field"
    )
    lines = wrap_to_width(url, 3.2, 11, "DejaVu Serif", "normal")
    assert len(lines) > 1
    assert "".join(lines) == url
    for line in lines:
        assert _text_width_in(line, 11, "DejaVu Serif", "normal") <= 3.25
    sentence = "The run wrote results/raw/ and read data/raw/SSH.log on this PC."
    wrapped = wrap_to_width(sentence, 7.0, 11, "DejaVu Serif", "normal")
    assert wrapped == [sentence]
    prose = narrative_metrics(
        {
            "sa_doubling_20mb_median_s": "1.5",
            "sa_radix_20mb_median_s": "2.5",
            "sa_dc3_20mb_median_s": "4",
            "count_fm_20mb_workload_median_s": "0.01",
            "count_sa_20mb_workload_median_s": "0.001",
            "count_find_20mb_workload_median_s": "0.2",
            "watch_5mb_aho_500_median_s": "1.228",
            "watch_5mb_fm_500_median_s": "0.0458",
            "sketch_w64_recall": "1.0",
            "sketch_w64_max_overestimate": "43627",
            "sketch_w64_bytes": "2048",
            "sketch_exact_bytes": "54270",
            "space_20mb_fm_bytes": "59386947",
            "space_20mb_sa_numpy_bytes": "80000012",
            "locate_k4_median_s": "0.0681",
            "locate_k64_median_s": "0.0169",
            "block_single_query_median_s": "56.955",
            "block_small_query_median_s": "1.720",
            "block_small_blocks": "20",
        }
    )
    assert prose["prose_exec"] != prose["prose_discussion"]
    assert prose["prose_discussion"] != prose["prose_conclusion"]
    assert "do not win" in prose["prose_exec"]
    assert "smaller indexes" in prose["prose_exec"]
    assert "0.0681" in prose["prose_exec"]
    assert "numpy" in prose["prose_discussion"]
    assert "59,386,947" in prose["prose_discussion"]
    assert "Aho-Corasick" in prose["prose_discussion"]
    assert "I have not isolated the cause" in prose["prose_conclusion"]
    assert "first question" in prose["prose_conclusion"]
    assert "fourth question" in prose["prose_conclusion"]
    assert "43,627" not in prose["prose_discussion"]
    assert prose["sketch_over_pct"] == "not recorded"
    assert "ODIS" not in prose["prose_discussion"]
    percent = narrative_metrics(
        {
            "sketch_w64_max_overestimate": "43627",
            "sketch_updates": "172606",
        }
    )
    assert percent["sketch_over_pct"] == "25 percent"


def test_sources_drop_stale_lines():
    report = Path("docs/final_report_draft.md").read_text(encoding="utf-8")
    readme = Path("README.md").read_text(encoding="utf-8")
    summary = Path("analysis/templates/summary.md").read_text(encoding="utf-8")
    assert "retired Army" not in report
    assert "ODIS_LLC" not in report
    assert "leaves tokens" not in report
    assert "I will read" not in report
    assert "40 to 70" not in readme
    assert "ODIS_LLC" not in readme
    assert "macOS" not in readme
    assert "I used AI to help me format this documentation." in readme
    assert "Until that command runs" not in summary
    assert "{{RESULT:hostname}}" not in summary
    assert "Executive summary" in report
    assert "A lot of my workday starts with a simple question about a log." in report
    assert "Week 15 draft" not in report
    assert "still does not beat" not in report
    assert "filled from the saved metrics" not in report
    assert "central processing units (CPUs)" in report
    assert "comma-separated values (CSV)" not in report.split("## 8.")[1]


def test_watch_chart_keeps_prefix_sizes_apart():
    from logsieve.charts import watch_series_names

    rows = [
        {"label": "1mb", "method": "kmp", "patterns": 50},
        {"label": "5mb", "method": "kmp", "patterns": 50},
        {"label": "5mb", "method": "aho", "patterns": 500},
    ]
    names = watch_series_names(rows)
    assert names.count("kmp") == 0
    assert "kmp (1mb)" in names
    assert "kmp (5mb)" in names
    assert len([name for name in names if name.startswith("kmp")]) == 2


def test_watch_chart_draws_one_and_two_prefix_sizes(tmp_path):
    from logsieve.charts import chart_watch

    one = [
        {
            "method": "aho",
            "label": "5mb",
            "patterns": n,
            "median_seconds": 0.1 * n,
            "std_seconds": 0.01,
        }
        for n in (10, 100, 500)
    ]
    two = one + [
        {
            "method": "aho",
            "label": "1mb",
            "patterns": n,
            "median_seconds": 0.05 * n,
            "std_seconds": 0.0,
        }
        for n in (10, 100, 500)
    ]
    assert chart_watch(tmp_path / "one.png", one, 5300, 5)
    assert chart_watch(tmp_path / "two.png", two, 5300, 5)
    assert (tmp_path / "one.png").exists() and (tmp_path / "two.png").exists()
