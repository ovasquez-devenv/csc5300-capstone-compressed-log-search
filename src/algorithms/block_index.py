"""FM-index split into blocks.

A single index of a long log may not fit comfortably in memory. Week 15
keeps a fallback that cuts the text into blocks, builds one FM-index per
block, and adds the hits back up. Amakobe section 13.1 is the reason for
having that fallback written down instead of hoping one array always fits.

Each block owns a slice of start positions and also indexes ``overlap``
extra bytes past that slice. A pattern of length m is found when it starts
in the owned slice, as long as ``m - 1`` is at most the overlap, because
that is how far the pattern can hang into the next block. A longer pattern
is answered by a scan of the whole text so the result stays exact.

Block boundaries are byte offsets, not line boundaries. The line table
still lives in the query facade. This class only answers count and locate
on one byte string.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from logsieve.baselines import naive_count, naive_search
from logsieve.fm_index import FMIndex
from logsieve.ingest import SENTINEL

logger = logging.getLogger(__name__)


@dataclass
class _Block:
    """One owned range and the index of that range plus its overlap."""

    start: int
    owned: int
    index: FMIndex


class BlockFMIndex:
    """Exact count and locate over a chain of FM-indexes.

    Args:
        text: Byte string to index. A log body should already end with the
            sentinel if the caller wants the same text the single index uses.
        block_bytes: Maximum number of real bytes owned by one block.
        overlap: Extra bytes indexed after the owned range so a pattern can
            cross a boundary. Patterns with ``len(pattern) - 1 > overlap``
            fall back to a scan when there is more than one block.
        sample_rate: Suffix array sample rate passed to each FM-index.
        sa_algorithm: ``doubling``, ``radix``, or ``dc3``.

    Raises:
        TypeError: If ``text`` is not bytes.
        ValueError: If ``block_bytes`` is below 1, ``overlap`` is negative,
            or an interior sentinel byte would make a block ambiguous.
    """

    def __init__(
        self,
        text: bytes,
        block_bytes: int,
        overlap: int = 256,
        sample_rate: int = 16,
        sa_algorithm: str = "doubling",
    ) -> None:
        if not isinstance(text, (bytes, bytearray)):
            raise TypeError("block index text must be bytes")
        if isinstance(block_bytes, bool) or not isinstance(block_bytes, int):
            raise TypeError("block_bytes must be an int")
        if isinstance(overlap, bool) or not isinstance(overlap, int):
            raise TypeError("overlap must be an int")
        if block_bytes < 1:
            raise ValueError("block_bytes must be a positive integer")
        if overlap < 0:
            raise ValueError("overlap must be >= 0")
        self.text = bytes(text)
        self.n = len(self.text)
        self.block_bytes = block_bytes
        self.overlap = overlap
        self.sample_rate = sample_rate
        self.sa_algorithm = sa_algorithm
        self.blocks: list[_Block] = []
        start = 0
        while start < self.n:
            owned_end = min(self.n, start + block_bytes)
            slice_end = min(self.n, owned_end + overlap)
            piece = self.text[start:slice_end]
            if SENTINEL in piece[:-1]:
                raise ValueError(
                    "block at %d contains the sentinel byte before the end of the slice"
                    % start
                )
            if not piece.endswith(bytes([SENTINEL])):
                piece = piece + bytes([SENTINEL])
            index = FMIndex(piece, sample_rate=sample_rate, sa_algorithm=sa_algorithm)
            self.blocks.append(
                _Block(start=start, owned=owned_end - start, index=index)
            )
            start = owned_end
        logger.info(
            "block index: %d bytes, %d blocks, block_bytes %d, overlap %d, sa %s",
            self.n,
            len(self.blocks),
            block_bytes,
            overlap,
            sa_algorithm,
        )

    def _needs_scan(self, pattern: bytes) -> bool:
        if len(self.blocks) <= 1:
            return False
        return len(pattern) - 1 > self.overlap

    def count(self, pattern: bytes) -> int:
        """Number of occurrences.

        An empty pattern counts one hit per byte, including a trailing
        sentinel that is part of ``text``. Complexity is one locate per
        block when the pattern fits in the overlap, because overlap copies
        have to be filtered out. A pattern that is too long for the overlap
        costs one scan of the text.
        """

        if not isinstance(pattern, (bytes, bytearray)):
            raise TypeError("pattern must be bytes")
        pattern = bytes(pattern)
        if pattern == b"":
            return self.n
        if self._needs_scan(pattern):
            return naive_count(self.text, pattern)
        total = 0
        for block in self.blocks:
            for local in block.index.locate(pattern):
                if local < block.owned:
                    total += 1
        return total

    def locate(self, pattern: bytes) -> list[int]:
        """Starting positions of ``pattern``, sorted ascending.

        Positions that land only in a block's overlap are left for the next
        block, which owns them. The appended sentinel inside a block is not
        a position of ``text``, and it sits at local index ``owned`` or
        later, so the same filter drops it.
        """

        if not isinstance(pattern, (bytes, bytearray)):
            raise TypeError("pattern must be bytes")
        pattern = bytes(pattern)
        if pattern == b"":
            return list(range(self.n))
        if self._needs_scan(pattern):
            return naive_search(self.text, pattern)
        hits: list[int] = []
        for block in self.blocks:
            for local in block.index.locate(pattern):
                if local < block.owned:
                    hits.append(block.start + local)
        hits.sort()
        return hits

    def index_bytes(self) -> int:
        """Sum of the measured FM-index bytes. The source text is not included."""

        return sum(
            block.index.component_bytes()["fm_index_bytes"] for block in self.blocks
        )
