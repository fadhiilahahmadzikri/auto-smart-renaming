"""Unit tests for pure SemVer comparison, checksum parsing, and release asset matching."""

from __future__ import annotations

import pytest

from autosmartrename.core.updates import (
    AssetNamingSpec,
    is_newer_version,
    normalize_version_tag,
    parse_semver,
    parse_sha256_file,
    select_release_assets,
)

_SPEC = AssetNamingSpec(
    installer_prefix="AutoSmartRenaming-Setup-",
    installer_extension=".exe",
    checksum_extension=".sha256",
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0.1.0", (0, 1, 0)),
        ("v0.2.0", (0, 2, 0)),
        ("V12.3.45", (12, 3, 45)),
        ("v0.3.0-beta.1", None),
        ("invalid", None),
        ("", None),
    ],
)
def test_parse_semver(raw: str, expected: tuple[int, int, int] | None) -> None:
    assert parse_semver(raw) == expected


def test_is_newer_version() -> None:
    assert is_newer_version("0.2.0", "0.1.0") is True
    assert is_newer_version("v1.0.0", "0.9.9") is True
    assert is_newer_version("0.2.0", "0.2.0") is False
    assert is_newer_version("0.1.9", "0.2.0") is False
    assert is_newer_version("0.3.0-rc1", "0.2.0") is False
    assert normalize_version_tag(" v0.2.0 ") == "0.2.0"


def test_parse_sha256_file_handles_formats() -> None:
    digest = "A" * 64
    text = f"{digest}  AutoSmartRenaming-Setup-0.2.0.exe\n"
    assert (
        parse_sha256_file(text, expected_filename="AutoSmartRenaming-Setup-0.2.0.exe")
        == digest.lower()
    )
    assert parse_sha256_file(f"deadbeef  other.exe\n{digest}\n") == digest.lower()
    assert parse_sha256_file("not-a-hash") is None


def test_select_release_assets_requires_installer_and_checksum() -> None:
    release = select_release_assets(
        tag_name="v0.2.0",
        release_url="https://github.com/fadhiilahahmadzikri/auto-smart-renaming/releases/tag/v0.2.0",
        notes="Release notes",
        assets=[
            (
                "AutoSmartRenaming-Setup-0.2.0.exe",
                "https://github.com/fadhiilahahmadzikri/auto-smart-renaming/releases/download/v0.2.0/AutoSmartRenaming-Setup-0.2.0.exe",
            ),
            (
                "AutoSmartRenaming-Setup-0.2.0.exe.sha256",
                "https://github.com/fadhiilahahmadzikri/auto-smart-renaming/releases/download/v0.2.0/AutoSmartRenaming-Setup-0.2.0.exe.sha256",
            ),
        ],
        spec=_SPEC,
    )
    assert release is not None
    assert release.version == "0.2.0"
    assert release.installer_name == "AutoSmartRenaming-Setup-0.2.0.exe"

    incomplete = select_release_assets(
        tag_name="v0.2.0",
        release_url="https://github.com/fadhiilahahmadzikri/auto-smart-renaming/releases/tag/v0.2.0",
        notes="",
        assets=[
            (
                "AutoSmartRenaming-Setup-0.2.0.exe",
                "https://github.com/fadhiilahahmadzikri/auto-smart-renaming/releases/download/v0.2.0/AutoSmartRenaming-Setup-0.2.0.exe",
            )
        ],
        spec=_SPEC,
    )
    assert incomplete is None
