"""Logging setup shared by the command line and the experiment runner."""

from __future__ import annotations

import logging


def configure_logging(verbose: bool = False, level: str | None = None) -> None:
    """Send logs to stderr.

    Args:
        verbose: When True, and ``level`` is omitted, use DEBUG.
        level: A logging level name such as ``INFO`` or ``DEBUG``. This
            wins over ``verbose`` when it is set.
    """

    if level:
        chosen = getattr(logging, level.upper(), logging.INFO)
    else:
        chosen = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=chosen,
        format="%(levelname)s %(name)s: %(message)s",
        force=True,
    )
