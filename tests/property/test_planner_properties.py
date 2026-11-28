"""Property-based invariant tests using Hypothesis."""

from __future__ import annotations

from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from autosmartrename.adapters.windows.rules import build_windows_filename_rules
from autosmartrename.core.enums import (
    CaseStyle,
    CounterPosition,
    Direction,
    ExtensionMode,
    PlanStatus,
)
from autosmartrename.core.models import CounterOptions, RenameOptions, SafetyOptions
from autosmartrename.core.planner import plan
from autosmartrename.core.sanitize import split_filename

_SAFE_STEMS = st.text(
    alphabet=st.sampled_from("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_- "),
    min_size=1,
    max_size=16,
).filter(lambda s: s.strip() != "" and not s.endswith(" "))

_SAFE_EXTS = st.sampled_from(["", ".txt", ".png", ".tar.gz", ".JPG"])

_FILENAMES = st.builds(lambda stem, ext: f"{stem}{ext}", _SAFE_STEMS, _SAFE_EXTS)

_RULES = build_windows_filename_rules(SafetyOptions())


@settings(max_examples=80)
@given(
    names=st.lists(_FILENAMES, min_size=1, max_size=20),
    prefix=st.text(alphabet="abcdef012_", min_size=0, max_size=6),
    suffix=st.text(alphabet="xyz_", min_size=0, max_size=4),
    keep_stem=st.booleans(),
    counter_enabled=st.booleans(),
    direction=st.sampled_from([Direction.INCREMENT, Direction.DECREMENT]),
    start=st.integers(min_value=0, max_value=50),
    step=st.integers(min_value=1, max_value=5),
    width=st.integers(min_value=1, max_value=5),
    case_style=st.sampled_from([CaseStyle.PRESERVE, CaseStyle.LOWER, CaseStyle.UPPER]),
    ext_mode=st.sampled_from([ExtensionMode.LAST, ExtensionMode.ALL]),
)
def test_planner_invariants(
    names: list[str],
    prefix: str,
    suffix: str,
    keep_stem: bool,
    counter_enabled: bool,
    direction: Direction,
    start: int,
    step: int,
    width: int,
    case_style: CaseStyle,
    ext_mode: ExtensionMode,
) -> None:
    base = Path("C:/prop")
    unique_paths = list({name.casefold(): base / name for name in names}.values())
    existing = {base: frozenset(p.name.casefold() for p in unique_paths)}
    options = RenameOptions(
        prefix=prefix,
        suffix=suffix,
        keep_original_stem=keep_stem,
        case_style=case_style,
        extension_mode=ext_mode,
        counter=CounterOptions(
            enabled=counter_enabled,
            direction=direction,
            start=start,
            step=step,
            width=width,
            position=CounterPosition.AFTER_STEM,
        ),
    )

    p1 = plan(unique_paths, options, None, existing, _RULES)
    p2 = plan(unique_paths, options, None, existing, _RULES)
    assert p1 == p2

    if p1.is_applicable:
        actionable_targets = [
            item.target.name.casefold() for item in p1.items if item.target is not None
        ]
        assert len(actionable_targets) == len(set(actionable_targets))

    for item in p1.items:
        if item.target is not None and item.status == PlanStatus.OK:
            _, src_ext = split_filename(item.source.name, ext_mode)
            _, dst_ext = split_filename(item.target.name, ext_mode)
            assert dst_ext == src_ext
            assert not item.target.name.endswith((" ", "."))
            base_part = item.target.name.split(".", 1)[0].upper()
            assert base_part not in _RULES.reserved_device_names
