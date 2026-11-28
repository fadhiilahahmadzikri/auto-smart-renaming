"""Frozen PyInstaller entry point using absolute package imports."""

from __future__ import annotations

from autosmartrename.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
