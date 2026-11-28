"""Pure semantic version and checksum helpers for release update checks."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from autosmartrename.core.models import ReleaseAssetInfo

if TYPE_CHECKING:
    from collections.abc import Sequence

_SEMVER_RE = re.compile(
    r"^[vV]?(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)$"
)
_SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")


@dataclass(frozen=True, slots=True)
class AssetNamingSpec:
    """Filename matching specification for installer and checksum release assets."""

    installer_prefix: str
    installer_extension: str
    checksum_extension: str


def parse_semver(raw: str) -> tuple[int, int, int] | None:
    """Parse strict MAJOR.MINOR.PATCH (with optional leading 'v') into an integer tuple."""
    match = _SEMVER_RE.fullmatch(raw.strip())
    if match is None:
        return None
    return (
        int(match.group("major")),
        int(match.group("minor")),
        int(match.group("patch")),
    )


def normalize_version_tag(tag_name: str) -> str | None:
    """Return canonical MAJOR.MINOR.PATCH string for a release tag, or None if invalid."""
    parsed = parse_semver(tag_name)
    if parsed is None:
        return None
    return f"{parsed[0]}.{parsed[1]}.{parsed[2]}"


def is_newer_version(candidate_version: str, current_version: str) -> bool:
    """Return True when candidate_version represents a strictly newer stable SemVer."""
    candidate = parse_semver(candidate_version)
    current = parse_semver(current_version)
    if candidate is None or current is None:
        return False
    return candidate > current


def parse_sha256_file(content: str, *, expected_filename: str | None = None) -> str | None:
    """Extract lowercase 64-char SHA-256 digest from checksum text."""
    expected_lower = expected_filename.casefold() if expected_filename else None
    fallback_digest: str | None = None

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split(maxsplit=1)
        digest = parts[0]
        if not _SHA256_HEX_RE.fullmatch(digest):
            continue
        if len(parts) == 1:
            if expected_lower is None or fallback_digest is None:
                fallback_digest = digest.lower()
            continue
        filename_part = parts[1].lstrip("*").strip().rsplit("/", maxsplit=1)[-1]
        filename_part = filename_part.rsplit("\\", maxsplit=1)[-1]
        if expected_lower is None or filename_part.casefold() == expected_lower:
            return digest.lower()

    return fallback_digest


def select_release_assets(
    *,
    tag_name: str,
    release_url: str,
    notes: str,
    assets: Sequence[tuple[str, str]],
    spec: AssetNamingSpec,
) -> ReleaseAssetInfo | None:
    """Match the expected setup executable and .sha256 sidecar from release assets."""
    normalized_version = normalize_version_tag(tag_name)
    if normalized_version is None:
        return None

    expected_installer = f"{spec.installer_prefix}{normalized_version}{spec.installer_extension}"
    expected_checksum = f"{expected_installer}{spec.checksum_extension}"

    by_name = {name.casefold(): (name, url) for name, url in assets if name and url}
    installer_hit = by_name.get(expected_installer.casefold())
    checksum_hit = by_name.get(expected_checksum.casefold())
    if installer_hit is None or checksum_hit is None:
        return None

    return ReleaseAssetInfo(
        version=normalized_version,
        tag_name=tag_name.strip(),
        release_url=release_url,
        installer_name=installer_hit[0],
        installer_url=installer_hit[1],
        checksum_url=checksum_hit[1],
        notes=notes,
    )
