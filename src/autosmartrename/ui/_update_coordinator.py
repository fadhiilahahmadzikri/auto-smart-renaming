"""Off-thread GitHub Releases update coordinator owned by RenamePresenter."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, QTimer, pyqtSignal

from autosmartrename.core.models import ReleaseAssetInfo, UpdateCheckResult
from autosmartrename.ui._workers import UpdateCheckWorker, UpdateInstallWorker, start_tracked_worker
from autosmartrename.ui.strings import UiStrings

if TYPE_CHECKING:
    from autosmartrename.services.update_service import UpdateService


class UpdateCoordinator(QObject):
    """Coordinates non-blocking GitHub update checks and detached installer launches."""

    update_available = pyqtSignal(object, arguments=())
    check_completed = pyqtSignal(object, bool, arguments=())
    check_failed = pyqtSignal(str, bool, arguments=())
    installer_launched = pyqtSignal(str, arguments=())
    install_failed = pyqtSignal(str, arguments=())
    notice_raised = pyqtSignal(str, arguments=())

    def __init__(
        self,
        *,
        updater: UpdateService | None,
        app_version: str,
        thread_pool: QThreadPool | None,
        active_workers: set[QRunnable],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)  # type: ignore[arg-type]  # PyQt6 6.12 stub types parent as Self
        self._updater = updater
        self._app_version = app_version
        self._thread_pool = thread_pool
        self._active_workers = active_workers
        self._available_update: ReleaseAssetInfo | None = None
        self._install_in_progress = False

    @property
    def available_update(self) -> ReleaseAssetInfo | None:
        return self._available_update

    def schedule_startup_check(self, *, enabled: bool) -> None:
        """Schedule a non-blocking update check shortly after launch if enabled."""
        if self._updater is None or not enabled:
            return
        QTimer.singleShot(400, lambda: self.check_for_updates(manual=False))

    def check_for_updates(self, *, manual: bool = True) -> None:
        """Check GitHub Releases for a newer version in the background thread pool."""
        if self._updater is None:
            if manual:
                self.check_completed.emit(
                    UpdateCheckResult(
                        current_version=self._app_version,
                        is_update_available=False,
                        latest_release=None,
                    ),
                    True,
                )
            return

        worker = UpdateCheckWorker(self._updater, self._app_version, manual=manual)
        start_tracked_worker(
            self._thread_pool,
            self._active_workers,
            worker,
            (worker.signals.finished, self._on_check_done),
            (worker.signals.failed, self.check_failed.emit),
        )

    def download_and_install(self) -> None:
        """Download and verify the newest release installer, then launch it detached."""
        if self._updater is None or self._available_update is None or self._install_in_progress:
            return
        self._install_in_progress = True
        self.notice_raised.emit(UiStrings.downloading_update_toast(self._available_update.version))
        worker = UpdateInstallWorker(self._updater, self._available_update)
        start_tracked_worker(
            self._thread_pool,
            self._active_workers,
            worker,
            (worker.signals.launched, self._on_install_done),
            (worker.signals.failed, self._on_install_failed),
        )

    def _on_check_done(self, result: UpdateCheckResult, manual: bool) -> None:
        if result.is_update_available and result.latest_release is not None:
            self._available_update = result.latest_release
            self.update_available.emit(result.latest_release)
        self.check_completed.emit(result, manual)

    def _on_install_done(self, version: str) -> None:
        self._install_in_progress = False
        self.installer_launched.emit(version)

    def _on_install_failed(self, message: str) -> None:
        self._install_in_progress = False
        self.install_failed.emit(message)
