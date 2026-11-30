"""Timed repeats for the experiments.

Wall time comes from ``time.perf_counter``. The garbage collector is turned
off during a timed call and forced once before the repeats. That is the
protocol in Amakobe section 14.3, and it is the same protocol the Week 14
harness uses. The summary reports the mean, the sample standard deviation,
the median, the minimum, the maximum, and the interquartile range.
"""

from __future__ import annotations

import gc
import time
from collections.abc import Callable

import numpy as np


def repeat_times(
    fn: Callable[[], object], repeats: int, warmup: int = 1
) -> list[float]:
    """Warm up, then time ``repeats`` calls.

    Args:
        fn: Callable that is timed. Its return value is ignored.
        repeats: Number of timed calls. Must be at least 1.
        warmup: Untimed calls before the timed ones.

    Returns:
        One elapsed time, in seconds, per timed call.

    Raises:
        ValueError: If ``repeats`` is below 1 or ``warmup`` is negative.
    """

    if repeats < 1:
        raise ValueError("repeats must be >= 1")
    if warmup < 0:
        raise ValueError("warmup must be >= 0")
    gc.collect()
    gc.disable()
    try:
        for _ in range(warmup):
            fn()
        times: list[float] = []
        for _ in range(repeats):
            start = time.perf_counter()
            fn()
            times.append(time.perf_counter() - start)
        return times
    finally:
        gc.enable()


def summarize_times(samples: list[float]) -> dict[str, float]:
    """Mean, sample standard deviation, median, min, max, and IQR.

    With one sample the standard deviation is reported as 0. The standard
    deviation uses the sample divisor (n - 1), which is the one the Week 14
    tables use.
    """

    if not samples:
        raise ValueError("summarize_times needs at least one sample")
    arr = np.asarray(samples, dtype=float)
    std = float(arr.std(ddof=1)) if len(arr) > 1 else 0.0
    return {
        "mean_seconds": float(arr.mean()),
        "std_seconds": std,
        "median_seconds": float(np.median(arr)),
        "min_seconds": float(arr.min()),
        "max_seconds": float(arr.max()),
        "iqr_seconds": float(np.percentile(arr, 75) - np.percentile(arr, 25)),
    }
