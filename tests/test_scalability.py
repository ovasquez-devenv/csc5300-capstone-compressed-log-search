"""Scalability and memory checks on increasing input sizes.

These run in the default ``pytest -v`` set. They do not assert on seconds,
because wall time changes from machine to machine. They assert on the
things that should scale the same way everywhere: measured bytes, the
sample count, and answers that stay exact as the text grows.
"""

from __future__ import annotations

import random
import tracemalloc

import pytest

from logsieve.baselines import naive_count
from logsieve.fm_index import FMIndex

pytestmark = pytest.mark.performance


def _text(n: int, seed: int = 5300) -> bytes:
    """Seeded random bytes from a small alphabet, plus the sentinel."""

    rng = random.Random(seed)
    return bytes(rng.choice(b"acgt .:") for _ in range(n)) + b"\x00"


def test_index_bytes_grow_with_the_text_and_stay_below_int32_suffix_array():
    sizes = (2_000, 8_000, 32_000)
    previous = 0
    for n in sizes:
        index = FMIndex(_text(n), sample_rate=16, sa_algorithm="doubling")
        parts = index.component_bytes()
        assert parts["fm_index_bytes"] > previous
        previous = parts["fm_index_bytes"]
    # Without the retained BWT the index is smaller than an int32 suffix array.
    assert parts["fm_without_raw_bwt_bytes"] < 4 * (sizes[-1] + 1)


def test_peak_memory_of_a_build_grows_with_the_input():
    peaks = []
    for n in (4_000, 16_000):
        text = _text(n)
        tracemalloc.start()
        index = FMIndex(text, sample_rate=8, sa_algorithm="radix")
        _current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        assert index.count(b"ac") == naive_count(text, b"ac")
        peaks.append(peak)
    assert peaks[1] > peaks[0]


def test_counts_stay_exact_as_the_prefix_grows():
    full = _text(40_000, seed=5301)[:-1]
    for n in (1_000, 10_000, 40_000):
        text = full[:n] + b"\x00"
        index = FMIndex(text, sample_rate=32, sa_algorithm="dc3")
        for pattern in (b"a", b"acg", b"t .", b"gattaca"):
            assert index.count(pattern) == naive_count(text, pattern)
