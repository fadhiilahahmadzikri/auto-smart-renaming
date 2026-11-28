"""Windows per-user Explorer COM shell extension and Send To shortcut registration."""

from __future__ import annotations

import ctypes
import os
import sys
import winreg
from pathlib import Path
from typing import TYPE_CHECKING

from autosmartrename.errors import ErrorCode, ShellIntegrationError
from autosmartrename.meta import APP_KEY

if TYPE_CHECKING:
    from autosmartrename.meta import AppIdentity

SHELL_EXT_CLSID = "{D54A2A7B-7410-4D3E-9162-7A9C3F19B801}"
SHELL_EXT_DLL_NAME = "asr_shell_ext.dll"
VERB_KEY = APP_KEY

CLSID_ROOT = r"Software\Classes\CLSID"
INPROC_SUBKEY = "InprocServer32"
THREADING_MODEL_VALUE = "ThreadingModel"
THREADING_MODEL_APARTMENT = "Apartment"

CONTEXT_MENU_HANDLERS_ROOT = r"Software\Classes\AllFilesystemObjects\shellex\ContextMenuHandlers"
LEGACY_STAR_SHELL_ROOT = r"Software\Classes\*\shell"

COMMAND_SUBKEY = "command"
MUI_VERB_VALUE = "MUIVerb"
ICON_VALUE = "Icon"
FROM_SHELL_FLAG = "--from-shell"
FROM_SENDTO_FLAG = "--from-sendto"
SHELL_PATH_PLACEHOLDER = '"%1"'
PYTHON_EXE_PREFIX = "python"
SENDTO_SHORTCUT_SUFFIX = ".lnk"

_CLSCTX_INPROC_SERVER = 1
_STGM_CREATE = 0x0000_1000
_STGM_READWRITE = 0x0000_0002
_COINIT_APARTMENTTHREADED = 0x2


