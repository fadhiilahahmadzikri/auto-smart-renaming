"""Unit tests for pure cycle-safe rename step ordering and undo pre-flight checks."""

from __future__ import annotations

from pathlib import Path

from autosmartrename.core.execution import build_rename_steps, validate_undo_pairs
from autosmartrename.core.models import RenamePair
from autosmartrename.errors import ErrorCode


def test_chain_executes_without_temp_files() -> None:
    d = Path("C:/test")
    pairs = [
        RenamePair(d / "a.txt", d / "b.txt"),
        RenamePair(d / "b.txt", d / "c.txt"),
    ]
    steps = build_rename_steps(pairs, ".asr-tmp-")
    assert [(s.source.name, s.target.name, s.is_temp_hop) for s in steps] == [
        ("b.txt", "c.txt", False),
        ("a.txt", "b.txt", False),
    ]


def test_swap_cycle_uses_single_temp_hop() -> None:
    d = Path("C:/test")
    pairs = [
        RenamePair(d / "a.txt", d / "b.txt"),
        RenamePair(d / "b.txt", d / "a.txt"),
    ]
    tokens = iter(["tok1"])
    steps = build_rename_steps(pairs, ".asr-tmp-", token_factory=lambda: next(tokens))
    assert [(s.source.name, s.target.name, s.is_temp_hop) for s in steps] == [
        ("a.txt", ".asr-tmp-tok1", True),
        ("b.txt", "a.txt", False),
        (".asr-tmp-tok1", "b.txt", False),
    ]


def test_validate_undo_pairs_checks_missing_occupied_and_case_only() -> None:
    d = Path("C:/test")
    ok_swap = [RenamePair(d / "a.txt", d / "b.txt"), RenamePair(d / "b.txt", d / "a.txt")]
    assert validate_undo_pairs(ok_swap, {d: frozenset({"a.txt", "b.txt"})}) == ()

    case_only = [RenamePair(d / "a.txt", d / "A.txt")]
    assert validate_undo_pairs(case_only, {d: frozenset({"a.txt"})}) == ()

    missing = validate_undo_pairs([RenamePair(d / "a.txt", d / "b.txt")], {d: frozenset()})
    assert missing == ((d / "b.txt", ErrorCode.UNDO_TARGET_MISSING),)

    occupied = validate_undo_pairs(
        [RenamePair(d / "a.txt", d / "b.txt")],
        {d: frozenset({"a.txt", "b.txt"})},
    )
    assert occupied == ((d / "a.txt", ErrorCode.UNDO_SOURCE_OCCUPIED),)
