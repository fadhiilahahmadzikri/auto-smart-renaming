"""Deterministic file sorting helpers for the pure domain."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from autosmartrename.core.enums import OrderBy
from autosmartrename.core.models import FileEntry

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

_DIGIT_RUN_PATTERN = re.compile(r"(\d+)")


def natural_sort_key(text: str) -> tuple[tuple[int, int, str], ...]:
    """Build a total, case-insensitive natural-order sort key splitting digit runs."""
    parts = _DIGIT_RUN_PATTERN.split(text)
    key_parts: list[tuple[int, int, str]] = []
    for part in parts:
        if not part:
            continue
        if part.isdigit():
            key_parts.append((0, int(part), part))
        else:
            key_parts.append((1, 0, part.casefold()))
    return tuple(key_parts)


def _entry_sort_key(
    entry: FileEntry,
    order_by: OrderBy,
) -> tuple[int, tuple[tuple[int, int, str], ...], str, str]:
    path_str = str(entry.path)
    name_key = natural_sort_key(entry.path.name)
    if order_by == OrderBy.MTIME:
        primary = entry.mtime_ns
    elif order_by == OrderBy.CTIME:
        primary = entry.ctime_ns
    else:
        primary = 0
    return (primary, name_key, path_str.casefold(), path_str)


def normalize_file_entries(files: Sequence[Path | FileEntry]) -> tuple[FileEntry, ...]:
    """Convert raw Path items into FileEntry records while deduplicating case-insensitively."""
    seen: set[tuple[Path, str]] = set()
    normalized: list[FileEntry] = []
    for item in files:
        entry = item if isinstance(item, FileEntry) else FileEntry(path=item)
        key = (entry.path.parent, entry.path.name.casefold())
        if key not in seen:
            seen.add(key)
            normalized.append(entry)
    return tuple(normalized)


def sort_file_entries(
    entries: Sequence[FileEntry],
    order_by: OrderBy,
) -> tuple[FileEntry, ...]:
    """Return entries sorted deterministically according to the selected strategy."""
    return tuple(sorted(entries, key=lambda entry: _entry_sort_key(entry, order_by)))
