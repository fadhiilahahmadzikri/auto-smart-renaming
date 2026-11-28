"""Application update service orchestrating version checks and installer launch."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from autosmartrename.core.models import ReleaseAssetInfo, UpdateCheckResult
from autosmartrename.core.updates import is_newer_version

if TYPE_CHECKING:
    from pathlib import Path

    from autosmartrename.core.ports import UpdateClientPort


class UpdateService:
    """Checks remote releases, compares semantic versions, and installs verified updates."""

    def __init__(
        self,
        client: UpdateClientPort,
        updates_dir: Path,
        *,
        logger: logging.Logger | None = None,
    ) -> None:
        self._client = client
        self._updates_dir = updates_dir
        self._logger = logger or logging.getLogger(__name__)

    def check_for_updates(self, *, current_version: str) -> UpdateCheckResult:
        """Query latest remote release and report whether it is newer than current_version."""
        latest = self._client.fetch_latest_release()
        if latest is None:
            return UpdateCheckResult(
                current_version=current_version,
                is_update_available=False,
                latest_release=None,
            )

        available = is_newer_version(latest.version, current_version)
        return UpdateCheckResult(
            current_version=current_version,
            is_update_available=available,
            latest_release=latest,
        )

    def download_and_launch_installer(self, release: ReleaseAssetInfo) -> Path:
        """Download verified installer into updates_dir and spawn it detached."""
        self._logger.info("Downloading update %s from %s", release.version, release.installer_url)
        installer_path = self._client.download_and_verify_installer(release, self._updates_dir)
        self._logger.info("Launching verified installer %s", installer_path)
        self._client.launch_installer(installer_path)
        return installer_path
