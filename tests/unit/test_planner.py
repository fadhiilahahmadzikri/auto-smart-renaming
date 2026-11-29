"""Unit tests for the pure planner."""

from __future__ import annotations

from pathlib import Path

from autosmartrename.core.enums import (
    ContextMode,
    IssueCode,
    MissingContextPolicy,
    OrderBy,
    PlanStatus,
)
from autosmartrename.core.models import (
    ContextData,
    ContextOptions,
    CounterOptions,
    FileEntry,
    FilenameRules,
    RenameOptions,
)
from autosmartrename.core.planner import plan


def test_keyed_context_stem_fallback_and_ambiguity(windows_rules: FilenameRules) -> None:
    d = Path("C:/media")
    files = [d / "shot.png", d / "shot.jpg", d / "unique.png"]
    existing = {d: frozenset({"shot.png", "shot.jpg", "unique.png"})}
    context = ContextData(
        mode=ContextMode.KEYED,
        keyed_entries=(("shot", "hero"), ("unique", "logo")),
    )
    result = plan(files, RenameOptions(), context, existing, windows_rules)
    by_name = {item.source.name: item for item in result.items}
    assert by_name["shot.png"].status == PlanStatus.INVALID
    assert by_name["shot.png"].issues[0].code == IssueCode.AMBIGUOUS_CONTEXT_KEY
    assert by_name["shot.jpg"].status == PlanStatus.INVALID
    assert by_name["unique.png"].status == PlanStatus.OK
    assert by_name["unique.png"].target == d / "unique_logo.png"
    assert not result.is_applicable


def test_positional_context_and_missing_policies(windows_rules: FilenameRules) -> None:
    d = Path("C:/media")
    files = [d / "img10.png", d / "img2.png", d / "img1.png"]
    existing = {d: frozenset({"img1.png", "img2.png", "img10.png"})}
    context = ContextData(
        mode=ContextMode.POSITIONAL,
        positional_entries=("first screen", "second screen"),
    )

    warn_plan = plan(
        files,
        RenameOptions(
            prefix="s",
            keep_original_stem=False,
            counter=CounterOptions(enabled=True, start=1, width=2),
            context=ContextOptions(on_missing=MissingContextPolicy.WARN),
        ),
        context,
        existing,
        windows_rules,
    )
    assert warn_plan.warnings[0].code == IssueCode.CONTEXT_LENGTH_MISMATCH
    assert [i.target.name if i.target else None for i in warn_plan.items] == [
        "s_01_first_screen.png",
        "s_02_second_screen.png",
        "s_03.png",
    ]
    assert warn_plan.items[2].status == PlanStatus.MISSING_CONTEXT
    assert warn_plan.is_applicable

    skip_plan = plan(
        files,
        RenameOptions(
            prefix="s",
            keep_original_stem=False,
            counter=CounterOptions(enabled=True, start=1, width=2),
            context=ContextOptions(on_missing=MissingContextPolicy.SKIP),
        ),
        context,
        existing,
        windows_rules,
    )
    assert skip_plan.items[2].target is None
    assert skip_plan.items[2].status == PlanStatus.MISSING_CONTEXT
    assert skip_plan.is_applicable

    block_plan = plan(
        files,
        RenameOptions(
            prefix="s",
            keep_original_stem=False,
            counter=CounterOptions(enabled=True, start=1, width=2),
            context=ContextOptions(on_missing=MissingContextPolicy.BLOCK),
        ),
        context,
        existing,
        windows_rules,
    )
    assert block_plan.items[2].status == PlanStatus.INVALID
    assert not block_plan.is_applicable


def test_planner_is_deterministic_and_idempotent(windows_rules: FilenameRules) -> None:
    d = Path("C:/media")
    files = [d / "b.png", d / "a.png"]
    existing = {d: frozenset({"a.png", "b.png"})}
    opts = RenameOptions(prefix="clip")
    p1 = plan(files, opts, None, existing, windows_rules)
    p2 = plan(files, opts, None, existing, windows_rules)
    assert p1 == p2


def test_manual_override_resolves_batch_conflict_and_validates_os_rules(
    windows_rules: FilenameRules,
) -> None:
    d = Path("C:/media")
    a = FileEntry(path=d / "a.png", mtime_ns=20)
    b = FileEntry(path=d / "b.png", mtime_ns=10, manual_name="fixed_b.png")
    existing = {d: frozenset({"a.png", "b.png", "taken.png"})}
    opts = RenameOptions(prefix="same", keep_original_stem=False, order_by=OrderBy.MTIME)

    resolved = plan([a, b], opts, None, existing, windows_rules)
    by_src = {item.source.name: item for item in resolved.items}
    assert by_src["a.png"].status == PlanStatus.OK
    assert by_src["a.png"].is_manual is False
    assert by_src["b.png"].target == d / "fixed_b.png"
    assert by_src["b.png"].status == PlanStatus.OK
    assert by_src["b.png"].is_manual is True
    assert resolved.is_applicable

    invalid_cases = ("bad:name.png", "../evil.png", "CON.png", "trailing.", "   ")
    for bad in invalid_cases:
        bad_plan = plan(
            [a, FileEntry(path=d / "b.png", manual_name=bad)],
            opts,
            None,
            existing,
            windows_rules,
        )
        bad_item = next(i for i in bad_plan.items if i.source.name == "b.png")
        assert bad_item.status == PlanStatus.INVALID
        assert bad_item.target is None
        assert not bad_plan.is_applicable

    disk_conflict = plan(
        [a, FileEntry(path=d / "b.png", manual_name="taken.png")],
        opts,
        None,
        existing,
        windows_rules,
    )
    taken_item = next(i for i in disk_conflict.items if i.source.name == "b.png")
    assert taken_item.status == PlanStatus.CONFLICT
    assert not disk_conflict.is_applicable
