"""Presentation view-model coordinating debounced planning, off-thread execution, and undo."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, QTimer, pyqtSignal

from autosmartrename.core.models import (
    ApplyResult,
    AppPolicy,
    ContextData,
    ReleaseAssetInfo,
    RenameOptions,
    RenamePlan,
)
from autosmartrename.errors import AsrError, ErrorCode, PlanError
from autosmartrename.ui._context_watcher import ContextSyncController
from autosmartrename.ui._update_coordinator import UpdateCoordinator
from autosmartrename.ui._workers import ApplyWorker, PlanRequest, PlanWorker, start_tracked_worker
from autosmartrename.ui.strings import UiStrings

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from PyQt6.QtCore import pyqtBoundSignal

    from autosmartrename.core.ports import EditorOpenerPort, SettingsPort, UrlOpenerPort
    from autosmartrename.services.context_service import ContextService
    from autosmartrename.services.rename_service import RenameService
    from autosmartrename.services.undo_service import UndoService
    from autosmartrename.services.update_service import UpdateService


@dataclass(frozen=True, slots=True)
class PresenterServices:
    """Bundled application services injected into RenamePresenter."""

    rename: RenameService
    undo: UndoService
    context: ContextService
    settings: SettingsPort
    editor: EditorOpenerPort | None = None
    updater: UpdateService | None = None
    url_opener: UrlOpenerPort | None = None
    repo_url: str = ""
    app_version: str = "0.0.0"


class RenamePresenter(QObject):
    """State holder bridging PyQt6 widgets to application services."""

    files_changed = pyqtSignal(int, arguments=())
    plan_ready = pyqtSignal(object, arguments=())
    context_updated = pyqtSignal(object, str, arguments=())
    context_error = pyqtSignal(str, arguments=())
    context_sync_state_changed = pyqtSignal(str, bool, arguments=())
    manual_edits_changed = pyqtSignal(int, arguments=())
    apply_progress = pyqtSignal(int, int, arguments=())
    apply_finished = pyqtSignal(object, arguments=())
    undo_finished = pyqtSignal(object, arguments=())
    operation_failed = pyqtSignal(str, arguments=())
    presets_changed = pyqtSignal(list, arguments=())
    undo_availability_changed = pyqtSignal(bool, arguments=())
    busy_changed = pyqtSignal(bool, arguments=())
    notice_raised = pyqtSignal(str, arguments=())
    update_available = pyqtSignal(object, arguments=())
    update_check_completed = pyqtSignal(object, bool, arguments=())
    update_check_failed = pyqtSignal(str, bool, arguments=())
    installer_launched = pyqtSignal(str, arguments=())

    def __init__(
        self,
        *,
        policy: AppPolicy,
        services: PresenterServices,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)  # type: ignore[arg-type]  # PyQt6 6.12 stub types parent as Self
        self._policy = policy
        self._rename_service = services.rename
        self._undo_service = services.undo
        self._context_service = services.context
        self._settings = services.settings
        self._editor = services.editor
        self._url_opener = services.url_opener
        self._repo_url = services.repo_url
        self._app_version = services.app_version

        self._files: list[Path] = []
        self._options: RenameOptions = policy.naming
        self._manual_overrides: dict[Path, str] = {}
        self._current_plan: RenamePlan = RenamePlan(items=())
        self._presets: dict[str, RenameOptions] = dict(policy.presets)
        self._generation = 0
        self._busy = False
        self._thread_pool: QThreadPool | None = QThreadPool.globalInstance()
        self._active_workers: set[QRunnable] = set()

        self._updates = UpdateCoordinator(
            updater=services.updater,
            app_version=services.app_version,
            thread_pool=self._thread_pool,
            active_workers=self._active_workers,
            parent=self,
        )
        self._updates.update_available.connect(self.update_available)
        self._updates.check_completed.connect(self.update_check_completed)
        self._updates.check_failed.connect(self.update_check_failed)
        self._updates.installer_launched.connect(self.installer_launched)
        self._updates.install_failed.connect(self.operation_failed)
        self._updates.notice_raised.connect(self.notice_raised)

        self._context_sync = ContextSyncController(
            services.context,
            services.editor,
            parent=self,
        )
        self._context_sync.context_updated.connect(self._on_sync_context_updated)
        self._context_sync.context_error.connect(self.context_error)
        self._context_sync.sync_state_changed.connect(self.context_sync_state_changed)
        self._context_sync.notice_raised.connect(self.notice_raised)

        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(policy.performance.preview_debounce_ms)
        self._debounce_timer.timeout.connect(self._execute_plan_now)

    @property
    def current_options(self) -> RenameOptions:
        return self._options

    @property
    def current_plan(self) -> RenamePlan:
        return self._current_plan

    @property
    def files(self) -> tuple[Path, ...]:
        return tuple(self._files)

    @property
    def app_version(self) -> str:
        return self._app_version

    @property
    def check_updates_on_startup(self) -> bool:
        return self._policy.ui.check_updates_on_startup

    @property
    def available_update(self) -> ReleaseAssetInfo | None:
        return self._updates.available_update

    def open_repository(self) -> None:
        """Open the project GitHub repository in the default browser."""
        if self._url_opener is None or not self._repo_url:
            return
        self._url_opener.open_url(self._repo_url)

    def set_check_updates_on_startup(self, enabled: bool) -> None:
        """Update startup update check preference and persist to settings TOML."""
        updated_ui = dataclasses.replace(self._policy.ui, check_updates_on_startup=enabled)
        self._policy = dataclasses.replace(self._policy, ui=updated_ui)
        try:
            self._settings.save_ui_options(updated_ui)
        except AsrError as exc:
            self.notice_raised.emit(UiStrings.format_error(exc))

    def schedule_startup_update_check(self) -> None:
        """Run a non-blocking update check shortly after window creation if enabled."""
        self._updates.schedule_startup_check(enabled=self._policy.ui.check_updates_on_startup)

    def check_for_updates(self, *, manual: bool = True) -> None:
        """Check GitHub Releases for a newer version in the background thread pool."""
        self._updates.check_for_updates(manual=manual)

    def download_and_install_update(self) -> None:
        """Download and verify the newest release installer, then launch it detached."""
        self._updates.download_and_install()

    def initialize(self, initial_files: Sequence[Path], context_path: Path | None = None) -> None:
        """Load initial selection, optional context file, presets, and undo state."""
        self.presets_changed.emit(sorted(self._presets))
        self.undo_availability_changed.emit(self._undo_service.has_undoable_batch())
        if context_path is not None:
            self.load_context_file(context_path)
        self.set_files(initial_files)

    def set_files(self, paths: Sequence[Path]) -> None:
        """Replace selected files, skipping directories and deduplicating."""
        self._files.clear()
        self._append_unique_files(paths)

    def add_files(self, paths: Sequence[Path]) -> None:
        """Append unique regular files to the current batch."""
        self._append_unique_files(paths)

    def clear_files(self) -> None:
        """Remove all files from the selection."""
        self._files.clear()
        if self._manual_overrides:
            self._manual_overrides.clear()
            self.manual_edits_changed.emit(0)
        self.files_changed.emit(0)
        self._generation += 1
        self._current_plan = RenamePlan(items=())
        self.plan_ready.emit(self._current_plan)

    def set_manual_override(self, source: Path, new_name: str) -> None:
        """Apply or clear a per-file inline rename override and refresh dry-run preview."""
        if not new_name.strip():
            self._manual_overrides.pop(source, None)
        else:
            self._manual_overrides[source] = new_name
        self.manual_edits_changed.emit(len(self._manual_overrides))
        self._execute_plan_now()

    def clear_all_manual_overrides(self) -> None:
        """Revert all inline table overrides back to computed rules and JSON context."""
        if not self._manual_overrides:
            return
        self._manual_overrides.clear()
        self.manual_edits_changed.emit(0)
        self._execute_plan_now()

    def _append_unique_files(self, paths: Sequence[Path]) -> None:
        existing_keys = {(p.parent, p.name.casefold()) for p in self._files}
        skipped_dir = False
        for path in paths:
            if path.is_dir():
                skipped_dir = True
                continue
            key = (path.parent, path.name.casefold())
            if key not in existing_keys:
                existing_keys.add(key)
                self._files.append(path)
        if skipped_dir:
            self.notice_raised.emit(UiStrings.folders_skipped_warning())
        self.files_changed.emit(len(self._files))
        self._execute_plan_now()

    def update_options(self, options: RenameOptions, *, immediate: bool = False) -> None:
        """Update active rename options and schedule or run dry-run preview."""
        self._options = options
        if immediate or self._policy.performance.preview_debounce_ms <= 0:
            self._debounce_timer.stop()
            self._execute_plan_now()
        else:
            self._debounce_timer.start()

    def load_context_file(self, path: Path, *, announce_sync: bool = False) -> None:
        """Load and validate a JSON context file, reporting inline errors on failure."""
        self._context_sync.load_file(path, announce_sync=announce_sync)

    def sync_context(self, *, from_watcher: bool = False) -> None:
        """Reload the tracked JSON context file from disk without re-dropping it."""
        self._context_sync.sync(from_watcher=from_watcher)

    def open_tracked_context(self) -> None:
        """Open the tracked JSON context or template file in the configured external editor."""
        self._context_sync.open_tracked()

    def clear_context(self) -> None:
        """Remove the active JSON context."""
        self._context_sync.clear()

    def generate_context_template(self, target_path: Path) -> None:
        """Write a keyed JSON context template and open it in the user's editor."""
        ordered_paths = [item.source for item in self._current_plan.items] or list(self._files)
        self._context_sync.generate_template(target_path, ordered_paths)

    def shutdown(self) -> None:
        """Release active background file watches when closing cleanly."""
        self._context_sync.stop_watching()

    def _on_sync_context_updated(self, context: ContextData | None, summary: str) -> None:
        self.context_updated.emit(context, summary)
        self._execute_plan_now()

    def select_preset(self, name: str) -> RenameOptions | None:
        """Activate a named preset if found."""
        preset = self._presets.get(name)
        if preset is None:
            return None
        self.update_options(preset, immediate=True)
        return preset

    def save_preset(self, name: str) -> None:
        """Save current naming options under the given preset name."""
        clean = name.strip()
        if not clean:
            return
        try:
            self._settings.save_preset(clean, self._options)
        except AsrError as exc:
            self.operation_failed.emit(UiStrings.format_error(exc))
            return
        self._presets[clean] = self._options
        self.presets_changed.emit(sorted(self._presets))

    def delete_preset(self, name: str) -> None:
        """Delete a named preset."""
        if name not in self._presets:
            return
        try:
            self._settings.delete_preset(name)
        except AsrError as exc:
            self.operation_failed.emit(UiStrings.format_error(exc))
            return
        del self._presets[name]
        self.presets_changed.emit(sorted(self._presets))

    def apply_current_plan(self) -> None:
        """Execute the current plan asynchronously when large or synchronously when small."""
        if self._busy:
            return
        self._debounce_timer.stop()
        if not self._current_plan.is_applicable:
            self.operation_failed.emit(
                UiStrings.format_error(PlanError(ErrorCode.PLAN_NOT_APPLICABLE))
            )
            return

        if self._policy.ui.remember_last_rules:
            try:
                self._settings.save_naming_options(self._options)
            except AsrError as exc:
                self.notice_raised.emit(UiStrings.format_error(exc))

        if len(self._current_plan.actionable_items) >= self._policy.performance.async_threshold:
            self._run_apply_async(self._current_plan)
            return

        try:
            result = self._rename_service.apply_plan(self._current_plan)
        except AsrError as exc:
            self.operation_failed.emit(UiStrings.format_error(exc))
            self.undo_availability_changed.emit(self._undo_service.has_undoable_batch())
            return
        self._on_apply_succeeded(result)

    def undo_last(self) -> None:
        """Undo the most recent completed rename batch."""
        if self._busy:
            return
        try:
            result = self._undo_service.undo_last()
        except AsrError as exc:
            self.operation_failed.emit(UiStrings.format_error(exc))
            self.undo_availability_changed.emit(self._undo_service.has_undoable_batch())
            return

        mapping = {pair.old_path.parts: pair.new_path for pair in result.restored_pairs}
        self._files = [mapping.get(path.parts, path) for path in self._files]
        self._prune_manual_overrides([pair.old_path for pair in result.restored_pairs])
        self.undo_availability_changed.emit(self._undo_service.has_undoable_batch())
        self.undo_finished.emit(result)
        self._execute_plan_now()

    def _execute_plan_now(self) -> None:
        self._generation += 1
        generation = self._generation
        if not self._files:
            self._current_plan = RenamePlan(items=())
            self.plan_ready.emit(self._current_plan)
            return

        snapshot = tuple(self._files)
        active_context = self._context_sync.current_context
        overrides = dict(self._manual_overrides) if self._manual_overrides else None
        if len(snapshot) < self._policy.performance.async_threshold:
            try:
                computed = self._rename_service.build_plan(
                    snapshot,
                    self._options,
                    active_context,
                    manual_overrides=overrides,
                )
            except AsrError as exc:
                self.operation_failed.emit(UiStrings.format_error(exc))
                return
            self._accept_plan(generation, computed)
            return

        worker = PlanWorker(
            PlanRequest(
                generation=generation,
                files=snapshot,
                options=self._options,
                context=active_context,
                manual_overrides=overrides,
            ),
            self._rename_service,
        )
        self._launch(
            worker,
            worker.signals.finished,
            self._accept_plan,
            worker.signals.failed,
            self._on_plan_failed,
        )

    def _accept_plan(self, generation: int, computed: RenamePlan) -> None:
        if generation != self._generation:
            return
        self._current_plan = computed
        self.plan_ready.emit(computed)

    def _on_plan_failed(self, generation: int, message: str) -> None:
        if generation != self._generation:
            return
        self.operation_failed.emit(message)

    def _run_apply_async(self, rename_plan: RenamePlan) -> None:
        self._busy = True
        self.busy_changed.emit(True)
        worker = ApplyWorker(
            rename_plan,
            self._rename_service,
            self._policy.performance.progress_throttle_ms,
        )
        self._launch(
            worker,
            worker.signals.succeeded,
            self._on_async_apply_done,
            worker.signals.failed,
            self._on_async_apply_failed,
        )
        worker.signals.progress.connect(self.apply_progress)

    def _launch(
        self,
        worker: QRunnable,
        ok_signal: pyqtBoundSignal,
        ok_handler: Callable[..., None],
        err_signal: pyqtBoundSignal,
        err_handler: Callable[..., None],
    ) -> None:
        start_tracked_worker(
            self._thread_pool,
            self._active_workers,
            worker,
            (ok_signal, ok_handler),
            (err_signal, err_handler),
        )

    def _on_async_apply_done(self, result: ApplyResult) -> None:
        self._busy = False
        self.busy_changed.emit(False)
        self._on_apply_succeeded(result)

    def _on_async_apply_failed(self, message: str) -> None:
        self._busy = False
        self.busy_changed.emit(False)
        self.operation_failed.emit(message)
        self.undo_availability_changed.emit(self._undo_service.has_undoable_batch())

    def _on_apply_succeeded(self, result: ApplyResult) -> None:
        if result.applied_pairs:
            mapping = {pair.old_path.parts: pair.new_path for pair in result.applied_pairs}
            self._files = [mapping.get(path.parts, path) for path in self._files]
            self._prune_manual_overrides([pair.old_path for pair in result.applied_pairs])
        self.undo_availability_changed.emit(self._undo_service.has_undoable_batch())
        self.apply_finished.emit(result)
        self._execute_plan_now()

    def _prune_manual_overrides(self, paths: Sequence[Path]) -> None:
        removed = False
        for old_path in paths:
            if self._manual_overrides.pop(old_path, None) is not None:
                removed = True
        if removed:
            self.manual_edits_changed.emit(len(self._manual_overrides))
