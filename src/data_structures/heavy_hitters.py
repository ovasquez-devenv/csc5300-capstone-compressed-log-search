"""Count-Min sketch that remembers heavy keys while the stream is read.

Cormode and Muthukrishnan (2005) estimate frequencies. Amakobe section
13.4.2 puts that sketch in the one-pass chapter. The counter table itself
is ``logsieve.sketch.CountMinSketch``. This subclass turns on the candidate
list so a later report does not need the exact set of keys.

A key is remembered when its estimate is at least ``phi`` times the updates
seen so far. If that would pass ``max_candidates``, the smaller estimates
are dropped. The estimate still never goes below the true count. The list
can miss a heavy key that was trimmed, and it can keep a key whose estimate
is inflated by collisions. Both of those are measured.
"""

from __future__ import annotations

from logsieve.sketch import CountMinSketch


class CandidateCountMin(CountMinSketch):
    """Count-Min sketch with candidate tracking on by default.

    Args:
        width: Counters in each row.
        depth: Number of rows.
        seed: Seed for the hash multipliers.
        max_candidates: Cap on remembered keys. ``0`` means no cap.
        phi: Fraction of the stream an estimate must reach to be kept.
    """

    def __init__(
        self,
        width: int,
        depth: int = 4,
        seed: int = 5300,
        max_candidates: int = 256,
        phi: float = 0.001,
    ):
        super().__init__(
            width,
            depth,
            seed=seed,
            track_candidates=True,
            max_candidates=max_candidates,
            phi=phi,
        )
