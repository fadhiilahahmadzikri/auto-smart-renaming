"""Pure slot-based filename composition."""

from __future__ import annotations

from typing import TYPE_CHECKING

from autosmartrename.core.enums import ContextPlacement, CounterPosition
from autosmartrename.core.segments import apply_case_style, counter_for_position

if TYPE_CHECKING:
    from autosmartrename.core.models import RenameOptions


def _context_for(
    context_segment: str | None,
    actual: ContextPlacement,
    expected: ContextPlacement,
) -> str:
    if context_segment is None or actual != expected:
        return ""
    return context_segment


def compose_filename(
    original_stem: str,
    extension: str,
    options: RenameOptions,
    counter_segment: str | None,
    context_segment: str | None,
) -> tuple[str, str]:
    """Assemble ordered non-empty slots into (composed_stem, final_filename)."""
    placement = options.context.placement
    counter_pos = options.counter.position
    raw_slots = (
        options.prefix,
        _context_for(context_segment, placement, ContextPlacement.AFTER_PREFIX),
        counter_for_position(counter_segment, counter_pos, CounterPosition.BEFORE_STEM),
        original_stem if options.keep_original_stem else "",
        counter_for_position(counter_segment, counter_pos, CounterPosition.AFTER_STEM),
        _context_for(context_segment, placement, ContextPlacement.BEFORE_SUFFIX),
        options.suffix,
        _context_for(context_segment, placement, ContextPlacement.END),
    )
    non_empty = [slot for slot in raw_slots if slot != ""]
    joined_stem = options.separator.join(non_empty)
    styled_stem = apply_case_style(joined_stem, options.case_style)
    return (styled_stem, f"{styled_stem}{extension}")
