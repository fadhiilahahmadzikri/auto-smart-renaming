"""CLI / GUI executable entrypoint for `python -m autosmartrename` and `asr`."""

from __future__ import annotations

import sys

from autosmartrename.app import run


def main() -> int:
    """Delegate execution to the composition root."""
    return run(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
