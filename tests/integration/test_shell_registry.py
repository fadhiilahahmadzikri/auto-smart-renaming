"""Integration test for Windows HKCU COM shell registration and Send To shortcut."""

from __future__ import annotations

import contextlib
import sys
from typing import TYPE_CHECKING

import pytest

from autosmartrename.adapters.windows.shell_registry import (
    SHELL_EXT_CLSID,
    WindowsShellRegistryAdapter,
)
from autosmartrename.meta import resolve_app_identity

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows-only registry test")


def test_hkcu_shell_install_check_and_uninstall_roundtrip(tmp_path: Path) -> None:
    import winreg

    identity = resolve_app_identity()
    base_test = r"Software\AutoSmartRenamingTest"
    shell_root = f"{base_test}\\ContextMenuHandlers"
    clsid_root = f"{base_test}\\CLSID"
    legacy_root = f"{base_test}\\LegacyShell"

    fake_dir = tmp_path / "app"
    fake_dir.mkdir()
    fake_exe = fake_dir / "asr.exe"
    fake_dll = fake_dir / "asr_shell_ext.dll"
    fake_exe.write_bytes(b"")
    fake_dll.write_bytes(b"")
    sendto_dir = tmp_path / "SendTo"

    adapter = WindowsShellRegistryAdapter(
        identity,
        shell_root=shell_root,
        clsid_root=clsid_root,
        sendto_dir=sendto_dir,
        legacy_shell_root=legacy_root,
    )

    try:
        adapter.uninstall()
        assert not adapter.is_installed()

        adapter.install(fake_exe, shell_ext_dll=fake_dll)
        assert adapter.is_installed()
        assert adapter.sendto_shortcut_path.is_file()

        adapter.uninstall()
        assert not adapter.is_installed()
        assert not adapter.sendto_shortcut_path.exists()
    finally:
        for subkey in (
            f"{shell_root}\\{identity.app_key}",
            f"{clsid_root}\\{SHELL_EXT_CLSID}\\InprocServer32",
            f"{clsid_root}\\{SHELL_EXT_CLSID}",
            f"{legacy_root}\\{identity.app_key}\\command",
            f"{legacy_root}\\{identity.app_key}",
            shell_root,
            clsid_root,
            legacy_root,
            base_test,
        ):
            with contextlib.suppress(OSError):
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, subkey)
