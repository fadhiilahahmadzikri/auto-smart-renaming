"""Shared transactional step executor with rollback and temp-hop safety."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from autosmartrename.core.enums import OnErrorPolicy
from autosmartrename.core.execution import build_rename_steps
from autosmartrename.errors import ErrorCode, ExecutionError

if TYPE_CHECKING:
    import logging
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from autosmartrename.core.models import RenamePair, RenameStep
    from autosmartrename.core.ports import FileSystemPort


@dataclass(frozen=True, slots=True)
class StepExecutionOptions:
    """Configuration passed into the shared transactional step executor."""

    temp_prefix: str
    on_error: OnErrorPolicy
    logger: logging.Logger


@dataclass(frozen=True, slots=True)
class StepExecutionOutcome:
    """Result of executing a sequence of rename steps."""

    completed_pairs: tuple[RenamePair, ...]
    failed_pairs: tuple[tuple[Path, str], ...]
    rolled_back: bool


def _rollback_completed(
    fs: FileSystemPort,
    completed_steps: Sequence[RenameStep],
    logger: logging.Logger,
) -> None:
    for step in reversed(completed_steps):
        try:
            fs.rename(step.target, step.source)
        except OSError as exc:
            logger.exception("Rollback failed for %s -> %s", step.target, step.source)
            raise ExecutionError(
                ErrorCode.EXECUTION_ROLLBACK_FAILED,
                str(exc),
                details={
                    "source": str(step.target),
                    "target": str(step.source),
                    "reason": str(exc),
                },
            ) from exc


def _recover_stranded_temp_hops(
    fs: FileSystemPort,
    pairs: Sequence[RenamePair],
    executed_steps: Sequence[RenameStep],
    logger: logging.Logger,
) -> dict[tuple[str, ...], Path]:
    location: dict[tuple[str, ...], Path] = {pair.old_path.parts: pair.old_path for pair in pairs}
    reverse_origin: dict[tuple[str, ...], tuple[str, ...]] = {
        pair.old_path.parts: pair.old_path.parts for pair in pairs
    }
    for step in executed_steps:
        origin = reverse_origin.pop(step.source.parts, step.source.parts)
        location[origin] = step.target
        reverse_origin[step.target.parts] = origin

    for pair in pairs:
        curr = location[pair.old_path.parts]
        if curr.parts not in (pair.old_path.parts, pair.new_path.parts):
            try:
                fs.rename(curr, pair.old_path)
                location[pair.old_path.parts] = pair.old_path
            except OSError:
                logger.warning("Could not restore stranded temp file %s", curr)
    return location


def execute_pairs_transactional(
    fs: FileSystemPort,
    pairs: Sequence[RenamePair],
    exec_options: StepExecutionOptions,
    *,
    progress_callback: Callable[[int, int], None] | None = None,
) -> StepExecutionOutcome:
    """Execute rename pairs in dependency-safe order with rollback or best-effort continue."""
    steps = build_rename_steps(pairs, exec_options.temp_prefix)
    total = len(steps)
    completed_steps: list[RenameStep] = []
    failed_pairs: list[tuple[Path, str]] = []

    for index, step in enumerate(steps, start=1):
        try:
            fs.rename(step.source, step.target)
            completed_steps.append(step)
        except OSError as exc:
            exec_options.logger.warning(
                "Rename step failed: %s -> %s (%s)", step.source, step.target, exc
            )
            if exec_options.on_error == OnErrorPolicy.ROLLBACK:
                _rollback_completed(fs, completed_steps, exec_options.logger)
                raise ExecutionError(
                    ErrorCode.EXECUTION_RENAME_FAILED,
                    str(exc),
                    details={
                        "source": str(step.source),
                        "target": str(step.target),
                        "reason": str(exc),
                    },
                ) from exc
            failed_pairs.append((step.source, str(exc)))
        if progress_callback is not None:
            progress_callback(index, total)

    if not failed_pairs:
        return StepExecutionOutcome(
            completed_pairs=tuple(pairs),
            failed_pairs=(),
            rolled_back=False,
        )

    final_locations = _recover_stranded_temp_hops(fs, pairs, completed_steps, exec_options.logger)
    completed = tuple(
        pair
        for pair in pairs
        if (loc := final_locations.get(pair.old_path.parts)) is not None
        and loc.parts == pair.new_path.parts
    )
    return StepExecutionOutcome(
        completed_pairs=completed,
        failed_pairs=tuple(failed_pairs),
        rolled_back=False,
    )
