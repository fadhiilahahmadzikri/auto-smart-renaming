"""Pure two-phase rename sequence resolution and undo pre-flight validation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING
from uuid import uuid4

from autosmartrename.core.models import RenamePair, RenameStep, exact_same_path
from autosmartrename.errors import ErrorCode

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path


@dataclass(slots=True)
class _ActiveMove:
    current_path: Path
    target_path: Path
    is_temp: bool = False


def _key(path: Path) -> tuple[Path, str]:
    return (path.parent, path.name.casefold())


def _default_token() -> str:
    return uuid4().hex[:12]


def _make_temp_path(
    parent: Path,
    temp_prefix: str,
    reserved_keys: set[tuple[Path, str]],
    token_factory: Callable[[], str],
) -> Path:
    while True:
        candidate = parent / f"{temp_prefix}{token_factory()}"
        if _key(candidate) not in reserved_keys:
            return candidate


def build_rename_steps(
    pairs: Sequence[RenamePair],
    temp_prefix: str,
    token_factory: Callable[[], str] | None = None,
) -> tuple[RenameStep, ...]:
    """Order renames safely, breaking dependency cycles via temporary paths."""
    gen_token = token_factory or _default_token
    steps: list[RenameStep] = []
    pending: list[_ActiveMove] = []

    for pair in pairs:
        if exact_same_path(pair.old_path, pair.new_path):
            continue
        if _key(pair.old_path) == _key(pair.new_path):
            steps.append(RenameStep(source=pair.old_path, target=pair.new_path))
        else:
            pending.append(_ActiveMove(current_path=pair.old_path, target_path=pair.new_path))

    occupants: dict[tuple[Path, str], _ActiveMove] = {
        _key(move.current_path): move for move in pending
    }
    reserved_keys: set[tuple[Path, str]] = set(occupants) | {
        _key(move.target_path) for move in pending
    }

    while pending:
        progressed = False
        remaining: list[_ActiveMove] = []
        for move in pending:
            target_key = _key(move.target_path)
            if target_key not in occupants:
                steps.append(RenameStep(source=move.current_path, target=move.target_path))
                occupants.pop(_key(move.current_path), None)
                progressed = True
            else:
                remaining.append(move)

        if not progressed:
            cycle_head = remaining[0]
            tmp_path = _make_temp_path(
                cycle_head.current_path.parent, temp_prefix, reserved_keys, gen_token
            )
            tmp_key = _key(tmp_path)
            reserved_keys.add(tmp_key)
            steps.append(
                RenameStep(source=cycle_head.current_path, target=tmp_path, is_temp_hop=True)
            )
            occupants.pop(_key(cycle_head.current_path), None)
            cycle_head.current_path = tmp_path
            cycle_head.is_temp = True
            occupants[tmp_key] = cycle_head
        pending = remaining

    return tuple(steps)


def validate_undo_pairs(
    pairs: Sequence[RenamePair],
    existing_names_by_dir: Mapping[Path, frozenset[str]],
) -> tuple[tuple[Path, ErrorCode], ...]:
    """Verify every batch pair can be reversed without overwriting unrelated files."""
    if not pairs:
        return ()

    vacated_keys = {_key(pair.new_path) for pair in pairs}
    problems: list[tuple[Path, ErrorCode]] = []

    for pair in pairs:
        new_dir_names = existing_names_by_dir.get(pair.new_path.parent, frozenset())
        if pair.new_path.name.casefold() not in new_dir_names:
            problems.append((pair.new_path, ErrorCode.UNDO_TARGET_MISSING))
            continue

        old_key = _key(pair.old_path)
        old_dir_names = existing_names_by_dir.get(pair.old_path.parent, frozenset())
        old_occupied = pair.old_path.name.casefold() in old_dir_names
        if old_occupied and old_key not in vacated_keys:
            problems.append((pair.old_path, ErrorCode.UNDO_SOURCE_OCCUPIED))

    return tuple(problems)
