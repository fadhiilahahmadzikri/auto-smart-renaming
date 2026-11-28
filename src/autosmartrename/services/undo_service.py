"""Journal-backed undo use case."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from autosmartrename.core.enums import JournalStatus, OnErrorPolicy
from autosmartrename.core.execution import validate_undo_pairs
from autosmartrename.core.models import FilenameRules, RenamePair, UndoResult
from autosmartrename.errors import ErrorCode, ExecutionError
from autosmartrename.services._step_executor import (
    StepExecutionOptions,
    execute_pairs_transactional,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from autosmartrename.core.ports import FileSystemPort, JournalPort


class UndoService:
    """Reverses the most recent applied rename batch safely via journal validation."""

    def __init__(
        self,
        fs: FileSystemPort,
        journal: JournalPort,
        rules: FilenameRules,
        *,
        logger: logging.Logger | None = None,
    ) -> None:
        self._fs = fs
        self._journal = journal
        self._rules = rules
        self._logger = logger or logging.getLogger(__name__)

    def has_undoable_batch(self) -> bool:
        """Return whether an undoable batch currently exists in the journal."""
        return self._journal.latest_undoable() is not None

    def undo_last(
        self,
        *,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> UndoResult:
        """Validate target/source readiness and reverse the most recent applied batch."""
        batch = self._journal.latest_undoable()
        if batch is None or not batch.pairs:
            raise ExecutionError(
                ErrorCode.UNDO_NOTHING_AVAILABLE,
                "No completed rename batch is available to undo.",
            )

        directories: set[Path] = set()
        for pair in batch.pairs:
            directories.add(pair.old_path.parent)
            directories.add(pair.new_path.parent)
        existing_by_dir = {
            directory: self._fs.list_directory_casefolded(directory) for directory in directories
        }

        problems = validate_undo_pairs(batch.pairs, existing_by_dir)
        if problems:
            first_path, first_code = problems[0]
            raise ExecutionError(
                first_code,
                f"Cannot undo batch safely: {first_path}",
                details={"path": str(first_path)},
            )

        reverse_pairs = tuple(
            RenamePair(old_path=pair.new_path, new_path=pair.old_path)
            for pair in reversed(batch.pairs)
        )
        execute_pairs_transactional(
            self._fs,
            reverse_pairs,
            StepExecutionOptions(
                temp_prefix=self._rules.temp_prefix,
                on_error=OnErrorPolicy.ROLLBACK,
                logger=self._logger,
            ),
            progress_callback=progress_callback,
        )
        self._journal.update_status(batch.batch_id, JournalStatus.UNDONE)
        return UndoResult(
            batch_id=batch.batch_id,
            restored_count=len(reverse_pairs),
            restored_pairs=reverse_pairs,
        )
