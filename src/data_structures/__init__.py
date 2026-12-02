"""Data structures used beside the suffix array.

The wavelet tree and the rank bit vector stay in ``logsieve.wavelet``.
The Count-Min sketch stays in ``logsieve.sketch``. ``CandidateCountMin``
is the Week 15 sketch that keeps its own list of heavy keys.
"""

from data_structures.heavy_hitters import CandidateCountMin

__all__ = ["CandidateCountMin"]
