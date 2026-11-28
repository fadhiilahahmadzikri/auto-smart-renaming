"""GitHub Releases adapter for update discovery, SHA-256 verification, and launch."""

from __future__ import annotations

import hashlib
import json
import logging
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast
from urllib.parse import urlparse

from autosmartrename.config.constants import (
    GITHUB_ALLOWED_HOST_SUFFIXES,
    GITHUB_ALLOWED_HOSTS,
    GITHUB_LATEST_RELEASE_API_URL,
    INSTALLER_ASSET_EXTENSION,
    INSTALLER_ASSET_PREFIX,
    INSTALLER_CHECKSUM_EXTENSION,
    UPDATE_API_TIMEOUT_SECONDS,
    UPDATE_DOWNLOAD_TIMEOUT_SECONDS,
    UPDATE_USER_AGENT,
)
from autosmartrename.core.updates import AssetNamingSpec, parse_sha256_file, select_release_assets
from autosmartrename.errors import ErrorCode, UpdateError

if TYPE_CHECKING:
    from http.client import HTTPResponse

    from autosmartrename.core.models import ReleaseAssetInfo

_HTTP_NOT_FOUND = 404
_DOWNLOAD_CHUNK_BYTES = 64 * 1024
_MAX_CHECKSUM_BYTES = 16 * 1024
_ASSET_SPEC = AssetNamingSpec(
    installer_prefix=INSTALLER_ASSET_PREFIX,
    installer_extension=INSTALLER_ASSET_EXTENSION,
    checksum_extension=INSTALLER_CHECKSUM_EXTENSION,
)


@dataclass(frozen=True, slots=True)
class GitHubUpdaterConfig:
    """Configuration controlling HTTPS endpoint allowlists and timeouts."""

    api_url: str = GITHUB_LATEST_RELEASE_API_URL
    allowed_hosts: frozenset[str] = GITHUB_ALLOWED_HOSTS
    allowed_host_suffixes: tuple[str, ...] = GITHUB_ALLOWED_HOST_SUFFIXES
    api_timeout_seconds: int = UPDATE_API_TIMEOUT_SECONDS
    download_timeout_seconds: int = UPDATE_DOWNLOAD_TIMEOUT_SECONDS
    user_agent: str = UPDATE_USER_AGENT


