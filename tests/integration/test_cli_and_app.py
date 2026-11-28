"""Tests for CLI parsing, path-file ingestion, shell check CLI, and rotating log setup."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from autosmartrename.adapters.windows import share_target
from autosmartrename.adapters.windows.share_target import has_package_identity
from autosmartrename.app import _build_cli_overrides, _resolve_input_paths, build_arg_parser, run
from autosmartrename.logging_setup import configure_logging
from autosmartrename.meta import resolve_app_identity


def test_cli_parser_overrides_and_paths_file(tmp_path: Path) -> None:
    paths_file = tmp_path / "paths.txt"
    paths_file.write_text("C:/a/one.png\n\nC:/a/two.png\n", encoding="utf-8")

    parser = build_arg_parser()
    args = parser.parse_args(
        [
            "C:/a/zero.png",
            "--paths-file",
            str(paths_file),
            "--theme",
            "dark",
            "--separator",
            "-",
            "--order-by",
            "mtime",
        ]
    )
    overrides = _build_cli_overrides(args)
    assert overrides == {
        "naming": {"separator": "-", "order_by": "mtime"},
        "ui": {"theme": "dark"},
    }
    resolved = _resolve_input_paths(args)
    assert resolved == [Path("C:/a/zero.png"), Path("C:/a/one.png"), Path("C:/a/two.png")]


def test_check_shell_and_logging_setup(monkeypatch, tmp_path: Path, capsys) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    log_path = configure_logging(resolve_app_identity())
    assert log_path.parent.exists()

    exit_code = run(["--check-shell"])
    assert exit_code == 0
    captured = capsys.readouterr()
    assert captured.out.strip() in {"installed", "not-installed"}


def test_self_test_flag_succeeds(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert run(["--self-test"]) == 0


def test_cleanup_paths_file_and_unpackaged_identity(tmp_path: Path) -> None:
    paths_file = tmp_path / "batch.paths"
    paths_file.write_text("C:/a/one.png\nC:/a/two.png\n", encoding="utf-8")
    args = build_arg_parser().parse_args(["--paths-file", str(paths_file), "--cleanup-paths-file"])
    resolved = _resolve_input_paths(args)
    assert resolved == [Path("C:/a/one.png"), Path("C:/a/two.png")]
    assert not paths_file.exists()
    assert not has_package_identity()


class _FakeShareItem:
    def __init__(self, expected_cls: type, resolved_path: str) -> None:
        self._expected_cls = expected_cls
        self.path = resolved_path

    def as_(self, cls: type) -> _FakeShareItem:
        if cls is not self._expected_cls:
            raise OSError("Interface cast mismatch")
        return self


class _FakeShareDataView:
    def __init__(self, items: list[_FakeShareItem]) -> None:
        self._items = items

    def contains(self, fmt: object) -> bool:
        assert fmt == share_target.StandardDataFormats.storage_items
        return True

    async def get_storage_items_async(self) -> list[_FakeShareItem]:
        return self._items


class _FakeShareOperation:
    def __init__(self, items: list[_FakeShareItem]) -> None:
        self.started = False
        self.completed = False
        self.data = _FakeShareDataView(items)

    def report_started(self) -> None:
        self.started = True

    def report_completed(self) -> None:
        self.completed = True

    def report_error(self, msg: str) -> None:
        raise AssertionError(f"Unexpected report_error: {msg}")


class _FakeShareArgs:
    def __init__(self, op: _FakeShareOperation) -> None:
        self.share_operation = op


class _FakeActivatedArgs:
    kind = share_target.ActivationKind.SHARE_TARGET

    def __init__(self, op: _FakeShareOperation) -> None:
        self._op = op

    def as_(self, cls: type) -> _FakeShareArgs:
        assert cls is share_target.ShareTargetActivatedEventArgs
        return _FakeShareArgs(self._op)


def test_share_target_collects_files_and_folders(monkeypatch, tmp_path: Path) -> None:
    file_item = tmp_path / "a.jpg"
    folder_item = tmp_path / "sub"
    file_item.write_text("x", encoding="utf-8")
    folder_item.mkdir()

    op = _FakeShareOperation(
        [
            _FakeShareItem(share_target.StorageFile, str(file_item)),
            _FakeShareItem(share_target.StorageFolder, str(folder_item)),
        ]
    )
    monkeypatch.setattr(
        share_target.AppInstance,
        "get_activated_event_args",
        staticmethod(lambda: _FakeActivatedArgs(op)),
    )
    paths = asyncio.run(share_target._collect_shared_storage_paths(logging.getLogger("test")))
    assert paths == (file_item, folder_item)
    assert op.started
    assert op.completed
