"""Single-pass O(n) NTFS-aware conflict detection for planned renames."""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from autosmartrename.core.enums import IssueCode, PlanStatus
from autosmartrename.core.models import Issue, RenamePlanItem, exact_same_path

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path


def _path_key(path: Path) -> tuple[Path, str]:
    return (path.parent, path.name.casefold())


def resolve_conflicts(
    items: Sequence[RenamePlanItem],
    existing_names: Mapping[Path, frozenset[str]],
) -> tuple[RenamePlanItem, ...]:
    """Detect in-batch target collisions and existing disk conflicts without false positives."""
    moving_sources: set[tuple[Path, str]] = {
        _path_key(item.source)
        for item in items
        if item.target is not None and not exact_same_path(item.target, item.source)
    }
    target_counts = Counter(_path_key(item.target) for item in items if item.target is not None)

    resolved: list[RenamePlanItem] = []
    for item in items:
        if item.target is None or item.status in {PlanStatus.UNCHANGED, PlanStatus.INVALID}:
            resolved.append(item)
            continue

        target_key = _path_key(item.target)
        source_key = _path_key(item.source)
        conflict_issues = list(item.issues)

        if target_counts[target_key] > 1:
            conflict_issues.append(Issue(code=IssueCode.DUPLICATE_TARGET, detail=item.target.name))

        dir_entries = existing_names.get(item.target.parent, frozenset())
        exists_on_disk = item.target.name.casefold() in dir_entries
        is_self_case_only = target_key == source_key
        is_vacated = target_key in moving_sources
        if exists_on_disk and not is_self_case_only and not is_vacated:
            conflict_issues.append(
                Issue(code=IssueCode.TARGET_ALREADY_EXISTS, detail=item.target.name)
            )

        has_conflict = any(
            issue.code in {IssueCode.DUPLICATE_TARGET, IssueCode.TARGET_ALREADY_EXISTS}
            for issue in conflict_issues
        )
        new_status = PlanStatus.CONFLICT if has_conflict else item.status
        resolved.append(
            RenamePlanItem(
                source=item.source,
                target=item.target,
                status=new_status,
                issues=tuple(conflict_issues),
                context_used=item.context_used,
                is_manual=item.is_manual,
            )
        )
    return tuple(resolved)
