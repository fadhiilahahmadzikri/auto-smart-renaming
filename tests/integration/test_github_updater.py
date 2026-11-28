"""Integration tests for GitHubReleaseAdapter, UpdateService, and WindowsUrlOpener."""

from __future__ import annotations

import hashlib
import io
import json
import urllib.error
import urllib.request
from typing import TYPE_CHECKING, NoReturn

import pytest

from autosmartrename.adapters.github_updater import GitHubReleaseAdapter, GitHubUpdaterConfig
from autosmartrename.adapters.windows.url_opener import WindowsUrlOpener
from autosmartrename.core.models import ReleaseAssetInfo
from autosmartrename.errors import ErrorCode, UpdateError
from autosmartrename.services.update_service import UpdateService

if TYPE_CHECKING:
    from pathlib import Path


class _FakeHttpResponse:
    def __init__(self, body: bytes, final_url: str) -> None:
        self._buf = io.BytesIO(body)
        self._final_url = final_url

    def read(self, size: int = -1) -> bytes:
        return self._buf.read(size)

    def geturl(self) -> str:
        return self._final_url

    def close(self) -> None:
        self._buf.close()

    def __enter__(self) -> _FakeHttpResponse:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def test_github_adapter_fetches_verifies_and_launches(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    installer_bytes = b"MZ-fake-setup-binary-v0.2.0"
    digest = hashlib.sha256(installer_bytes).hexdigest()

    release_json = {
        "tag_name": "v0.2.0",
        "html_url": "https://github.com/fadhiilahahmadzikri/auto-smart-renaming/releases/tag/v0.2.0",
        "body": "Changelog",
        "draft": False,
        "prerelease": False,
        "assets": [
            {
                "name": "AutoSmartRenaming-Setup-0.2.0.exe",
                "browser_download_url": "https://github.com/fadhiilahahmadzikri/auto-smart-renaming/releases/download/v0.2.0/AutoSmartRenaming-Setup-0.2.0.exe",
            },
            {
                "name": "AutoSmartRenaming-Setup-0.2.0.exe.sha256",
                "browser_download_url": "https://github.com/fadhiilahahmadzikri/auto-smart-renaming/releases/download/v0.2.0/AutoSmartRenaming-Setup-0.2.0.exe.sha256",
            },
        ],
    }

    def fake_urlopen(req: urllib.request.Request, timeout: int = 5) -> _FakeHttpResponse:
        del timeout
        url = req.full_url
        if "releases/latest" in url:
            return _FakeHttpResponse(json.dumps(release_json).encode("utf-8"), url)
        if url.endswith(".sha256"):
            line = f"{digest}  AutoSmartRenaming-Setup-0.2.0.exe\n".encode()
            return _FakeHttpResponse(line, "https://objects.githubusercontent.com/checksum")
        return _FakeHttpResponse(installer_bytes, "https://objects.githubusercontent.com/setup.exe")

    launched: list[list[str]] = []

    def fake_popen(cmd: list[str], **_kwargs: object) -> object:
        launched.append(cmd)
        return object()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr("autosmartrename.adapters.github_updater.subprocess.Popen", fake_popen)

    service = UpdateService(GitHubReleaseAdapter(), tmp_path / "updates")
    check = service.check_for_updates(current_version="0.1.0")
    assert check.is_update_available is True
    assert check.latest_release is not None
    assert check.latest_release.version == "0.2.0"

    downloaded = service.download_and_launch_installer(check.latest_release)
    assert downloaded.exists()
    assert downloaded.read_bytes() == installer_bytes
    assert launched == [[str(downloaded)]]


def test_github_adapter_rejects_bad_sha256(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    def fake_urlopen(req: urllib.request.Request, timeout: int = 5) -> _FakeHttpResponse:
        del timeout
        url = req.full_url
        if url.endswith(".sha256"):
            return _FakeHttpResponse(
                b"0000000000000000000000000000000000000000000000000000000000000000  setup.exe\n",
                "https://github.com/checksum",
            )
        return _FakeHttpResponse(b"tampered-bytes", "https://objects.githubusercontent.com/setup")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    release = ReleaseAssetInfo(
        version="0.2.0",
        tag_name="v0.2.0",
        release_url="https://github.com/fadhiilahahmadzikri/auto-smart-renaming/releases/tag/v0.2.0",
        installer_name="AutoSmartRenaming-Setup-0.2.0.exe",
        installer_url="https://github.com/fadhiilahahmadzikri/auto-smart-renaming/releases/download/v0.2.0/AutoSmartRenaming-Setup-0.2.0.exe",
        checksum_url="https://github.com/fadhiilahahmadzikri/auto-smart-renaming/releases/download/v0.2.0/AutoSmartRenaming-Setup-0.2.0.exe.sha256",
    )

    with pytest.raises(UpdateError) as exc_info:
        GitHubReleaseAdapter().download_and_verify_installer(release, tmp_path / "updates")
    assert exc_info.value.code == ErrorCode.UPDATE_INSTALL_FAILED
    assert not (tmp_path / "updates" / "AutoSmartRenaming-Setup-0.2.0.exe").exists()


def test_github_adapter_handles_404_as_no_release(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_urlopen(req: urllib.request.Request, timeout: int = 5) -> NoReturn:
        del timeout
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", None, None)  # type: ignore[arg-type]

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert GitHubReleaseAdapter().fetch_latest_release() is None


def test_github_adapter_rejects_untrusted_host() -> None:
    adapter = GitHubReleaseAdapter(
        config=GitHubUpdaterConfig(api_url="https://evil.example.com/releases/latest")
    )
    with pytest.raises(UpdateError) as exc_info:
        adapter.fetch_latest_release()
    assert exc_info.value.code == ErrorCode.UPDATE_CHECK_FAILED


def test_url_opener_rejects_non_http_schemes() -> None:
    opener = WindowsUrlOpener()
    assert opener.open_url("file:///C:/Windows/System32/calc.exe") is False
    assert opener.open_url("javascript:alert(1)") is False
