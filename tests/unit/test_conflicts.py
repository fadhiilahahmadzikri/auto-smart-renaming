"""Unit tests for NTFS-aware conflict detection."""

from __future__ import annotations

from pathlib import Path

from autosmartrename.core.conflicts import resolve_conflicts
from autosmartrename.core.enums import IssueCode, PlanStatus
from autosmartrename.core.models import RenamePlanItem


def test_case_only_self_rename_and_swap_have_no_conflict() -> None:
    d = Path("C:/files")
    items = [
        RenamePlanItem(source=d / "a.txt", target=d / "A.txt", status=PlanStatus.OK),
        RenamePlanItem(source=d / "x.txt", target=d / "y.txt", status=PlanStatus.OK),
        RenamePlanItem(source=d / "y.txt", target=d / "x.txt", status=PlanStatus.OK),
    ]
    existing = {d: frozenset({"a.txt", "x.txt", "y.txt"})}
    resolved = resolve_conflicts(items, existing)
    assert all(item.status == PlanStatus.OK for item in resolved)


def test_in_batch_duplicate_and_disk_collision_detected_case_insensitively() -> None:
    d = Path("C:/files")
    items = [
        RenamePlanItem(source=d / "1.txt", target=d / "Same.txt", status=PlanStatus.OK),
        RenamePlanItem(source=d / "2.txt", target=d / "same.txt", status=PlanStatus.OK),
        RenamePlanItem(source=d / "3.txt", target=d / "existing.txt", status=PlanStatus.OK),
    ]
    existing = {d: frozenset({"1.txt", "2.txt", "3.txt", "existing.txt"})}
    resolved = resolve_conflicts(items, existing)
    assert resolved[0].status == PlanStatus.CONFLICT
    assert resolved[1].status == PlanStatus.CONFLICT
    assert resolved[0].issues[0].code == IssueCode.DUPLICATE_TARGET
    assert resolved[2].status == PlanStatus.CONFLICT
    assert resolved[2].issues[0].code == IssueCode.TARGET_ALREADY_EXISTS


def test_collision_against_unchanged_item_is_flagged() -> None:
    d = Path("C:/files")
    items = [
        RenamePlanItem(source=d / "a.txt", target=d / "a.txt", status=PlanStatus.UNCHANGED),
        RenamePlanItem(source=d / "b.txt", target=d / "a.txt", status=PlanStatus.OK),
    ]
    existing = {d: frozenset({"a.txt", "b.txt"})}
    resolved = resolve_conflicts(items, existing)
    assert resolved[0].status == PlanStatus.UNCHANGED
    assert resolved[1].status == PlanStatus.CONFLICT
