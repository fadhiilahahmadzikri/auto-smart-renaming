"""Background QRunnable workers for non-blocking planning, applying, and update checks."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, QRunnable, pyqtSignal

from autosmartrename.errors import AsrError
from autosmartrename.ui.strings import UiStrings

if TYPE_CHECKING:
    from pathlib import Path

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


class PlanWorker(QRunnable):
    """Compute dry-run rename plans off the UI thread."""

    def __init__(
        self,
        generation: int,
        files: tuple[Path, ...],
        options: RenameOptions,
        context: ContextData | None,
        rename_service: RenameService,
    ) -> None:
        super().__init__()
        self._generation = generation
        self._files = files
        self._options = options
        self._context = context
        self._service = rename_service
        self.signals = _PlanWorkerSignals()

    def run(self) -> None:
        try:
            computed = self._service.build_plan(self._files, self._options, self._context)
        except AsrError as exc:
            self.signals.failed.emit(self._generation, UiStrings.format_error(exc))
            return
        self.signals.finished.emit(self._generation, computed)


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
