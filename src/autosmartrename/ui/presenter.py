"""Presentation view-model coordinating debounced planning, off-thread execution, and undo."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, QTimer, pyqtBoundSignal, pyqtSignal

from autosmartrename.core.models import (
    ApplyResult,
    AppPolicy,
    ContextData,
    ReleaseAssetInfo,
    RenameOptions,
    RenamePlan,
    UpdateCheckResult,
)
from autosmartrename.errors import AsrError, ErrorCode, PlanError
from autosmartrename.ui._workers import (
    ApplyWorker,
    PlanWorker,
    UpdateCheckWorker,
    UpdateInstallWorker,
)
from autosmartrename.ui.strings import UiStrings

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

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
        self._updater = services.updater
        self._url_opener = services.url_opener
        self._repo_url = services.repo_url
        self._app_version = services.app_version
        self._available_update: ReleaseAssetInfo | None = None
        self._update_install_in_progress = False

        self._files: list[Path] = []
        self._options: RenameOptions = policy.naming
        self._context: ContextData | None = None
        self._current_plan: RenamePlan = RenamePlan(items=())
        self._presets: dict[str, RenameOptions] = dict(policy.presets)
        self._generation = 0
        self._busy = False
        self._thread_pool: QThreadPool | None = QThreadPool.globalInstance()
        self._active_workers: set[QRunnable] = set()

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
        return self._available_update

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
        if self._updater is None or not self._policy.ui.check_updates_on_startup:
            return
        QTimer.singleShot(400, lambda: self.check_for_updates(manual=False))

    def check_for_updates(self, *, manual: bool = True) -> None:
        """Check GitHub Releases for a newer version in the background thread pool."""
        if self._updater is None:
            if manual:
                self.update_check_completed.emit(
                    UpdateCheckResult(
                        current_version=self._app_version,
                        is_update_available=False,
                        latest_release=None,
                    ),
                    True,
                )
            return

        worker = UpdateCheckWorker(self._updater, self._app_version, manual=manual)
        self._track_worker(worker, worker.signals.finished, self._on_update_check_done)
        self._track_worker(worker, worker.signals.failed, self._on_update_check_error)
        if self._thread_pool is not None:
            self._thread_pool.start(worker)

    def download_and_install_update(self) -> None:
        """Download and verify the newest release installer, then launch it detached."""
        if self._updater is None or self._available_update is None:
            return
        if self._update_install_in_progress:
            return
        self._update_install_in_progress = True
        self.notice_raised.emit(UiStrings.downloading_update_toast(self._available_update.version))
        worker = UpdateInstallWorker(self._updater, self._available_update)
        self._track_worker(worker, worker.signals.launched, self._on_update_installer_launched)
        self._track_worker(worker, worker.signals.failed, self._on_update_install_failed)
        if self._thread_pool is not None:
            self._thread_pool.start(worker)

    def _on_update_check_done(self, result: UpdateCheckResult, manual: bool) -> None:
        if result.is_update_available and result.latest_release is not None:
            self._available_update = result.latest_release
            self.update_available.emit(result.latest_release)
        self.update_check_completed.emit(result, manual)

    def _on_update_check_error(self, message: str, manual: bool) -> None:
        self.update_check_failed.emit(message, manual)

    def _on_update_installer_launched(self, version: str) -> None:
        self._update_install_in_progress = False
        self.installer_launched.emit(version)

    def _on_update_install_failed(self, message: str) -> None:
        self._update_install_in_progress = False
        self.operation_failed.emit(message)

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
        self.files_changed.emit(0)
        self._generation += 1
        self._current_plan = RenamePlan(items=())
        self.plan_ready.emit(self._current_plan)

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

    def load_context_file(self, path: Path) -> None:
        """Load and validate a JSON context file, reporting inline errors on failure."""
        try:
            loaded = self._context_service.load_context(path)
        except AsrError as exc:
            self.context_error.emit(UiStrings.format_error(exc))
            return

        self._context = loaded
        count = (
            len(loaded.keyed_entries) if loaded.keyed_entries else len(loaded.positional_entries)
        )
        summary = UiStrings.context_loaded(path.name, count, loaded.mode.value)
        self.context_updated.emit(loaded, summary)
        self._execute_plan_now()

    def clear_context(self) -> None:
        """Remove the active JSON context."""
        self._context = None
        self.context_updated.emit(None, "")
        self._execute_plan_now()

    def generate_context_template(self, target_path: Path) -> None:
        """Write a keyed JSON context template and open it in the user's editor."""
        ordered_paths = [item.source for item in self._current_plan.items] or list(self._files)
        try:
            saved = self._context_service.generate_template(target_path, ordered_paths)
        except AsrError as exc:
            self.context_error.emit(UiStrings.format_error(exc))
            return
        editor_name = self._editor.open_file(saved) if self._editor is not None else None
        msg = (
            UiStrings.template_saved_and_opened_toast(saved.name, editor_name)
            if editor_name
            else UiStrings.template_saved_toast(str(saved))
        )
        self.notice_raised.emit(msg)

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
        if len(snapshot) < self._policy.performance.async_threshold:
            try:
                computed = self._rename_service.build_plan(snapshot, self._options, self._context)
            except AsrError as exc:
                self.operation_failed.emit(UiStrings.format_error(exc))
                return
            self._accept_plan(generation, computed)
            return

        worker = PlanWorker(
            generation,
            snapshot,
            self._options,
            self._context,
            self._rename_service,
        )
        self._track_worker(worker, worker.signals.finished, self._accept_plan)
        worker.signals.failed.connect(self._on_plan_failed)
        if self._thread_pool is not None:
            self._thread_pool.start(worker)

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
        self._track_worker(worker, worker.signals.succeeded, self._on_async_apply_done)
        worker.signals.progress.connect(self.apply_progress)
        worker.signals.failed.connect(self._on_async_apply_failed)
        if self._thread_pool is not None:
            self._thread_pool.start(worker)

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
        self.undo_availability_changed.emit(self._undo_service.has_undoable_batch())
        self.apply_finished.emit(result)
        self._execute_plan_now()

    def _track_worker(
        self,
        worker: QRunnable,
        signal: pyqtBoundSignal,
        handler: Callable[..., None],
    ) -> None:
        self._active_workers.add(worker)

        def _wrapped(*args: object) -> None:
            self._active_workers.discard(worker)
            handler(*args)

        signal.connect(_wrapped)
