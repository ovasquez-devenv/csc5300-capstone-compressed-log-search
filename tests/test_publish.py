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
    slide9 = deck.read("ppt/slides/slide9.xml").decode("utf-8")
    assert "9.5" in slide9
    assert "12.0" in slide9
    assert "ppt/media/image1.png" in names
    ElementTree.fromstring(slide9)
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
