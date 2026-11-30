"""Thin entry point for LogSieve.

From the repository root:

    python src/main.py build data/sample/OpenSSH_2k.log
    python src/main.py search "Failed password"
    python src/main.py experiment --config analysis/config.yaml
"""

from __future__ import annotations

from logsieve.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
