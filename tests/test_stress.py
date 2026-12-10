"""Stress tests: worst case patterns, a larger text, and randomized checks.

These are marked ``stress`` so the default ``pytest -v`` run stays short.
Run them with:

    pytest -v -m stress -o addopts=

Every answer is checked against the naive scan, which is the oracle used
by the benchmark.
"""

from __future__ import annotations

import random

import pytest

from algorithms.block_index import BlockFMIndex
from logsieve.baselines import AhoCorasick, kmp_count, naive_count, naive_search
from logsieve.fm_index import FMIndex

pytestmark = pytest.mark.stress


def _log_text(lines: int, seed: int = 5300) -> bytes:
    """A seeded stand-in for an OpenSSH log, with the sentinel appended."""

    rng = random.Random(seed)
    users = [b"root", b"admin", b"test", b"oracle", b"guest"]
    rows = []
    for _ in range(lines):
        ip = b"%d.%d.%d.%d" % tuple(rng.randrange(1, 255) for _ in range(4))
        if rng.random() < 0.6:
            rows.append(
                b"Failed password for invalid user %s from %s port %d ssh2"
                % (rng.choice(users), ip, rng.randrange(1024, 65535))
            )
        else:
            rows.append(b"pam_unix(sshd:auth): authentication failure; rhost=%s" % ip)
    return b"\n".join(rows) + b"\x00"


def test_worst_case_single_letter_text_counts_every_overlap():
    """A run of one byte is the worst case for overlapping matches."""

    body = b"a" * 20_000
    index = FMIndex(body + b"\x00", sample_rate=16, sa_algorithm="dc3")
    for m in (1, 2, 7, 64, 1000):
        assert index.count(b"a" * m) == len(body) - m + 1
    assert index.count(b"a" * (len(body) + 1)) == 0
    assert index.count(b"b") == 0


def test_worst_case_periodic_text_for_kmp_and_the_index():
    """A near match on every position is the classic hard input for a scan."""

    text = (b"ab" * 5_000) + b"\x00"
    pattern = b"ab" * 30 + b"b"
    index = FMIndex(text, sample_rate=8, sa_algorithm="radix")
    assert index.count(pattern) == naive_count(text, pattern) == 0
    assert kmp_count(text, b"abab") == naive_count(text, b"abab")
    assert index.count(b"abab") == naive_count(text, b"abab")


def test_larger_log_text_matches_the_scan_for_count_and_locate():
    """About 1 MB of log shaped text through every builder."""

    text = _log_text(12_000)
    assert len(text) > 700_000
    patterns = [b"Failed password", b"authentication failure", b"root", b"zzqxv"]
    for algorithm in ("doubling", "radix", "dc3"):
        index = FMIndex(text, sample_rate=32, sa_algorithm=algorithm)
        for pattern in patterns:
            assert index.count(pattern) == naive_count(text, pattern)
    index = FMIndex(text, sample_rate=32, sa_algorithm="doubling")
    assert sorted(index.locate(b"oracle")) == naive_search(text, b"oracle")


def test_randomized_patterns_match_the_scan_with_a_fixed_seed():
    """Many random slices and random strings, all checked against the scan."""

    rng = random.Random(5300)
    text = _log_text(3_000, seed=5301)
    index = FMIndex(text, sample_rate=16, sa_algorithm="doubling")
    blocks = BlockFMIndex(text[:-1], block_bytes=40_000, overlap=64)
    for _ in range(300):
        if rng.random() < 0.7:
            start = rng.randrange(0, len(text) - 40)
            pattern = text[start : start + rng.randrange(1, 40)]
        else:
            pattern = bytes(rng.randrange(32, 127) for _ in range(rng.randrange(1, 6)))
        if b"\x00" in pattern:
            continue
        expected = naive_count(text, pattern)
        assert index.count(pattern) == expected
        assert blocks.count(pattern) == naive_count(text[:-1], pattern)


def test_large_watch_list_matches_one_count_per_pattern():
    """Aho-Corasick on a 500 pattern list agrees with the index."""

    rng = random.Random(5300)
    text = _log_text(2_000, seed=5302)
    index = FMIndex(text, sample_rate=16, sa_algorithm="doubling")
    patterns = []
    while len(patterns) < 500:
        start = rng.randrange(0, len(text) - 12)
        pattern = text[start : start + rng.randrange(3, 12)]
        if b"\x00" not in pattern and pattern not in patterns:
            patterns.append(pattern)
    hits = AhoCorasick(patterns).search(text)
    for pattern in patterns:
        assert len(hits.get(pattern, [])) == index.count(pattern)
