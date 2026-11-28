"""Performance benchmark guards against blueprint 2.6 targets."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Protocol

import pytest

from autosmartrename.adapters.windows.rules import build_windows_filename_rules
from autosmartrename.core.enums import ContextMode, Direction
from autosmartrename.core.models import (
    ContextData,
    CounterOptions,
    FileEntry,
    RenameOptions,
    RenamePlan,
    SafetyOptions,
)
from autosmartrename.core.planner import plan

if TYPE_CHECKING:
    from collections.abc import Callable

pytestmark = pytest.mark.benchmark


class _BenchmarkCallable(Protocol):
    def __call__(self, func: Callable[..., RenamePlan], *args: object) -> RenamePlan: ...


def _make_inputs(
    count: int,
) -> tuple[list[FileEntry], RenameOptions, ContextData, dict[Path, frozenset[str]]]:
    base_dir = Path("C:/bench/shots")
    entries = [FileEntry(path=base_dir / f"IMG_{i:05d}.png") for i in range(count)]
    existing = {base_dir: frozenset(e.path.name.casefold() for e in entries)}
    options = RenameOptions(
        prefix="screenshot",
        keep_original_stem=False,
        counter=CounterOptions(enabled=True, direction=Direction.INCREMENT, start=1, width=5),
    )
    context = ContextData(
        mode=ContextMode.POSITIONAL,
        positional_entries=tuple(f"context item {i}" for i in range(count)),
    )
    return (entries, options, context, existing)


def test_benchmark_plan_1000_files(benchmark: _BenchmarkCallable) -> None:
    entries, options, context, existing = _make_inputs(1000)
    rules = build_windows_filename_rules(SafetyOptions())
    result = benchmark(plan, entries, options, context, existing, rules)
    assert result.is_applicable


def test_benchmark_plan_10000_files(benchmark: _BenchmarkCallable) -> None:
    entries, options, context, existing = _make_inputs(10000)
    rules = build_windows_filename_rules(SafetyOptions())
    result = benchmark(plan, entries, options, context, existing, rules)
    assert result.is_applicable