class _Guid(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_string(cls, text: str) -> _Guid:
        cleaned = text.strip("{}").replace("-", "")
        raw = bytes.fromhex(cleaned)
        return cls(
            int.from_bytes(raw[0:4], "big"),
            int.from_bytes(raw[4:6], "big"),
            int.from_bytes(raw[6:8], "big"),
            (ctypes.c_ubyte * 8)(*raw[8:16]),
        )


_CLSID_SHELL_LINK = _Guid.from_string("{00021401-0000-0000-C000-000000000046}")
_IID_ISHELL_LINK_W = _Guid.from_string("{000214F9-0000-0000-C000-000000000046}")
_IID_IPERSIST_FILE = _Guid.from_string("{0000010B-0000-0000-C000-000000000046}")


def command_template(exe_placeholder: str = r"{app}\asr.exe") -> str:
    """Return the canonical Explorer command line for a given executable path/token."""
    return f'"{exe_placeholder}" {FROM_SHELL_FLAG} {SHELL_PATH_PLACEHOLDER}'


def build_shell_command(executable_path: Path, package_module: str) -> str:
    """Construct the command line for a frozen exe or Python interpreter."""
    if executable_path.stem.casefold().startswith(PYTHON_EXE_PREFIX):
        return f'"{executable_path}" -m {package_module} {FROM_SHELL_FLAG} {SHELL_PATH_PLACEHOLDER}'
    return command_template(str(executable_path))


def resolve_default_sendto_dir() -> Path:
    """Locate the current user's Windows Send To directory."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "Microsoft" / "Windows" / "SendTo"
    return Path.home() / "AppData" / "Roaming" / "Microsoft" / "Windows" / "SendTo"


def resolve_shell_ext_dll(executable_path: Path) -> Path | None:
    """Find asr_shell_ext.dll next to executable_path or in the workspace build output."""
    sibling = executable_path.parent / SHELL_EXT_DLL_NAME
    if sibling.is_file():
        return sibling
    repo_candidate = (
        Path(__file__).resolve().parents[4]
        / "native"
        / "asr_shell_ext"
        / "target"
        / "release"
        / SHELL_EXT_DLL_NAME
    )
    if repo_candidate.is_file():
        return repo_candidate
    return None


def _vtbl_entry(ptr: ctypes.c_void_p, index: int) -> int:
    vtbl_ptr = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0]
    vtbl = ctypes.cast(vtbl_ptr, ctypes.POINTER(ctypes.c_void_p))
    return int(vtbl[index])


def create_windows_shortcut(
    shortcut_path: Path,
    target_path: Path,
    *,
    arguments: str,
    description: str,
) -> None:
    """Create a .lnk shortcut via Windows IShellLinkW COM API without external tools."""
    ole32 = ctypes.windll.ole32
    ole32.CoInitializeEx(None, _COINIT_APARTMENTTHREADED)
    shell_link = ctypes.c_void_p()
    persist_file = ctypes.c_void_p()
    try:
        hr = ole32.CoCreateInstance(
            ctypes.byref(_CLSID_SHELL_LINK),
            None,
            _CLSCTX_INPROC_SERVER,
            ctypes.byref(_IID_ISHELL_LINK_W),
            ctypes.byref(shell_link),
        )
        if hr < 0:
            raise OSError(f"CoCreateInstance IShellLinkW failed: 0x{hr & 0xFFFFFFFF:08X}")

        set_path = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_wchar_p)(
            _vtbl_entry(shell_link, 20)
        )
        set_args = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_wchar_p)(
            _vtbl_entry(shell_link, 11)
        )
        set_desc = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_wchar_p)(
            _vtbl_entry(shell_link, 7)
        )
        set_icon = ctypes.WINFUNCTYPE(
            ctypes.c_long, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int
        )(_vtbl_entry(shell_link, 17))
        query_iface = ctypes.WINFUNCTYPE(
            ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_Guid), ctypes.POINTER(ctypes.c_void_p)
        )(_vtbl_entry(shell_link, 0))

        set_path(shell_link, str(target_path))
        set_args(shell_link, arguments)
        set_desc(shell_link, description)
        set_icon(shell_link, str(target_path), 0)

        hr_qi = query_iface(
            shell_link, ctypes.byref(_IID_IPERSIST_FILE), ctypes.byref(persist_file)
        )
        if hr_qi < 0:
            raise OSError(f"QueryInterface IPersistFile failed: 0x{hr_qi & 0xFFFFFFFF:08X}")

        save_fn = ctypes.WINFUNCTYPE(
            ctypes.c_long, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int
        )(_vtbl_entry(persist_file, 6))
        shortcut_path.parent.mkdir(parents=True, exist_ok=True)
        hr_save = save_fn(persist_file, str(shortcut_path), 1)
        if hr_save < 0:
            raise OSError(f"IPersistFile::Save failed: 0x{hr_save & 0xFFFFFFFF:08X}")
    finally:
        for iface in (persist_file, shell_link):
            if iface.value:
                release_fn = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(
                    _vtbl_entry(iface, 2)
                )
                release_fn(iface)
        ole32.CoUninitialize()


class WindowsShellRegistryAdapter:
    """Registers and removes per-user COM Explorer shell integration and Send To shortcut."""

    def __init__(
        self,
        identity: AppIdentity,
        *,
        shell_root: str = CONTEXT_MENU_HANDLERS_ROOT,
        clsid_root: str = CLSID_ROOT,
        sendto_dir: Path | None = None,
        legacy_shell_root: str = LEGACY_STAR_SHELL_ROOT,
    ) -> None:
        self._identity = identity
        self._shell_root = shell_root
        self._clsid_root = clsid_root
        self._sendto_dir = sendto_dir
        self._legacy_shell_root = legacy_shell_root

    @property
    def _handler_key_path(self) -> str:
        return f"{self._shell_root}\\{self._identity.app_key}"

    @property
    def _clsid_key_path(self) -> str:
        return f"{self._clsid_root}\\{SHELL_EXT_CLSID}"

    @property
    def _inproc_key_path(self) -> str:
        return f"{self._clsid_key_path}\\{INPROC_SUBKEY}"

    @property
    def _legacy_verb_key_path(self) -> str:
        return f"{self._legacy_shell_root}\\{self._identity.app_key}"

    @property
    def _legacy_command_key_path(self) -> str:
        return f"{self._legacy_verb_key_path}\\{COMMAND_SUBKEY}"

    @property
    def sendto_shortcut_path(self) -> Path:
        """Return the full path to the Send To shortcut file."""
        base = self._sendto_dir if self._sendto_dir is not None else resolve_default_sendto_dir()
        return base / f"{self._identity.display_name}{SENDTO_SHORTCUT_SUFFIX}"

    def install(self, executable_path: Path, *, shell_ext_dll: Path | None = None) -> None:
        """Register per-user COM context-menu handler and Send To shortcut."""
        if sys.platform != "win32":
            raise ShellIntegrationError(
                ErrorCode.SHELL_REGISTRY_FAILED,
                "Windows registry is unavailable on this platform.",
            )
        dll_path = shell_ext_dll or resolve_shell_ext_dll(executable_path)
        if dll_path is None:
            raise ShellIntegrationError(
                ErrorCode.SHELL_REGISTRY_FAILED,
                f"Shell extension DLL not found: {SHELL_EXT_DLL_NAME}",
            )

        try:
            self._delete_key_if_present(self._legacy_command_key_path)
            self._delete_key_if_present(self._legacy_verb_key_path)

            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER,
                self._clsid_key_path,
                0,
                winreg.KEY_WRITE,
            ) as clsid_key:
                winreg.SetValueEx(clsid_key, "", 0, winreg.REG_SZ, self._identity.display_name)

            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER,
                self._inproc_key_path,
                0,
                winreg.KEY_WRITE,
            ) as inproc_key:
                winreg.SetValueEx(inproc_key, "", 0, winreg.REG_SZ, str(dll_path))
                winreg.SetValueEx(
                    inproc_key,
                    THREADING_MODEL_VALUE,
                    0,
                    winreg.REG_SZ,
                    THREADING_MODEL_APARTMENT,
                )

            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER,
                self._handler_key_path,
                0,
                winreg.KEY_WRITE,
            ) as handler_key:
                winreg.SetValueEx(handler_key, "", 0, winreg.REG_SZ, SHELL_EXT_CLSID)

            sendto_args = (
                f"-m {self._identity.app_id} {FROM_SENDTO_FLAG}"
                if executable_path.stem.casefold().startswith(PYTHON_EXE_PREFIX)
                else FROM_SENDTO_FLAG
            )
            create_windows_shortcut(
                self.sendto_shortcut_path,
                executable_path,
                arguments=sendto_args,
                description=self._identity.display_name,
            )
        except OSError as exc:
            raise ShellIntegrationError(
                ErrorCode.SHELL_REGISTRY_FAILED,
                str(exc),
                details={"key": self._handler_key_path},
            ) from exc

    def uninstall(self) -> None:
        """Remove COM shell keys, legacy verb keys, and Send To shortcut idempotently."""
        if sys.platform != "win32":
            raise ShellIntegrationError(
                ErrorCode.SHELL_REGISTRY_FAILED,
                "Windows registry is unavailable on this platform.",
            )
        try:
            self._delete_key_if_present(self._handler_key_path)
            self._delete_key_if_present(self._inproc_key_path)
            self._delete_key_if_present(self._clsid_key_path)
            self._delete_key_if_present(self._legacy_command_key_path)
            self._delete_key_if_present(self._legacy_verb_key_path)
            self.sendto_shortcut_path.unlink(missing_ok=True)
        except OSError as exc:
            raise ShellIntegrationError(
                ErrorCode.SHELL_REGISTRY_FAILED,
                str(exc),
                details={"key": self._handler_key_path},
            ) from exc

    def is_installed(self) -> bool:
        """Check whether the COM context-menu handler key is registered."""
        if sys.platform != "win32":
            return False
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                self._handler_key_path,
                0,
                winreg.KEY_READ,
            ):
                return True
        except FileNotFoundError:
            return False
        except OSError as exc:
            raise ShellIntegrationError(
                ErrorCode.SHELL_REGISTRY_FAILED,
                str(exc),
                details={"key": self._handler_key_path},
            ) from exc

    @staticmethod
    def _delete_key_if_present(key_path: str) -> None:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key_path)
        except FileNotFoundError:
            return
