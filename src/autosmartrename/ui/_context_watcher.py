"""Debounced Qt file system watcher and sync controller for external JSON context edits."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QFileSystemWatcher, QObject, QTimer, pyqtSignal

from autosmartrename.core.enums import ContextMode
from autosmartrename.errors import AsrError
from autosmartrename.ui.strings import UiStrings

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from autosmartrename.core.models import ContextData
    from autosmartrename.core.ports import EditorOpenerPort
    from autosmartrename.services.context_service import ContextService

_SYNC_DEBOUNCE_MS = 150


def is_blank_keyed_template(data: ContextData) -> bool:
    """Return True when a keyed context contains no non-whitespace values yet."""
    return data.mode == ContextMode.KEYED and all(
        not value.strip() for _, value in data.keyed_entries
    )


class ContextFileWatcher(QObject):
    """Watches an active context file across direct writes and atomic editor saves."""

    file_changed = pyqtSignal(object, arguments=())

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)  # type: ignore[arg-type]  # PyQt6 6.12 stub types parent as Self
        self._target: Path | None = None
        self._watcher = QFileSystemWatcher(self)
        self._watcher.fileChanged.connect(self._schedule_emit)
        self._watcher.directoryChanged.connect(self._on_directory_changed)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(_SYNC_DEBOUNCE_MS)
        self._timer.timeout.connect(self._emit_if_ready)

    def watch(self, path: Path | None) -> None:
        """Start watching path (and its parent directory), clearing any prior watch."""
        self.clear()
        if path is None:
            return
        self._target = path
        self._attach_paths()

    def clear(self) -> None:
        """Stop watching all paths and cancel pending sync events."""
        self._timer.stop()
        self._target = None
        existing_files = self._watcher.files()
        if existing_files:
            self._watcher.removePaths(existing_files)
        existing_dirs = self._watcher.directories()
        if existing_dirs:
            self._watcher.removePaths(existing_dirs)

    def _attach_paths(self) -> None:
        if self._target is None:
            return
        parent_str = str(self._target.parent)
        if self._target.parent.is_dir() and parent_str not in self._watcher.directories():
            self._watcher.addPath(parent_str)
        file_str = str(self._target)
        if self._target.is_file() and file_str not in self._watcher.files():
            self._watcher.addPath(file_str)

    def _schedule_emit(self, _changed: str) -> None:
        if self._target is not None:
            self._attach_paths()
            self._timer.start()

    def _on_directory_changed(self, _directory: str) -> None:
        if self._target is not None and self._target.is_file():
            self._attach_paths()
            self._timer.start()

    def _emit_if_ready(self) -> None:
        if self._target is not None and self._target.is_file():
            self._attach_paths()
            self.file_changed.emit(self._target)


class ContextSyncController(QObject):
    """Coordinates loading, template scaffolding, external editing, and Sync/auto-watch."""

    context_updated = pyqtSignal(object, str, arguments=())
    context_error = pyqtSignal(str, arguments=())
    sync_state_changed = pyqtSignal(str, bool, arguments=())
    notice_raised = pyqtSignal(str, arguments=())

    def __init__(
        self,
        context_service: ContextService,
        editor: EditorOpenerPort | None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)  # type: ignore[arg-type]  # PyQt6 6.12 stub types parent as Self
        self._service = context_service
        self._editor = editor
        self._context: ContextData | None = None
        self._tracked_path: Path | None = None
        self._is_template = False
        self._watcher = ContextFileWatcher(self)
        self._watcher.file_changed.connect(lambda _p: self.sync(from_watcher=True))

    @property
    def current_context(self) -> ContextData | None:
        return self._context

    def load_file(self, path: Path, *, announce_sync: bool = False) -> bool:
        """Load and validate path, keeping watcher active even if validation fails."""
        self._track(path, is_template=False)
        try:
            loaded = self._service.load_context(path)
        except AsrError as exc:
            self.context_error.emit(UiStrings.format_error(exc))
            return False

        self._context = loaded
        self._is_template = False
        count = (
            len(loaded.keyed_entries) if loaded.keyed_entries else len(loaded.positional_entries)
        )
        summary = UiStrings.context_loaded(path.name, count, loaded.mode.value)
        self.context_updated.emit(loaded, summary)
        self.sync_state_changed.emit(path.name, True)
        if announce_sync:
            self.notice_raised.emit(UiStrings.context_synced_toast(path.name))
        return True

    def sync(self, *, from_watcher: bool = False) -> bool:
        """Reload the tracked context file from disk without requiring re-drop."""
        if self._tracked_path is None:
            if not from_watcher:
                self.notice_raised.emit(UiStrings.context_nothing_to_sync())
            return False

        if from_watcher and self._is_template:
            try:
                candidate = self._service.load_context(self._tracked_path)
            except AsrError as exc:
                self.context_error.emit(UiStrings.format_error(exc))
                return False
            if is_blank_keyed_template(candidate):
                return False

        return self.load_file(self._tracked_path, announce_sync=not from_watcher)

    def open_tracked(self) -> None:
        """Open tracked JSON context or template file in the configured editor."""
        if self._tracked_path is not None and self._editor is not None:
            self._editor.open_file(self._tracked_path)

    def stop_watching(self) -> None:
        """Detach active file system watches cleanly prior to window teardown."""
        self._watcher.clear()

    def clear(self) -> None:
        """Detach active context and stop file system watching."""
        self._context = None
        self._tracked_path = None
        self._is_template = False
        self._watcher.clear()
        self.context_updated.emit(None, "")
        self.sync_state_changed.emit("", False)

    def generate_template(self, target_path: Path, files: Sequence[Path]) -> None:
        """Scaffold a keyed JSON template, open editor, and enable Sync/watch."""
        try:
            saved = self._service.generate_template(target_path, files)
        except AsrError as exc:
            self.context_error.emit(UiStrings.format_error(exc))
            return
        self._track(saved, is_template=True)
        editor_name = self._editor.open_file(saved) if self._editor is not None else None
        msg = (
            UiStrings.template_saved_and_opened_toast(saved.name, editor_name)
            if editor_name
            else UiStrings.template_saved_toast(str(saved))
        )
        self.notice_raised.emit(msg)

    def _track(self, path: Path, *, is_template: bool) -> None:
        self._tracked_path = path
        self._is_template = is_template
        self._watcher.watch(path)
        self.sync_state_changed.emit(path.name, self._context is not None)
