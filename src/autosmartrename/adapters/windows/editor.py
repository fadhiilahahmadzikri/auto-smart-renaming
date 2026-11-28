"""Open generated context templates in the user's code or text editor on Windows."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

_WIN_CREATE_NEW_PROCESS_GROUP = 0x0000_0200
_WIN_DETACHED_PROCESS = 0x0000_0008


def _vscode_from_path() -> Path | None:
    for candidate in ("code", "code.cmd"):
        hit = shutil.which(candidate)
        if not hit:
            continue
        hit_path = Path(hit)
        # Windows npm-style `bin/code` is an extensionless shell shim; prefer sibling Code.exe.
        if hit_path.suffix == "":
            gui_exe = hit_path.parent.parent / "Code.exe"
            if gui_exe.is_file():
                return gui_exe
        if hit_path.is_file():
            return hit_path
    return None


def _vscode_from_install_dirs() -> Path | None:
    for env_key in ("LOCALAPPDATA", "ProgramFiles"):
        base = os.environ.get(env_key, "")
        if not base:
            continue
        for rel in ("Programs/Microsoft VS Code/Code.exe", "Microsoft VS Code/Code.exe"):
            candidate = Path(base) / rel
            if candidate.is_file():
                return candidate
    return None


def _resolve_named_editor(candidates: Sequence[str]) -> Path | None:
    for cmd in candidates:
        hit = shutil.which(cmd)
        if hit and Path(hit).is_file():
            return Path(hit)
    return None


class WindowsEditorOpener:
    """Opens generated JSON templates in VS Code when available, otherwise Notepad."""

    def open_file(self, path: Path) -> str | None:
        """Launch an editor process detached without blocking the GUI event loop."""
        target = str(path)
        vscode = _vscode_from_install_dirs() or _vscode_from_path()
        if vscode is not None:
            self._spawn_detached([str(vscode), target])
            return "VS Code"

        if sys.platform == "win32":
            for label, cmds in (
                ("Notepad++", ("notepad++.exe", "notepad++")),
                ("Notepad", ("notepad.exe", "notepad")),
            ):
                exe = _resolve_named_editor(cmds)
                if exe is not None:
                    self._spawn_detached([str(exe), target])
                    return label
        return None

    @staticmethod
    def _spawn_detached(argv: list[str]) -> None:
        flags = (
            (_WIN_DETACHED_PROCESS | _WIN_CREATE_NEW_PROCESS_GROUP)
            if sys.platform == "win32"
            else 0
        )
        subprocess.Popen(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            creationflags=flags,
        )
