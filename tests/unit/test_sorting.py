"""Unit tests for deterministic file sorting."""

from __future__ import annotations

from pathlib import Path

from autosmartrename.core.enums import OrderBy
from autosmartrename.core.models import FileEntry
from autosmartrename.core.sorting import normalize_file_entries, sort_file_entries


def test_natural_sort_orders_numeric_runs_numerically() -> None:
    entries = [
        FileEntry(path=Path("C:/shots/img10.png")),
        FileEntry(path=Path("C:/shots/img2.png")),
        FileEntry(path=Path("C:/shots/IMG1.png")),
        FileEntry(path=Path("C:/shots/img20.png")),
    ]
    ordered = sort_file_entries(entries, OrderBy.NATURAL_NAME)
    assert [e.path.name for e in ordered] == ["IMG1.png", "img2.png", "img10.png", "img20.png"]


def test_sort_by_mtime_and_ctime_uses_natural_name_tiebreaker() -> None:
    entries = [
        FileEntry(path=Path("C:/a/z.txt"), mtime_ns=100, ctime_ns=500),
        FileEntry(path=Path("C:/a/b.txt"), mtime_ns=100, ctime_ns=200),
        FileEntry(path=Path("C:/a/a.txt"), mtime_ns=50, ctime_ns=900),
    ]
    by_mtime = sort_file_entries(entries, OrderBy.MTIME)
    assert [e.path.name for e in by_mtime] == ["a.txt", "b.txt", "z.txt"]

    by_ctime = sort_file_entries(entries, OrderBy.CTIME)
    assert [e.path.name for e in by_ctime] == ["b.txt", "z.txt", "a.txt"]


def test_normalize_deduplicates_case_insensitively() -> None:
    paths = [Path("C:/a/Shot.png"), Path("C:/a/shot.png"), Path("C:/a/other.png")]
    normalized = normalize_file_entries(paths)
    assert [e.path.name for e in normalized] == ["Shot.png", "other.png"]
