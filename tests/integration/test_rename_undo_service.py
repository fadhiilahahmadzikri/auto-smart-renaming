"""Integration tests for real renames, swaps, rollback on lock, journal, and undo."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from autosmartrename.adapters.filesystem import OsFileSystemAdapter
from autosmartrename.adapters.journal import JsonLinesJournalAdapter
from autosmartrename.adapters.windows.rules import build_windows_filename_rules
from autosmartrename.core.enums import JournalStatus, OnErrorPolicy, PlanStatus
from autosmartrename.core.models import (
    CounterOptions,
    RenameOptions,
    RenamePlan,
    RenamePlanItem,
    SafetyOptions,
)
from autosmartrename.errors import ErrorCode, ExecutionError
from autosmartrename.services.rename_service import RenameService
from autosmartrename.services.undo_service import UndoService

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path


def test_real_rename_double_apply_rejected_and_undo_roundtrip(tmp_path: Path) -> None:
    files = [tmp_path / "IMG_001.png", tmp_path / "IMG_002.png"]
    for index, path in enumerate(files):
        path.write_text(f"payload-{index}", encoding="utf-8")

    fs = OsFileSystemAdapter()
    journal = JsonLinesJournalAdapter(tmp_path / "journal.jsonl", max_batches=2)
    safety = SafetyOptions()
    rules = build_windows_filename_rules(safety)
    rename_svc = RenameService(fs, journal, rules, safety)
    undo_svc = UndoService(fs, journal, rules)

    plan = rename_svc.build_plan(
        files,
        RenameOptions(prefix="shot", counter=CounterOptions(enabled=True, start=1, width=2)),
        None,
    )
    result = rename_svc.apply_plan(plan)
    assert result.applied_count == 2
    assert (tmp_path / "shot_IMG_001_01.png").read_text(encoding="utf-8") == "payload-0"
    assert (tmp_path / "shot_IMG_002_02.png").read_text(encoding="utf-8") == "payload-1"

    with pytest.raises(ExecutionError) as dup_exc:
        rename_svc.apply_plan(plan)
    assert dup_exc.value.code == ErrorCode.PLAN_ALREADY_APPLIED

    undo_res = undo_svc.undo_last()
    assert undo_res.restored_count == 2
    assert (tmp_path / "IMG_001.png").read_text(encoding="utf-8") == "payload-0"
    assert (tmp_path / "IMG_002.png").read_text(encoding="utf-8") == "payload-1"
    assert not undo_svc.has_undoable_batch()


def test_swap_cycle_and_case_only_rename_with_undo(tmp_path: Path) -> None:
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    c = tmp_path / "case.txt"
    a.write_text("alpha", encoding="utf-8")
    b.write_text("beta", encoding="utf-8")
    c.write_text("gamma", encoding="utf-8")

    fs = OsFileSystemAdapter()
    journal = JsonLinesJournalAdapter(tmp_path / "journal.jsonl")
    safety = SafetyOptions()
    rules = build_windows_filename_rules(safety)
    rename_svc = RenameService(fs, journal, rules, safety)
    undo_svc = UndoService(fs, journal, rules)

    swap_plan = RenamePlan(
        items=(
            RenamePlanItem(source=a, target=b, status=PlanStatus.OK),
            RenamePlanItem(source=b, target=a, status=PlanStatus.OK),
            RenamePlanItem(source=c, target=tmp_path / "CASE.txt", status=PlanStatus.OK),
        )
    )
    rename_svc.apply_plan(swap_plan)
    assert a.read_text(encoding="utf-8") == "beta"
    assert b.read_text(encoding="utf-8") == "alpha"
    assert "CASE.txt" in [p.name for p in tmp_path.iterdir()]

    undo_svc.undo_last()
    assert a.read_text(encoding="utf-8") == "alpha"
    assert b.read_text(encoding="utf-8") == "beta"
    assert "case.txt" in [p.name for p in tmp_path.iterdir()]


def test_locked_file_triggers_full_rollback_leaving_zero_temp_files(tmp_path: Path) -> None:
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("alpha", encoding="utf-8")
    b.write_text("beta", encoding="utf-8")

    class FailingSecondRenameFs(OsFileSystemAdapter):
        def __init__(self) -> None:
            super().__init__()
            self._calls = 0

        def rename(self, source: Path, target: Path) -> None:
            self._calls += 1
            if self._calls == 2:
                raise PermissionError("File locked by another process")
            super().rename(source, target)

    fs = FailingSecondRenameFs()
    journal = JsonLinesJournalAdapter(tmp_path / "journal.jsonl")
    safety = SafetyOptions(on_error=OnErrorPolicy.ROLLBACK)
    rules = build_windows_filename_rules(safety)
    rename_svc = RenameService(fs, journal, rules, safety)

    swap_plan = RenamePlan(
        items=(
            RenamePlanItem(source=a, target=b, status=PlanStatus.OK),
            RenamePlanItem(source=b, target=a, status=PlanStatus.OK),
        )
    )
    with pytest.raises(ExecutionError) as exc_info:
        rename_svc.apply_plan(swap_plan)
    assert exc_info.value.code == ErrorCode.EXECUTION_RENAME_FAILED

    assert a.read_text(encoding="utf-8") == "alpha"
    assert b.read_text(encoding="utf-8") == "beta"
    assert not any(p.name.startswith(rules.temp_prefix) for p in tmp_path.iterdir())
    batches = journal.list_batches()
    assert batches[0].status == JournalStatus.ROLLED_BACK


def test_journal_compaction_and_undo_refusal_when_missing(tmp_path: Path) -> None:
    f1 = tmp_path / "one.txt"
    f1.write_text("1", encoding="utf-8")
    fs = OsFileSystemAdapter()
    journal = JsonLinesJournalAdapter(tmp_path / "journal.jsonl", max_batches=1)
    safety = SafetyOptions(undo_history=1)
    rules = build_windows_filename_rules(safety)
    rename_svc = RenameService(fs, journal, rules, safety)
    undo_svc = UndoService(fs, journal, rules)

    p1 = rename_svc.build_plan([f1], RenameOptions(prefix="step1"), None)
    rename_svc.apply_plan(p1)
    f2 = tmp_path / "step1_one.txt"
    p2 = rename_svc.build_plan([f2], RenameOptions(prefix="step2"), None)
    rename_svc.apply_plan(p2)

    batches: Sequence[object] = journal.list_batches()
    assert len(batches) == 1

    moved = tmp_path / "step2_step1_one.txt"
    moved.unlink()
    with pytest.raises(ExecutionError) as undo_err:
        undo_svc.undo_last()
    assert undo_err.value.code == ErrorCode.UNDO_TARGET_MISSING


def test_continue_policy_recovers_stranded_temp_hops_and_records_partial(tmp_path: Path) -> None:
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    c = tmp_path / "c.txt"
    a.write_text("alpha", encoding="utf-8")
    b.write_text("beta", encoding="utf-8")
    c.write_text("gamma", encoding="utf-8")

    class LockSecondFs(OsFileSystemAdapter):
        def __init__(self) -> None:
            super().__init__()
            self._calls = 0

        def rename(self, source: Path, target: Path) -> None:
            self._calls += 1
            if self._calls == 2:
                raise PermissionError("Locked during cycle step")
            super().rename(source, target)

    fs = LockSecondFs()
    journal = JsonLinesJournalAdapter(tmp_path / "journal.jsonl")
    safety = SafetyOptions(on_error=OnErrorPolicy.CONTINUE)
    rules = build_windows_filename_rules(safety)
    rename_svc = RenameService(fs, journal, rules, safety)

    mixed_plan = RenamePlan(
        items=(
            RenamePlanItem(source=a, target=b, status=PlanStatus.OK),
            RenamePlanItem(source=b, target=a, status=PlanStatus.OK),
            RenamePlanItem(source=c, target=tmp_path / "c_renamed.txt", status=PlanStatus.OK),
        )
    )
    result = rename_svc.apply_plan(mixed_plan)
    assert len(result.failed_pairs) >= 1
    assert (tmp_path / "c_renamed.txt").exists()
    assert a.read_text(encoding="utf-8") == "alpha"
    assert not any(p.name.startswith(rules.temp_prefix) for p in tmp_path.iterdir())
    assert journal.list_batches()[0].status == JournalStatus.PARTIAL
