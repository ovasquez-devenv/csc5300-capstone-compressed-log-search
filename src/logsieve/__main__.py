"""Allow ``python -m logsieve`` to run the command line."""

from logsieve.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
