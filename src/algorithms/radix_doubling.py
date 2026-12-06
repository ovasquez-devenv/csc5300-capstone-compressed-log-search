"""Prefix doubling with counting sort.

Manber and Myers (1993) and Amakobe section 10.5 double the sorted prefix
on each pass. Sorting each pair of ranks with a comparison sort makes one
pass O(n log n) and the build O(n log squared n). A stable counting sort
on each key is O(n + R), where R is the rank range. There are O(log n)
passes, so this builder is O(n log n).

The doubling rules match ``logsieve.suffix_array.build_suffix_array``. The
only change is the sort inside a pass. Both builders are checked against
the same naive suffix order in the tests.
"""

from __future__ import annotations

import numpy as np


def build_suffix_array_radix(text: bytes) -> np.ndarray:
    """Return the suffix array of ``text`` as ``int32`` positions.

    Args:
        text: The byte string to index. An empty string returns an empty array.

    Returns:
        ``int32`` array ``sa`` with the same meaning as the doubling builder.

    Raises:
        TypeError: If ``text`` is not ``bytes`` or ``bytearray``.
        ValueError: If ``text`` is longer than an ``int32`` index can name.
    """

    if not isinstance(text, (bytes, bytearray)):
        raise TypeError("suffix array text must be bytes")
    n = len(text)
    if n == 0:
        return np.zeros(0, dtype=np.int32)
    if n > np.iinfo(np.int32).max:
        raise ValueError("text longer than int32 can index is not supported")

    rank = np.frombuffer(bytes(text), dtype=np.uint8).astype(np.int32)
    sa = np.arange(n, dtype=np.int32)
    width = 1
    # At most ceil(log2 n) doublings. The cap stops a no-sentinel tie from looping.
    for _ in range(n.bit_length() + 1):
        second = np.full(n, -1, dtype=np.int32)
        if width < n:
            second[: n - width] = rank[width:]
        # Stable sort by the second rank, then by the first. The second pass
        # is the primary key, matching numpy.lexsort((second, rank)).
        sa = _stable_reorder(sa, second)
        sa = _stable_reorder(sa, rank)
        prev = sa[:-1]
        curr = sa[1:]
        differ = (rank[prev] != rank[curr]) | (second[prev] != second[curr])
        change = np.zeros(n, dtype=np.int32)
        change[1:] = differ.astype(np.int32)
        new_rank = np.empty(n, dtype=np.int32)
        new_rank[sa] = np.cumsum(change, dtype=np.int32)
        rank = new_rank
        if int(rank[sa[-1]]) == n - 1:
            break
        width *= 2
    return sa.astype(np.int32, copy=False)


def _stable_reorder(order: np.ndarray, key_of_pos: np.ndarray) -> np.ndarray:
    """Reorder ``order`` so ``key_of_pos`` at those positions is nondecreasing.

    Counting sort, stable, O(n + R) for a rank range of size R.
    """

    keys = key_of_pos[order]
    vmin = int(keys.min())
    shifted = (keys - vmin).astype(np.int64, copy=False)
    counts = np.bincount(shifted)
    starts = np.cumsum(counts, dtype=np.int64) - counts
    placed = starts.copy()
    out = np.empty(len(order), dtype=np.int32)
    # tolist() keeps the inner loop on Python ints. That is faster here than
    # reading one numpy scalar at a time, and the pass is still O(n + R).
    for index, key in enumerate(shifted.tolist()):
        slot = int(placed[key])
        out[slot] = order[index]
        placed[key] = slot + 1
    return out
