"""Pure deterministic rename planner."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING

from autosmartrename.core.builder import compose_filename
from autosmartrename.core.conflicts import resolve_conflicts
from autosmartrename.core.enums import (
    ContextMode,
    IssueCode,
    MissingContextPolicy,
    PlanStatus,
)
from autosmartrename.core.models import (
    ContextData,
    FileEntry,
    FilenameRules,
    Issue,
    PlanWarning,
    RenameOptions,
    RenamePlan,
    RenamePlanItem,
    exact_same_path,
)
from autosmartrename.core.sanitize import (
    slugify_context,
    split_filename,
    validate_filename_in_directory,
    validate_target_path,
)
from autosmartrename.core.segments import format_counter_segment
from autosmartrename.core.sorting import normalize_file_entries, sort_file_entries

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path


@dataclass(frozen=True, slots=True)
class _KeyedLookup:
    exact: Mapping[str, str]
    stem: Mapping[str, str]
    ambiguous_keys: frozenset[str]
    stem_counts: Mapping[str, int]


@dataclass(frozen=True, slots=True)
class _PlannerEnv:
    options: RenameOptions
    context: ContextData | None
    keyed_lookup: _KeyedLookup | None
    rules: FilenameRules


def _build_keyed_lookup(
    entries: Sequence[tuple[str, str]],
    sorted_files: Sequence[FileEntry],
    options: RenameOptions,
) -> _KeyedLookup:
    exact: dict[str, str] = {}
    ambiguous: set[str] = set()
    for raw_key, raw_value in entries:
        folded = raw_key.casefold()
        if folded in exact:
            ambiguous.add(folded)
        else:
            exact[folded] = raw_value

    stem_counts: dict[str, int] = defaultdict(int)
    for entry in sorted_files:
        stem, _ = split_filename(entry.path.name, options.extension_mode)
        stem_counts[stem.casefold()] += 1

    return _KeyedLookup(
        exact=exact,
        stem=exact,
        ambiguous_keys=frozenset(ambiguous),
        stem_counts=stem_counts,
    )


def _lookup_keyed_context(
    entry: FileEntry,
    lookup: _KeyedLookup,
    options: RenameOptions,
) -> tuple[str | None, Issue | None]:
    full_folded = entry.path.name.casefold()
    if full_folded in lookup.ambiguous_keys:
        return (None, Issue(code=IssueCode.AMBIGUOUS_CONTEXT_KEY, detail=entry.path.name))
    if full_folded in lookup.exact:
        return (lookup.exact[full_folded], None)

    stem, _ = split_filename(entry.path.name, options.extension_mode)
    stem_folded = stem.casefold()
    if stem_folded in lookup.ambiguous_keys:
        return (None, Issue(code=IssueCode.AMBIGUOUS_CONTEXT_KEY, detail=stem))
    if stem_folded in lookup.stem:
        if lookup.stem_counts.get(stem_folded, 0) > 1:
            return (None, Issue(code=IssueCode.AMBIGUOUS_CONTEXT_KEY, detail=stem))
        return (lookup.stem[stem_folded], None)
    return (None, None)


def _resolve_context_for_row(
    index: int,
    entry: FileEntry,
    env: _PlannerEnv,
) -> tuple[str | None, bool, Issue | None]:
    if env.context is None:
        return (None, False, None)
    if env.context.mode == ContextMode.POSITIONAL:
        raw = (
            env.context.positional_entries[index]
            if index < len(env.context.positional_entries)
            else None
        )
        issue = None
    elif env.keyed_lookup is None:
        raw, issue = (None, None)
    else:
        raw, issue = _lookup_keyed_context(entry, env.keyed_lookup, env.options)

    if issue is not None:
        return (None, False, issue)
    cleaned = slugify_context(raw or "", env.options.context.slug_style, env.rules)
    if not cleaned:
        return (None, True, None)
    return (cleaned, False, None)


def _handle_missing_context(
    source: Path,
    policy: MissingContextPolicy,
) -> RenamePlanItem | None:
    issue = (Issue(code=IssueCode.MISSING_CONTEXT, detail=source.name),)
    if policy == MissingContextPolicy.BLOCK:
        return RenamePlanItem(source=source, target=None, status=PlanStatus.INVALID, issues=issue)
    if policy == MissingContextPolicy.SKIP:
        return RenamePlanItem(
            source=source,
            target=None,
            status=PlanStatus.MISSING_CONTEXT,
            issues=issue,
        )
    return None


def _plan_manual_item(entry: FileEntry, raw_name: str, env: _PlannerEnv) -> RenamePlanItem:
    composed_stem, _ = split_filename(raw_name, env.options.extension_mode)
    candidate, validation_issues = validate_filename_in_directory(
        entry.path.parent,
        raw_name,
        composed_stem,
        env.rules,
    )
    if candidate is None or validation_issues:
        return RenamePlanItem(
            source=entry.path,
            target=None,
            status=PlanStatus.INVALID,
            issues=validation_issues,
            is_manual=True,
        )
    status = PlanStatus.UNCHANGED if exact_same_path(candidate, entry.path) else PlanStatus.OK
    return RenamePlanItem(
        source=entry.path,
        target=candidate,
        status=status,
        issues=(),
        is_manual=True,
    )


def _plan_single_item(index: int, entry: FileEntry, env: _PlannerEnv) -> RenamePlanItem:
    if entry.manual_name is not None:
        return _plan_manual_item(entry, entry.manual_name, env)

    counter_seg, counter_issue = format_counter_segment(index, env.options.counter)
    slug_context, missing_context, context_issue = _resolve_context_for_row(index, entry, env)
    if context_issue is not None:
        return RenamePlanItem(
            source=entry.path, target=None, status=PlanStatus.INVALID, issues=(context_issue,)
        )
    if counter_issue is not None:
        return RenamePlanItem(
            source=entry.path, target=None, status=PlanStatus.INVALID, issues=(counter_issue,)
        )

    if missing_context:
        blocked = _handle_missing_context(entry.path, env.options.context.on_missing)
        if blocked is not None:
            return blocked

    stem, ext = split_filename(entry.path.name, env.options.extension_mode)
    composed_stem, new_name = compose_filename(stem, ext, env.options, counter_seg, slug_context)
    candidate = entry.path.parent / new_name
    validation_issues = validate_target_path(candidate, composed_stem, env.rules)
    row_issues = (
        (Issue(code=IssueCode.MISSING_CONTEXT, detail=entry.path.name),) if missing_context else ()
    )
    if validation_issues:
        return RenamePlanItem(
            source=entry.path,
            target=None,
            status=PlanStatus.INVALID,
            issues=(*row_issues, *validation_issues),
            context_used=slug_context,
        )

    base_status = PlanStatus.UNCHANGED if exact_same_path(candidate, entry.path) else PlanStatus.OK
    status = PlanStatus.MISSING_CONTEXT if missing_context else base_status
    return RenamePlanItem(
        source=entry.path,
        target=candidate,
        status=status,
        issues=row_issues,
        context_used=slug_context,
    )


def plan(
    files: Sequence[Path | FileEntry],
    options: RenameOptions,
    context: ContextData | None,
    existing_names: Mapping[Path, frozenset[str]],
    rules: FilenameRules,
) -> RenamePlan:
    """Compute a deterministic, conflict-checked rename plan without side effects."""
    normalized = normalize_file_entries(files)
    sorted_files = sort_file_entries(normalized, options.order_by)
    warnings: list[PlanWarning] = []
    keyed_lookup: _KeyedLookup | None = None

    if context is not None:
        if context.mode == ContextMode.KEYED:
            keyed_lookup = _build_keyed_lookup(context.keyed_entries, sorted_files, options)
        elif len(context.positional_entries) != len(sorted_files):
            warnings.append(
                PlanWarning(
                    code=IssueCode.CONTEXT_LENGTH_MISMATCH,
                    detail=f"{len(context.positional_entries)}:{len(sorted_files)}",
                )
            )

    env = _PlannerEnv(options=options, context=context, keyed_lookup=keyed_lookup, rules=rules)
    raw_items = [_plan_single_item(index, entry, env) for index, entry in enumerate(sorted_files)]
    checked_items = resolve_conflicts(raw_items, existing_names)
    return RenamePlan(items=checked_items, warnings=tuple(warnings))
