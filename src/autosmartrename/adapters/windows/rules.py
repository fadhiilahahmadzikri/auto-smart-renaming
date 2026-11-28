"""Authoritative Windows filename and path rules."""

from __future__ import annotations

from typing import TYPE_CHECKING

from autosmartrename.core.models import FilenameRules

if TYPE_CHECKING:
    from autosmartrename.core.models import SafetyOptions

ILLEGAL_FILENAME_CHARS: frozenset[str] = frozenset('<>:"/\\|?*')
CONTROL_CHAR_MAX: int = 31

RESERVED_DEVICE_NAMES: frozenset[str] = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)

DEFAULT_MAX_PATH_LENGTH: int = 259
LONG_PATH_PREFIX: str = "\\\\?\\"
TEMP_RENAME_PREFIX: str = ".asr-tmp-"


def build_windows_filename_rules(safety: SafetyOptions) -> FilenameRules:
    """Create immutable domain FilenameRules from OS facts and safety policy."""
    return FilenameRules(
        illegal_chars=ILLEGAL_FILENAME_CHARS,
        control_char_max=CONTROL_CHAR_MAX,
        reserved_device_names=RESERVED_DEVICE_NAMES,
        max_path_length=safety.max_path_length,
        long_path_prefix=LONG_PATH_PREFIX,
        allow_long_paths=safety.allow_long_paths,
        temp_prefix=TEMP_RENAME_PREFIX,
    )
