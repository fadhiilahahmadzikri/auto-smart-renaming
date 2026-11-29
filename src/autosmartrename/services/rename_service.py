"""Plan and transactional apply use cases."""

from __future__ import annotations

import dataclasses
import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from autosmartrename.core.enums import JournalStatus
from autosmartrename.core.models import (
    ApplyResult,
    ContextData,
    FilenameRules,
    JournalBatch,
    RenameOptions,
    RenamePair,
    RenamePlan,
    SafetyOptions,
)
from autosmartrename.core.planner import plan as build_pure_plan
from autosmartrename.errors import ErrorCode, ExecutionError, PlanError
from autosmartrename.services._step_executor import (
    StepExecutionOptions,
    execute_pairs_transactional,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from autosmartrename.core.ports import FileSystemPort, JournalPort


def _plan_fingerprint(rename_plan: RenamePlan) -> tuple[tuple[str, str], ...]:
    return tuple(
        (str(item.source), str(item.target))
        for item in rename_plan.actionable_items
        if item.target is not None
    )


class RenameService:
    """Use case coordinator for preview planning and transactional batch renaming."""

    def __init__(
        self,
        fs: FileSystemPort,
        journal: JournalPort,
        rules: FilenameRules,
        safety: SafetyOptions,
        *,
        logger: logging.Logger | None = None,
    ) -> None:
        self._fs = fs
        self._journal = journal
        self._rules = rules
        self._safety = safety
        self._logger = logger or logging.getLogger(__name__)
        self._applied_fingerprints: set[tuple[tuple[str, str], ...]] = set()

    def build_plan(
        self,
        files: Sequence[Path],
        options: RenameOptions,
        context: ContextData | None,
        *,
        manual_overrides: Mapping[Path, str] | None = None,
    ) -> RenamePlan:
        """Inspect filesystem once per parent directory and compute a deterministic plan."""
        entries = self._fs.read_file_entries(files)
        if manual_overrides:
            override_by_key = {
                (path.parent, path.name.casefold()): name for path, name in manual_overrides.items()
            }
            entries = tuple(
                dataclasses.replace(
                    entry,
                    manual_name=override_by_key.get(
                        (entry.path.parent, entry.path.name.casefold())
                    ),
                )
                for entry in entries
            )
        existing_by_dir = {
            directory: self._fs.list_directory_casefolded(directory)
            for directory in {entry.path.parent for entry in entries}
        }
        return build_pure_plan(entries, options, context, existing_by_dir, self._rules)

    def apply_plan(
        self,
        rename_plan: RenamePlan,
        *,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> ApplyResult:
        """Journal intent and apply all actionable renames transactionally."""
        if not rename_plan.items:
            raise PlanError(ErrorCode.PLAN_EMPTY, "No files selected to rename.")
        if not rename_plan.is_applicable:
            raise PlanError(
                ErrorCode.PLAN_NOT_APPLICABLE,
                "Resolve plan conflicts before applying.",
            )

        fingerprint = _plan_fingerprint(rename_plan)
        if not fingerprint:
            raise PlanError(ErrorCode.PLAN_EMPTY, "No filenames would change.")
        if fingerprint in self._applied_fingerprints:
            raise ExecutionError(
                ErrorCode.PLAN_ALREADY_APPLIED,
                "This rename plan has already been applied.",
            )

        pairs = tuple(
            RenamePair(old_path=item.source, new_path=item.target)
            for item in rename_plan.actionable_items
            if item.target is not None
        )
        batch_id = uuid4().hex
        intent = JournalBatch(
            batch_id=batch_id,
            timestamp_iso=datetime.now(tz=UTC).isoformat(),
            status=JournalStatus.PENDING,
            pairs=pairs,
        )
        self._journal.record_intent(intent)

        try:
            outcome = execute_pairs_transactional(
                self._fs,
                pairs,
                StepExecutionOptions(
                    temp_prefix=self._rules.temp_prefix,
                    on_error=self._safety.on_error,
                    logger=self._logger,
                ),
                progress_callback=progress_callback,
            )
        except ExecutionError:
            self._journal.update_status(batch_id, JournalStatus.ROLLED_BACK)
            raise

        status = JournalStatus.PARTIAL if outcome.failed_pairs else JournalStatus.APPLIED
        self._journal.update_status(batch_id, status, pairs=outcome.completed_pairs)
        self._applied_fingerprints.add(fingerprint)

        skipped_count = len(rename_plan.items) - len(pairs)
        return ApplyResult(
            batch_id=batch_id,
            applied_count=len(outcome.completed_pairs),
            skipped_count=skipped_count,
            applied_pairs=outcome.completed_pairs,
            failed_pairs=outcome.failed_pairs,
            rolled_back=outcome.rolled_back,
        )
