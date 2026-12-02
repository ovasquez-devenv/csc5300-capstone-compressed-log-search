"""String algorithms used by LogSieve.

The suffix array builders live here. ``BlockFMIndex`` lives in
``algorithms.block_index`` and is imported from that module so this package
init does not pull the FM-index in while a suffix array module is still
loading.

The FM-index, the Burrows-Wheeler Transform, and the scan baselines stay
importable from ``logsieve`` as well, so older call sites keep working.
"""

from algorithms.dc3 import build_suffix_array_dc3
from algorithms.radix_doubling import build_suffix_array_radix

__all__ = [
    "build_suffix_array_dc3",
    "build_suffix_array_radix",
]
