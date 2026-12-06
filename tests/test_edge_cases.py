"""Edge cases for the index, the block fallback, and the sketch.

Empty inputs, one byte, repeated bytes, a pattern longer than the text,
a sample rate of 1, and the sentinel rule are the cases that have failed
this kind of code before.
"""

from __future__ import annotations

import random

import pytest

from algorithms.block_index import BlockFMIndex
from logsieve.baselines import kmp_search, naive_search
from logsieve.fm_index import FMIndex
from logsieve.ingest import load_log
from logsieve.sketch import CountMinSketch
from logsieve.suffix_array import build_suffix_array_named, suffix_array_search


def test_empty_and_single_byte_for_every_builder():
    for text in (b"", b"a", b"\x00", b"\xff"):
        for name in ("doubling", "radix", "dc3"):
            sa = build_suffix_array_named(text, name)
            assert sa.tolist() == sorted(range(len(text)), key=lambda i: text[i:])


def test_repeated_bytes_and_overlapping_matches():
    text = b"aaaa\x00"
    sa = build_suffix_array_named(text, "dc3")
    assert suffix_array_search(text, sa, b"aa") == naive_search(text, b"aa")
    index = FMIndex(text, sample_rate=1, sa_algorithm="radix")
    assert index.locate(b"aa") == [0, 1, 2]
    assert index.locate(b"aaaaa") == []
    assert index.count(b"") == len(text)


def test_pattern_longer_than_the_text_and_absent_pattern():
    text = b"abc\x00"
    index = FMIndex(text, sa_algorithm="dc3")
    assert index.count(b"abcd") == 0
    assert index.locate(b"zzz") == []
    assert kmp_search(text, b"abcd") == []


def test_all_distinct_bytes_round_trip():
    text = bytes(range(256))
    # 0 is in the text, so this is not a log body. The suffix array still
    # has to be a sorted permutation. The FM-index sentinel rule is separate.
    for name in ("doubling", "radix", "dc3"):
        sa = build_suffix_array_named(text, name)
        assert sorted(sa.tolist()) == list(range(256))
        for i in range(255):
            assert text[int(sa[i]) :] <= text[int(sa[i + 1]) :]


def test_sample_rate_one_matches_rate_eight_on_a_random_text():
    rng = random.Random(5300)
    text = bytes(rng.randrange(1, 20) for _ in range(90)) + b"\x00"
    left = FMIndex(text, sample_rate=1, sa_algorithm="dc3")
    right = FMIndex(text, sample_rate=8, sa_algorithm="doubling")
    for pattern in (b"", text[:5], text[20:28], b"\x00", b"no-such"):
        assert left.locate(pattern) == right.locate(pattern)
        assert left.extract(3, 40) == text[3:40]


def test_block_index_on_empty_text_and_on_a_tiny_block():
    empty = BlockFMIndex(b"", block_bytes=4, overlap=2)
    assert empty.count(b"") == 0
    assert empty.locate(b"a") == []
    text = b"abcdefghij\x00"
    index = BlockFMIndex(text, block_bytes=1, overlap=0, sa_algorithm="dc3")
    assert index.locate(b"a") == [0]
    assert index.locate(b"j") == naive_search(text, b"j")
    # A pattern of length 2 cannot fit in an overlap of 0 when it crosses
    # a one byte block, so the scan fallback has to answer it.
    assert index.locate(b"cd") == naive_search(text, b"cd")


def test_sentinel_inside_a_block_is_rejected_and_ingest_rejects_it(tmp_path):
    path = tmp_path / "bad.log"
    path.write_bytes(b"ok\n\x00hidden\n")
    with pytest.raises(ValueError):
        load_log(path)
    with pytest.raises(ValueError):
        BlockFMIndex(b"ab\x00cd", block_bytes=3, overlap=1)


def test_sketch_rejects_bad_parameters_and_negative_updates():
    with pytest.raises(ValueError):
        CountMinSketch(2, 2, track_candidates=True, max_candidates=-1)
    with pytest.raises(ValueError):
        CountMinSketch(8, 2, track_candidates=True, phi=1.5)
    sketch = CountMinSketch(
        8, 2, seed=5300, track_candidates=True, max_candidates=2, phi=0
    )
    sketch.update(b"a", 3)
    sketch.update(b"b", 1)
    sketch.update(b"c", 5)
    assert len(sketch.candidates()) <= 2
    with pytest.raises(ValueError):
        sketch.update(b"a", -1)
    assert sketch.candidates()[0][0] == b"c"


def test_type_errors_on_the_new_entry_points():
    with pytest.raises(TypeError):
        build_suffix_array_named("abc", "dc3")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        BlockFMIndex("abc", block_bytes=4)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        BlockFMIndex(b"abc", block_bytes=0)
