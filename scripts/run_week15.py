"""One command for the Week 15 measurement.

From the repository root, after the virtual environment is installed:

    .\\.venv\\Scripts\\python.exe scripts\\run_week15.py

That reads analysis/config.yaml, writes the raw rows, the tables, the charts,
results/summary.md, docs/final_report_draft.pdf, and slides/draft_presentation.pptx.

    .\\.venv\\Scripts\\python.exe scripts\\run_week15.py --publish-only

fills the summary, the PDF, and the slides from results/raw/metrics.json and
analysis/charts. It does not time anything again.

    .\\.venv\\Scripts\\python.exe scripts\\run_week15.py --scale smoke

is the same code on a tiny prefix. It is a check that the pipeline runs, not the
measurement.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from logsieve.experiment import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
