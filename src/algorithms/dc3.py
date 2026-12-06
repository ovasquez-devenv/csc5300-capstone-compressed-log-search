"""Linear time suffix array (DC3 / skew).

Kärkkäinen, Sanders, and Burkhardt (2006) build a suffix array in O(n) time
by sorting the suffixes whose start is not a multiple of 3, naming those
triples, and merging them with the remaining third. Amakobe section 10.5
presents the prefix doubling construction. This module is the linear time
replacement the Week 15 plan called for.

The control flow follows the skew algorithm in that paper. Symbols are
shifted by one so the value 0 is a padding symbol smaller than every byte.
A short base case sorts directly. Above that, each recursive call is on
about two thirds of the positions, which is what makes the work linear.

The radix passes use Python lists on purpose. A counting sort is O(n + R),
and a list walk is much cheaper here than pulling one numpy scalar at a
time. The array that leaves this module is still ``int32``.

The result is the same permutation as ``build_suffix_array`` (prefix
doubling): ``sa[i]`` is the start of the i-th suffix in lexicographic order.
A shorter suffix that is a prefix of a longer one sorts first, matching
ordinary byte-string order.
"""

from __future__ import annotations

import numpy as np

# At or below this length the recursive step is replaced by a direct sort.
# The skew merge assumes a few padding slots, and the direct sort is exact.
_BASE = 8


