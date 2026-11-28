"""Shared pytest fixtures across unit, integration, UI, and benchmark suites."""

from __future__ import annotations

from pathlib import Path

import pytest

from autosmartrename.adapters.windows.rules import build_windows_filename_rules
from autosmartrename.core.models import FilenameRules, SafetyOptions


@pytest.fixture
def windows_rules() -> FilenameRules:
    """Return authoritative Windows filename rules with default safety thresholds."""
    return build_windows_filename_rules(SafetyOptions())


@pytest.fixture
def fixtures_dir() -> Path:
    """Return the path to committed test fixture files."""
    return Path(__file__).resolve().parent / "fixtures"
