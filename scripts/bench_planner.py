"""Quick planner latency benchmark against blueprint targets (1k and 10k files)."""

from __future__ import annotations

import time
from pathlib import Path

from autosmartrename.adapters.windows.rules import build_windows_filename_rules
from autosmartrename.core.enums import ContextMode, Direction
from autosmartrename.core.models import (
    ContextData,
    CounterOptions,
    FileEntry,
    RenameOptions,
    SafetyOptions,
)
from autosmartrename.core.planner import plan


def _run_bench(count: int) -> float:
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
        positional_entries=tuple(f"context label {i}" for i in range(count)),
    )
    rules = build_windows_filename_rules(SafetyOptions())
    t0 = time.perf_counter()
    result = plan(entries, options, context, existing, rules)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert result.is_applicable
    return elapsed_ms


def main() -> int:
    """Measure 1,000 and 10,000 file planning latencies."""
    for count in (1000, 10000):
        elapsed = _run_bench(count)
        print(f"{count} files: {elapsed:.2f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
