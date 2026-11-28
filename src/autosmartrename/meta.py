"""Application identity and version metadata derived from package metadata."""

from __future__ import annotations

from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version

from autosmartrename import __version__

PACKAGE_DISTRIBUTION_NAME = "auto-smart-renaming"
APP_DISPLAY_NAME = "Auto Smart Renaming"
APP_DIR_NAME = "AutoSmartRenaming"
APP_KEY = APP_DIR_NAME
APP_ID = "autosmartrename"
EXECUTABLE_STEM = "asr"


@dataclass(frozen=True, slots=True)
class AppIdentity:
    """Immutable runtime identity used for config paths, logs, IPC, and registry keys."""

    package_name: str
    display_name: str
    app_key: str
    app_id: str
    executable_stem: str
    version: str


def resolve_app_identity() -> AppIdentity:
    """Resolve package version from installed metadata, with package __version__ fallback."""
    try:
        resolved_version = version(PACKAGE_DISTRIBUTION_NAME)
    except PackageNotFoundError:
        resolved_version = __version__

    return AppIdentity(
        package_name=PACKAGE_DISTRIBUTION_NAME,
        display_name=APP_DISPLAY_NAME,
        app_key=APP_KEY,
        app_id=APP_ID,
        executable_stem=EXECUTABLE_STEM,
        version=resolved_version,
    )
