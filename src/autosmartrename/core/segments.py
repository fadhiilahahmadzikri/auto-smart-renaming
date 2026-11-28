"""Pure slot segment formatting helpers."""

from __future__ import annotations

from autosmartrename.core.enums import CaseStyle, CounterPosition, Direction, IssueCode
from autosmartrename.core.models import CounterOptions, Issue


def compute_counter_value(index: int, counter: CounterOptions) -> int:
    """Compute the integer counter value for zero-based file index."""
    if counter.direction == Direction.DECREMENT:
        return counter.start - (index * counter.step)
    return counter.start + (index * counter.step)


def format_counter_segment(index: int, counter: CounterOptions) -> tuple[str | None, Issue | None]:
    """Format the counter slot string or return a validation issue when invalid."""
    if not counter.enabled:
        return (None, None)
    if counter.step <= 0:
        return (None, Issue(code=IssueCode.INVALID_COUNTER_STEP, detail=str(counter.step)))
    value = compute_counter_value(index, counter)
    if value < 0 and not counter.allow_negative:
        return (None, Issue(code=IssueCode.NEGATIVE_COUNTER, detail=str(value)))
    width = max(1, counter.width)
    if value < 0:
        return (f"-{abs(value):0{width}d}", None)
    return (f"{value:0{width}d}", None)


def counter_for_position(
    counter_segment: str | None,
    actual: CounterPosition,
    expected: CounterPosition,
) -> str:
    """Return the counter segment only when it belongs to the expected slot position."""
    if counter_segment is None or actual != expected:
        return ""
    return counter_segment


def apply_case_style(text: str, case_style: CaseStyle) -> str:
    """Apply configured casing to the composed stem."""
    if case_style == CaseStyle.LOWER:
        return text.lower()
    if case_style == CaseStyle.UPPER:
        return text.upper()
    return text
