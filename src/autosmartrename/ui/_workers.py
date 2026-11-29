"""Background QRunnable workers for non-blocking planning, applying, and update checks."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, QRunnable, pyqtSignal

from autosmartrename.errors import AsrError
from autosmartrename.ui.strings import UiStrings

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from PyQt6.QtCore import QThreadPool, pyqtBoundSignal

    from autosmartrename.core.models import (
        ContextData,
        ReleaseAssetInfo,
        RenameOptions,
        RenamePlan,
    )
    from autosmartrename.services.rename_service import RenameService
    from autosmartrename.services.update_service import UpdateService


class _PlanWorkerSignals(QObject):
    finished = pyqtSignal(int, object, arguments=())
    failed = pyqtSignal(int, str, arguments=())


@dataclass(frozen=True, slots=True)
class PlanRequest:
    """Snapshot of inputs submitted to a background PlanWorker."""

    generation: int
    files: tuple[Path, ...]
    options: RenameOptions
    context: ContextData | None
    manual_overrides: Mapping[Path, str] | None = None


class PlanWorker(QRunnable):
    """Compute dry-run rename plans off the UI thread."""

    def __init__(self, request: PlanRequest, rename_service: RenameService) -> None:
        super().__init__()
        self._request = request
        self._service = rename_service
        self._overrides = dict(request.manual_overrides) if request.manual_overrides else None
        self.signals = _PlanWorkerSignals()

    def run(self) -> None:
        try:
            computed = self._service.build_plan(
                self._request.files,
                self._request.options,
                self._request.context,
                manual_overrides=self._overrides,
            )
        except AsrError as exc:
            self.signals.failed.emit(self._request.generation, UiStrings.format_error(exc))
            return
        self.signals.finished.emit(self._request.generation, computed)


class _ApplyWorkerSignals(QObject):
    progress = pyqtSignal(int, int, arguments=())
    succeeded = pyqtSignal(object, arguments=())
    failed = pyqtSignal(str, arguments=())


class ApplyWorker(QRunnable):
    """Execute file renames off the UI thread with throttled progress signals."""

    def __init__(
        self,
        rename_plan: RenamePlan,
        rename_service: RenameService,
        progress_throttle_ms: int,
    ) -> None:
        super().__init__()
        self._plan = rename_plan
        self._service = rename_service
        self._throttle_s = progress_throttle_ms / 1000.0
        self._last_emit = 0.0
        self.signals = _ApplyWorkerSignals()

    def run(self) -> None:
        def on_progress(done: int, total: int) -> None:
            now = time.monotonic()
            if done == total or (now - self._last_emit) >= self._throttle_s:
                self._last_emit = now
                self.signals.progress.emit(done, total)

        try:
            result = self._service.apply_plan(self._plan, progress_callback=on_progress)
        except AsrError as exc:
            self.signals.failed.emit(UiStrings.format_error(exc))
            return
        self.signals.succeeded.emit(result)


class _UpdateCheckSignals(QObject):
    finished = pyqtSignal(object, bool, arguments=())
    failed = pyqtSignal(str, bool, arguments=())


class UpdateCheckWorker(QRunnable):
    """Run remote version comparison without blocking the Qt event loop."""

    def __init__(
        self,
        service: UpdateService,
        current_version: str,
        *,
        manual: bool,
    ) -> None:
        super().__init__()
        self._service = service
        self._current_version = current_version
        self._manual = manual
        self.signals = _UpdateCheckSignals()

    def run(self) -> None:
        try:
            result = self._service.check_for_updates(current_version=self._current_version)
        except AsrError as exc:
            self.signals.failed.emit(UiStrings.format_error(exc), self._manual)
            return
        self.signals.finished.emit(result, self._manual)


class _UpdateInstallSignals(QObject):
    launched = pyqtSignal(str, arguments=())
    failed = pyqtSignal(str, arguments=())


class UpdateInstallWorker(QRunnable):
    """Download, verify SHA-256 checksum, and launch the downloaded installer detached."""

    def __init__(self, service: UpdateService, release: ReleaseAssetInfo) -> None:
        super().__init__()
        self._service = service
        self._release = release
        self.signals = _UpdateInstallSignals()

    def run(self) -> None:
        try:
            self._service.download_and_launch_installer(self._release)
        except AsrError as exc:
            self.signals.failed.emit(UiStrings.format_error(exc))
            return
        self.signals.launched.emit(self._release.version)


def start_tracked_worker(
    pool: QThreadPool | None,
    active_workers: set[QRunnable],
    worker: QRunnable,
    on_success: tuple[pyqtBoundSignal, Callable[..., None]],
    on_error: tuple[pyqtBoundSignal, Callable[..., None]] | None = None,
) -> None:
    """Register QRunnable lifecycle callbacks and submit worker once to the Qt thread pool."""
    active_workers.add(worker)
    success_sig, success_fn = on_success

    def _handle_success(*args: object) -> None:
        active_workers.discard(worker)
        success_fn(*args)

    success_sig.connect(_handle_success)

    if on_error is not None:
        error_sig, error_fn = on_error

        def _handle_error(*args: object) -> None:
            active_workers.discard(worker)
            error_fn(*args)

        error_sig.connect(_handle_error)

    if pool is not None:
        pool.start(worker)
