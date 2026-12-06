"""Performance and memory checks.

The default cases are small. They check that the builders agree as the text
grows, and that the sample rate moves the measured sample bytes in the
expected direction. Heavier cases are marked ``stress`` or ``slow`` so
``pytest -v`` stays short.
"""

from __future__ import annotations

import random

import pytest

from logsieve.fm_index import FMIndex
from logsieve.suffix_array import build_suffix_array, build_suffix_array_named


def test_builders_agree_and_finish_on_two_sizes():
    rng = random.Random(5300)
    previous = None
    for n in (1500, 6000):
        text = bytes(rng.randrange(0, 30) for _ in range(n))
        arrays = {
            name: build_suffix_array_named(text, name)
            for name in ("doubling", "radix", "dc3")
        }
        assert arrays["radix"].tolist() == arrays["doubling"].tolist()
        assert arrays["dc3"].tolist() == arrays["doubling"].tolist()
        if previous is not None:
            assert n > previous
        previous = n


def test_sample_rate_shrinks_the_measured_sample_bytes():
    text = (b"Failed password for user from 10.1.1.1 port 22\n" * 40) + b"\x00"
    dense = FMIndex(text, sample_rate=4, sa_algorithm="doubling")
    sparse = FMIndex(text, sample_rate=32, sa_algorithm="dc3")
    assert (
        sparse.component_bytes()["sample_bytes"]
        < dense.component_bytes()["sample_bytes"]
    )
    assert dense.component_bytes()["fm_index_bytes"] > 0
    assert sparse.locate(b"Failed") == dense.locate(b"Failed")


def test_tracemalloc_sees_a_small_build():
    tracemalloc = pytest.importorskip("tracemalloc")
    text = b"authentication failure; user=root src=10.0.0.8\n" * 30 + b"\x00"
    tracemalloc.start()
    index = FMIndex(text, sample_rate=8, sa_algorithm="radix")
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert peak > index.component_bytes()["c_table_bytes"]
    assert index.count(b"root") >= 1


@pytest.mark.stress
def test_dc3_matches_doubling_on_a_longer_random_text():
    rng = random.Random(5300)
    text = bytes(rng.randrange(0, 50) for _ in range(80_000))
    assert (
        build_suffix_array_named(text, "dc3").tolist()
        == build_suffix_array(text).tolist()
    )
    assert (
        build_suffix_array_named(text, "radix").tolist()
        == build_suffix_array(text).tolist()
    )


@pytest.mark.slow
def test_smoke_pipeline_fills_a_token_and_builds_docs(tmp_path):
    from logsieve.experiment import run_week15

    summary = run_week15(
        config_path="analysis/config.yaml",
        scale="smoke",
        output_root=tmp_path,
        build_docs=True,
    )
    metrics = summary["metrics"]
    assert "sa_doubling_1mb_median_s" in metrics
    assert metrics["seed"] == "5300"
    text = (tmp_path / "results" / "summary.md").read_text(encoding="utf-8")
    # Smoke does not measure the 20 MB target, so that token stays.
    assert "{{RESULT:sa_doubling_20mb_median_s}}" in text
    assert "{{RESULT:block_small_build_median_s}}" not in text
    assert metrics["block_small_build_median_s"] in text
    pdf = tmp_path / "docs" / "final_report_draft.pdf"
    slides = tmp_path / "slides" / "draft_presentation.pptx"
    assert pdf.is_file() and pdf.stat().st_size > 1000
    assert slides.is_file() and slides.stat().st_size > 1000
    assert (tmp_path / "analysis" / "charts" / "e1_sa_build_time.png").is_file()
    assert (tmp_path / "analysis" / "tables" / "sa_build.md").is_file()
    assert (tmp_path / "results" / "raw" / "trials.csv").is_file()
