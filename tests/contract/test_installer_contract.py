"""Contract tests keeping Inno Setup & Sparse MSIX synchronized with Python constants."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from autosmartrename import __version__, meta
from autosmartrename.adapters.windows import shell_registry
from autosmartrename.config.constants import GITHUB_REPO_URL

_ROOT = Path(__file__).resolve().parents[2]
_ISS_PATH = _ROOT / "installer" / "installer.iss"
_MANIFEST_PATH = _ROOT / "installer" / "sparse_msix" / "AppxManifest.xml"
_CLEANER_PATH = _ROOT / "scripts" / "clean_asr.ps1"


def _iss_text() -> str:
    return _ISS_PATH.read_text(encoding="utf-8-sig")


def _define(name: str) -> str:
    match = re.search(rf'^#define\s+{name}\s+"([^"]+)"', _iss_text(), re.MULTILINE)
    assert match is not None, f"{name} not defined in installer.iss"
    return match.group(1)


def test_installer_script_has_utf8_bom_and_fixed_guid() -> None:
    raw = _ISS_PATH.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    match = re.search(r"^AppId=\{\{([0-9A-Fa-f-]+)\}", _iss_text(), re.MULTILINE)
    assert match is not None
    parsed = uuid.UUID(match.group(1))
    assert str(parsed).upper() == match.group(1).upper()


def test_app_data_and_shell_constants_match() -> None:
    assert _define("AppDataDir") == meta.APP_DIR_NAME
    assert _define("ShellKeyName") == shell_registry.VERB_KEY
    assert _define("ShellExtDll") == shell_registry.SHELL_EXT_DLL_NAME
    assert f"{{{_define('ShellExtGuid')}}}" == shell_registry.SHELL_EXT_CLSID


def test_com_handler_and_default_sendto_configured() -> None:
    iss = _iss_text()
    assert r"AllFilesystemObjects\shellex\ContextMenuHandlers\{#ShellKeyName}" in iss
    sendto_task = next(
        (line for line in iss.splitlines() if line.startswith('Name: "sendto";')),
        "",
    )
    assert sendto_task
    assert "unchecked" not in sendto_task
    assert shell_registry.FROM_SENDTO_FLAG in iss


def test_sparse_msix_manifest_matches_com_clsid_and_share_target() -> None:
    manifest = _MANIFEST_PATH.read_text(encoding="utf-8")
    clsid_bare = shell_registry.SHELL_EXT_CLSID.strip("{}")
    assert clsid_bare in manifest
    assert shell_registry.SHELL_EXT_DLL_NAME in manifest
    assert "windows.fileExplorerContextMenus" in manifest
    assert "windows.shareTarget" in manifest


def test_cleaner_script_matches_app_and_shell_constants() -> None:
    cleaner = _CLEANER_PATH.read_text(encoding="utf-8")
    app_id_match = re.search(r"^AppId=\{\{([0-9A-Fa-f-]+)\}", _iss_text(), re.MULTILINE)
    assert app_id_match is not None
    assert f"{{{app_id_match.group(1)}}}_is1" in cleaner
    assert shell_registry.SHELL_EXT_CLSID in cleaner
    assert shell_registry.SHELL_EXT_DLL_NAME in cleaner
    assert shell_registry.VERB_KEY in cleaner
    assert meta.APP_DIR_NAME in cleaner
    assert meta.APP_DISPLAY_NAME in cleaner
    assert "AutoSmartRenaming.Desktop" in cleaner


def test_installer_metadata_matches_github_author_and_version() -> None:
    import tomllib

    pyproject = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project_version = pyproject["project"]["version"]
    assert __version__ == project_version
    assert _define("AppURL") == GITHUB_REPO_URL
    assert _define("AppPublisher") == "Fadhiilah Ahmad Zikri"
    manifest = _MANIFEST_PATH.read_text(encoding="utf-8")
    assert f'Version="{project_version}.0"' in manifest


def test_powershell_irm_installer_matches_repo_and_asset_constants() -> None:
    from autosmartrename.config.constants import (
        GITHUB_OWNER,
        GITHUB_REPO,
        INSTALLER_ASSET_PREFIX,
    )

    install_bytes = (_ROOT / "scripts" / "install.ps1").read_bytes()
    # BOM breaks Invoke-RestMethod | Invoke-Expression parsing on PowerShell.
    assert not install_bytes.startswith(b"\xef\xbb\xbf")
    install_ps1 = install_bytes.decode("utf-8")
    assert f'$RepoOwner = "{GITHUB_OWNER}"' in install_ps1
    assert f'$RepoName = "{GITHUB_REPO}"' in install_ps1
    assert f'$InstallerPrefix = "{INSTALLER_ASSET_PREFIX}"' in install_ps1
    assert "/TASKS=shellmenu,sendto" in install_ps1
    assert "Get-FileHash" in install_ps1
