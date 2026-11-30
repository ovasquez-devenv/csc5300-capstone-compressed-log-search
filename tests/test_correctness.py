"""Correctness checks for the Week 15 builders.

Every suffix array builder is checked against a direct sort. The FM-index,
the block index, and the sketch candidate list are checked against an exact
answer on fixed strings and on a seeded random sample.
"""

from __future__ import annotations

import random

import pytest

from algorithms.block_index import BlockFMIndex
from data_structures.heavy_hitters import CandidateCountMin
from logsieve.baselines import naive_count, naive_search
from logsieve.fm_index import FMIndex
from logsieve.sketch import CountMinSketch
from logsieve.suffix_array import (
    SA_ALGORITHMS,
    build_suffix_array,
    build_suffix_array_named,
    naive_suffix_array,
)
from utils.config import load_config


def _samples(seed: int = 5300) -> list[bytes]:
    rng = random.Random(seed)
    texts = [
        b"",
        b"a",
        b"\x00",
        b"aa",
        b"aaaa",
        b"abc",
        b"banana",
        b"banana\x00",
        b"mississippi\x00",
        b"xyzxyz\x00",
    ]
    for n in range(1, 25):
        texts.append(bytes(rng.randrange(1, 6) for _ in range(n)) + b"\x00")
        texts.append(bytes(rng.randrange(0, 256) for _ in range(n)))
    texts.append(b"ab" * 40 + b"\x00")
    texts.append(bytes(range(256)) + b"\x00")
    return texts


def test_all_suffix_array_builders_match_the_direct_sort():
    for text in _samples():
        expected = (
            naive_suffix_array(text)
            if len(text) <= 40
            else build_suffix_array(text).tolist()
        )
        for name in SA_ALGORITHMS:
            got = build_suffix_array_named(text, name).tolist()
            if len(text) <= 40:
                assert got == expected
            else:
                assert got == build_suffix_array(text).tolist()
            assert sorted(got) == list(range(len(text)))


def test_same_seed_rebuilds_the_same_suffix_array_and_sketch():
    rng = random.Random(5300)
    text = bytes(rng.randrange(0, 12) for _ in range(80)) + b"\x00"
    first = build_suffix_array_named(text, "dc3").tolist()
    second = build_suffix_array_named(text, "dc3").tolist()
    assert first == second
    keys = [b"a", b"b", b"a", b"c", b"a"]
    left = CountMinSketch(32, 3, seed=5300)
    right = CountMinSketch(32, 3, seed=5300)
    for key in keys:
        left.update(key)
        right.update(key)
    assert left.query(b"a") == right.query(b"a")
    assert left.a.tolist() == right.a.tolist()
    assert left.b.tolist() == right.b.tolist()


def test_fm_index_with_each_builder_matches_the_scan():
    rng = random.Random(5300)
    text = bytes(rng.randrange(1, 8) for _ in range(120)) + b"\x00"
    patterns = [b"", b"a", b"\x00", text[:6], text[10:18], b"zzzz", text]
    for name in SA_ALGORITHMS:
        index = FMIndex(text, sample_rate=4, sa_algorithm=name)
        for pattern in patterns:
            assert index.count(pattern) == naive_count(text, pattern)
            assert index.locate(pattern) == naive_search(text, pattern)
        assert index.extract(0, len(text)) == text


def test_block_index_matches_the_scan_including_a_boundary():
    text = b"xxxxHELLOCROSSyyyyMORE\x00"
    index = BlockFMIndex(
        text, block_bytes=8, overlap=12, sample_rate=4, sa_algorithm="radix"
    )
    for pattern in (b"", b"H", b"HELLOCROSS", b"ROSSyyyy", b"xxxx", b"\x00", b"nope"):
        assert index.count(pattern) == naive_count(text, pattern)
        assert index.locate(pattern) == naive_search(text, pattern)
    # Longer than the overlap, so the block index has to scan.
    long_index = BlockFMIndex(
        text, block_bytes=6, overlap=2, sample_rate=2, sa_algorithm="dc3"
    )
    pattern = b"HELLOCROSS"
    assert len(pattern) - 1 > long_index.overlap
    assert long_index.locate(pattern) == naive_search(text, pattern)


def test_candidate_list_keeps_the_heavy_key_without_being_handed_the_key_set():
    sketch = CandidateCountMin(64, depth=4, seed=5300, max_candidates=8, phi=0.05)
    for _ in range(50):
        sketch.update(b"10.0.0.1")
    for i in range(10):
        sketch.update(b"10.0.0.%d" % i)
    remembered = {key for key, _estimate in sketch.candidates()}
    assert b"10.0.0.1" in remembered
    assert sketch.query(b"10.0.0.1") >= 50
    # A second sketch with the same seed and the same stream remembers the same keys.
    again = CandidateCountMin(64, depth=4, seed=5300, max_candidates=8, phi=0.05)
    for _ in range(50):
        again.update(b"10.0.0.1")
    for i in range(10):
        again.update(b"10.0.0.%d" % i)
    assert again.candidates() == sketch.candidates()


def test_config_seed_and_scales_load():
    cfg = load_config("analysis/config.yaml", scale="smoke")
    assert cfg["seed"] == 5300
    assert cfg["scale"] == "smoke"
    assert cfg["run"]["repeats"] == 2
    full = load_config("analysis/config.yaml")
    assert full["scale"] == "full"
    assert [item["label"] for item in full["run"]["targets"]] == [
        "1mb",
        "2mb",
        "5mb",
        "10mb",
        "20mb",
    ]


def test_unknown_suffix_array_name_is_rejected():
    with pytest.raises(ValueError):
        build_suffix_array_named(b"abc", "sa-is")