class GitHubReleaseAdapter:
    """Queries GitHub Releases over HTTPS, verifies SHA-256 digests, and starts installers."""

    def __init__(
        self,
        *,
        config: GitHubUpdaterConfig | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._config = config or GitHubUpdaterConfig()
        self._logger = logger or logging.getLogger(__name__)

    def fetch_latest_release(self) -> ReleaseAssetInfo | None:
        """Fetch latest published GitHub release metadata, or None when none exists yet."""
        try:
            payload = self._get_json(self._config.api_url)
        except urllib.error.HTTPError as exc:
            if exc.code == _HTTP_NOT_FOUND:
                return None
            raise UpdateError(
                ErrorCode.UPDATE_CHECK_FAILED,
                f"GitHub Releases returned HTTP {exc.code}.",
                details={"status": exc.code},
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            raise UpdateError(
                ErrorCode.UPDATE_CHECK_FAILED,
                f"Could not check GitHub Releases: {exc}",
            ) from exc

        return self._parse_release_payload(payload)

    def download_and_verify_installer(self, release: ReleaseAssetInfo, dest_dir: Path) -> Path:
        """Download installer and .sha256 sidecar over HTTPS, verify hash, and save atomically."""
        safe_name = Path(release.installer_name).name
        if safe_name != release.installer_name or not safe_name.lower().endswith(
            INSTALLER_ASSET_EXTENSION
        ):
            raise UpdateError(
                ErrorCode.UPDATE_INSTALL_FAILED,
                "Invalid installer filename in release metadata.",
            )

        dest_dir.mkdir(parents=True, exist_ok=True)
        expected_digest = self._fetch_expected_sha256(release.checksum_url, safe_name)
        target_path = dest_dir / safe_name
        part_path = dest_dir / f"{safe_name}.part"

        try:
            actual_digest = self._stream_to_part(release.installer_url, part_path)
            if actual_digest != expected_digest:
                part_path.unlink(missing_ok=True)
                raise UpdateError(
                    ErrorCode.UPDATE_INSTALL_FAILED,
                    "Downloaded installer failed SHA-256 verification.",
                )
            part_path.replace(target_path)
        except UpdateError:
            part_path.unlink(missing_ok=True)
            raise
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            part_path.unlink(missing_ok=True)
            raise UpdateError(
                ErrorCode.UPDATE_INSTALL_FAILED,
                f"Failed to download update installer: {exc}",
            ) from exc

        return target_path

    def launch_installer(self, installer_path: Path) -> None:
        """Start the downloaded Windows installer detached so this app can close."""
        if not installer_path.is_file():
            raise UpdateError(
                ErrorCode.UPDATE_INSTALL_FAILED,
                f"Installer file missing: {installer_path}",
            )

        creation_flags = 0
        if sys.platform == "win32":
            creation_flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP

        try:
            subprocess.Popen(
                [str(installer_path)],
                cwd=str(installer_path.parent),
                close_fds=True,
                creationflags=creation_flags,
            )
        except OSError as exc:
            raise UpdateError(
                ErrorCode.UPDATE_INSTALL_FAILED,
                f"Failed to launch installer: {exc}",
            ) from exc

    def _validate_https_url(self, url: str) -> None:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        is_allowed_host = host in self._config.allowed_hosts or host.endswith(
            self._config.allowed_host_suffixes
        )
        if parsed.scheme.lower() != "https" or not is_allowed_host:
            raise UpdateError(
                ErrorCode.UPDATE_CHECK_FAILED,
                f"Untrusted update URL rejected: {url}",
            )

    def _open_verified(self, url: str, *, accept: str, timeout: int) -> HTTPResponse:
        self._validate_https_url(url)
        request = urllib.request.Request(
            url,
            headers={
                "Accept": accept,
                "User-Agent": self._config.user_agent,
            },
        )
        response = cast("HTTPResponse", urllib.request.urlopen(request, timeout=timeout))
        final_url = str(response.geturl())
        try:
            self._validate_https_url(final_url)
        except UpdateError:
            response.close()
            raise
        return response

    def _get_json(self, url: str) -> dict[str, object]:
        with self._open_verified(
            url,
            accept="application/vnd.github+json",
            timeout=self._config.api_timeout_seconds,
        ) as response:
            raw = response.read().decode("utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("GitHub release payload must be a JSON object.")
        return cast("dict[str, object]", data)

    def _fetch_expected_sha256(self, checksum_url: str, installer_name: str) -> str:
        try:
            with self._open_verified(
                checksum_url,
                accept="text/plain",
                timeout=self._config.api_timeout_seconds,
            ) as response:
                raw = response.read(_MAX_CHECKSUM_BYTES).decode("utf-8")
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            raise UpdateError(
                ErrorCode.UPDATE_INSTALL_FAILED,
                f"Failed to download SHA-256 checksum: {exc}",
            ) from exc

        digest = parse_sha256_file(raw, expected_filename=installer_name)
        if digest is None:
            raise UpdateError(
                ErrorCode.UPDATE_INSTALL_FAILED,
                "Release checksum file does not contain a valid SHA-256 digest.",
            )
        return digest

    def _stream_to_part(self, installer_url: str, part_path: Path) -> str:
        hasher = hashlib.sha256()
        with (
            self._open_verified(
                installer_url,
                accept="application/octet-stream",
                timeout=self._config.download_timeout_seconds,
            ) as response,
            part_path.open("wb") as handle,
        ):
            while True:
                chunk = response.read(_DOWNLOAD_CHUNK_BYTES)
                if not chunk:
                    break
                handle.write(chunk)
                hasher.update(chunk)
        return hasher.hexdigest().lower()

    @staticmethod
    def _parse_release_payload(payload: dict[str, object]) -> ReleaseAssetInfo | None:
        if payload.get("draft") or payload.get("prerelease"):
            return None

        tag_name = str(payload.get("tag_name") or "").strip()
        html_url = str(payload.get("html_url") or "").strip()
        notes = str(payload.get("body") or "")
        raw_assets = payload.get("assets")
        if not tag_name or not html_url or not isinstance(raw_assets, list):
            return None

        pairs: list[tuple[str, str]] = []
        for entry in raw_assets:
            if not isinstance(entry, dict):
                continue
            name = entry.get("name")
            download_url = entry.get("browser_download_url")
            if isinstance(name, str) and isinstance(download_url, str):
                pairs.append((name, download_url))

        return select_release_assets(
            tag_name=tag_name,
            release_url=html_url,
            notes=notes,
            assets=pairs,
            spec=_ASSET_SPEC,
        )