def build_suffix_array_dc3(text: bytes) -> np.ndarray:
    """Return the suffix array of ``text`` as ``int32`` positions.

    Args:
        text: The byte string to index. An empty string returns an empty array.

    Returns:
        ``int32`` array ``sa`` where ``text[sa[i]:]`` is nondecreasing in ``i``.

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
    # +1 keeps 0 free for the padding that marks the end of a suffix.
    raw = np.zeros(n + 3, dtype=np.int32)
    raw[:n] = np.frombuffer(bytes(text), dtype=np.uint8).astype(np.int32) + 1
    return np.asarray(_dc3(raw.tolist(), n, 256), dtype=np.int32)


def _dc3(symbols: list[int], n: int, alphabet: int) -> list[int]:
    """Skew suffix array of ``symbols[0:n]``.

    ``symbols`` has at least ``n + 3`` entries and ``symbols[n:n+3]`` is 0.
    Every real symbol is in ``1..alphabet``. ``alphabet`` is the maximum
    symbol value, not the count of distinct symbols.
    """

    if n <= _BASE:
        return _direct_sort(symbols, n)
    if len(symbols) < n + 3:
        symbols = symbols + [0] * (n + 3 - len(symbols))

    n0 = (n + 2) // 3
    n1 = (n + 1) // 3
    n2 = n // 3
    n02 = n0 + n2

    sample = [0] * (n02 + 3)
    written = 0
    # When n % 3 == 1 this limit is n + 1, so the empty suffix at n is sampled.
    # That sample is the smallest one and the merge skips it.
    limit = n + (n0 - n1)
    for pos in range(limit):
        if pos % 3 != 0:
            sample[written] = pos
            written += 1
    if written != n02:
        raise RuntimeError("DC3 sample count %d does not match %d" % (written, n02))

    by_third = _radix_pass(sample, symbols, 2, n02, alphabet)
    by_second = _radix_pass(by_third, symbols, 1, n02, alphabet)
    by_first = _radix_pass(by_second, symbols, 0, n02, alphabet)

    names = [0] * (n02 + 3)
    name = 0
    prev_a = prev_b = prev_c = -1
    for index in range(n02):
        pos = by_first[index]
        cur_a = symbols[pos]
        cur_b = symbols[pos + 1]
        cur_c = symbols[pos + 2]
        if cur_a != prev_a or cur_b != prev_b or cur_c != prev_c:
            name += 1
            prev_a, prev_b, prev_c = cur_a, cur_b, cur_c
        if pos % 3 == 1:
            names[pos // 3] = name
        else:
            names[pos // 3 + n0] = name

    if name < n02:
        order = _dc3(names, n02, name)
        if len(order) < n02 + 3:
            order = order + [0] * (n02 + 3 - len(order))
        for index in range(n02):
            names[order[index]] = index + 1
    else:
        order = [0] * (n02 + 3)
        for index in range(n02):
            order[names[index] - 1] = index

    mod0 = [0] * n0
    filled = 0
    for index in range(n02):
        sample_index = order[index]
        if sample_index < n0:
            mod0[filled] = 3 * sample_index
            filled += 1
    if filled != n0:
        raise RuntimeError("DC3 mod-0 count %d does not match %d" % (filled, n0))
    mod0_sorted = _radix_pass(mod0, symbols, 0, n0, alphabet)

    out = [0] * n
    part = 0
    sample_at = n0 - n1
    placed = 0
    while placed < n:
        sample_pos = _sample_to_text(order, sample_at, n0)
        mod0_pos = mod0_sorted[part]
        if _sample_is_leq(sample_pos, mod0_pos, symbols, names, order, sample_at, n0):
            # The skipped sentinel is the only sample position that is not a
            # real suffix. A correct merge never selects it.
            if sample_pos >= n:
                raise RuntimeError("DC3 merge selected the padding suffix")
            out[placed] = sample_pos
            sample_at += 1
            placed += 1
            if sample_at == n02:
                while part < n0:
                    out[placed] = mod0_sorted[part]
                    part += 1
                    placed += 1
                break
        else:
            out[placed] = mod0_pos
            part += 1
            placed += 1
            if part == n0:
                while sample_at < n02:
                    text_pos = _sample_to_text(order, sample_at, n0)
                    if text_pos >= n:
                        raise RuntimeError("DC3 merge selected the padding suffix")
                    out[placed] = text_pos
                    sample_at += 1
                    placed += 1
                break
    if placed != n:
        raise RuntimeError("DC3 wrote %d positions for a text of %d" % (placed, n))
    return out


def _sample_to_text(order: list[int], sample_at: int, n0: int) -> int:
    """Map a rank in the sample suffix array back to a text position."""

    value = order[sample_at]
    if value < n0:
        return 3 * value + 1
    return (value - n0) * 3 + 2


def _sample_is_leq(
    sample_pos: int,
    mod0_pos: int,
    symbols: list[int],
    names: list[int],
    order: list[int],
    sample_at: int,
    n0: int,
) -> bool:
    """True when the sample suffix is <= the mod-0 suffix.

    A mod-1 sample compares ``(symbol, rank of the next sample)``.
    A mod-2 sample compares one more symbol, then the rank two steps ahead.
    Ranks come from the inverse of the sample suffix array, stored in ``names``.
    """

    sample_index = order[sample_at]
    if sample_index < n0:
        left_b = names[sample_index + n0]
        right_b = names[mod0_pos // 3]
        left_a = symbols[sample_pos]
        right_a = symbols[mod0_pos]
        return left_a < right_a or (left_a == right_a and left_b <= right_b)
    left_a = symbols[sample_pos]
    right_a = symbols[mod0_pos]
    if left_a != right_a:
        return left_a < right_a
    left_b = symbols[sample_pos + 1]
    right_b = symbols[mod0_pos + 1]
    if left_b != right_b:
        return left_b < right_b
    return names[sample_index - n0 + 1] <= names[mod0_pos // 3 + n0]


def _radix_pass(
    items: list[int],
    symbols: list[int],
    offset: int,
    count: int,
    alphabet: int,
) -> list[int]:
    """Stable counting sort of ``items[:count]`` by ``symbols[item + offset]``.

    This pass is O(count + alphabet). Three passes sort a triple, which is
    the linear step inside DC3. The returned list has three extra zeros so a
    later read just past ``count`` stays defined.
    """

    tallies = [0] * (alphabet + 1)
    for index in range(count):
        tallies[symbols[items[index] + offset]] += 1
    running = 0
    for symbol in range(alphabet + 1):
        seen = tallies[symbol]
        tallies[symbol] = running
        running += seen
    out = [0] * (count + 3)
    for index in range(count):
        key = symbols[items[index] + offset]
        slot = tallies[key]
        out[slot] = items[index]
        tallies[key] = slot + 1
    return out


def _direct_sort(symbols: list[int], n: int) -> list[int]:
    """Sort the n suffixes by comparing the padded symbol windows."""

    order = list(range(n))
    order.sort(key=lambda start: symbols[start : start + n])
    return order
