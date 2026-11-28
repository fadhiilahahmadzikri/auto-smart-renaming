"""OS filesystem adapter implementing FileSystemPort."""

from __future__ import annotations

import os
import stat
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from autosmartrename.adapters.windows.rules import DEFAULT_MAX_PATH_LENGTH, LONG_PATH_PREFIX
from autosmartrename.core.models import FileEntry

if TYPE_CHECKING:
    from collections.abc import Sequence


class OsFileSystemAdapter:
    """Real filesystem adapter using os.scandir and non-overwriting renames."""

    def __init__(
        self,
        *,
        allow_long_paths: bool = False,
        max_path_length: int = DEFAULT_MAX_PATH_LENGTH,
        long_path_prefix: str = LONG_PATH_PREFIX,
    ) -> None:
        self._allow_long_paths = allow_long_paths
        self._max_path_length = max_path_length
        self._long_path_prefix = long_path_prefix

    def _to_os_path(self, path: Path) -> Path:
        if (
            self._allow_long_paths
            and sys.platform == "win32"
            and len(str(path)) > self._max_path_length
        ):
            raw = str(path.resolve(strict=False))
            if not raw.startswith(self._long_path_prefix):
                return Path(f"{self._long_path_prefix}{raw}")
        return path

    def list_directory_casefolded(self, directory: Path) -> frozenset[str]:
        """List directory entry names once in casefolded form."""
        try:
            with os.scandir(self._to_os_path(directory)) as entries:
                return frozenset(entry.name.casefold() for entry in entries)
        except OSError:
            return frozenset()

    def read_file_entries(self, paths: Sequence[Path]) -> tuple[FileEntry, ...]:
        """Collect FileEntry records for existing regular files only."""
        collected: list[FileEntry] = []
        for path in paths:
            try:
                st = self._to_os_path(path).stat()
            except OSError:
                continue
            if not stat.S_ISREG(st.st_mode):
                continue
            collected.append(
                FileEntry(
                    path=path,
                    mtime_ns=st.st_mtime_ns,
                    ctime_ns=st.st_ctime_ns,
                )
            )
        return tuple(collected)

    def exists(self, path: Path) -> bool:
        """Return whether an entry exists at path."""
        return self._to_os_path(path).exists()

    def is_file(self, path: Path) -> bool:
        """Return whether path is an existing regular file."""
        return self._to_os_path(path).is_file()

    def rename(self, source: Path, target: Path) -> None:
        """Rename source to target without silently overwriting an unrelated file."""
        self._to_os_path(source).rename(self._to_os_path(target))

    def write_text(self, path: Path, content: str) -> None:
        """Write UTF-8 text content to path."""
        self._to_os_path(path).write_text(content, encoding="utf-8")
