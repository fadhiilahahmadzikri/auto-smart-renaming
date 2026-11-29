"""Pure filename splitting, context slugification, and OS rule validation."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from autosmartrename.core.enums import ExtensionMode, IssueCode, SlugStyle
from autosmartrename.core.models import FilenameRules, Issue

if TYPE_CHECKING:
    from pathlib import Path

_SNAKE_COLLAPSE_RE = re.compile(r"[\s_-]+")
_KEBAB_COLLAPSE_RE = re.compile(r"[\s_-]+")
_SPACE_COLLAPSE_RE = re.compile(r"\s+")


def split_filename(name: str, mode: ExtensionMode) -> tuple[str, str]:
    """Split a filename into (stem, extension) respecting dotfiles and extension mode."""
    if not name:
        return ("", "")
    dot_index = name.find(".", 1) if mode == ExtensionMode.ALL else name.rfind(".")
    if dot_index <= 0 or dot_index == len(name) - 1:
        return (name, "")
    return (name[:dot_index], name[dot_index:])


def slugify_context(text: str, style: SlugStyle, rules: FilenameRules) -> str:
    """Normalize raw user context text into a safe filename segment."""
    cleaned_chars = [
        " " if (ord(ch) <= rules.control_char_max or ch in rules.illegal_chars) else ch
        for ch in text
    ]
    cleaned = "".join(cleaned_chars)
    if style == SlugStyle.SNAKE:
        return _SNAKE_COLLAPSE_RE.sub("_", cleaned).strip("_")
    if style == SlugStyle.KEBAB:
        return _KEBAB_COLLAPSE_RE.sub("-", cleaned).strip("-")
    return _SPACE_COLLAPSE_RE.sub(" ", cleaned).strip()


def _check_character_rules(name: str, rules: FilenameRules) -> list[Issue]:
    issues: list[Issue] = []
    has_control = any(ord(ch) <= rules.control_char_max for ch in name)
    if has_control:
        issues.append(Issue(code=IssueCode.CONTROL_CHARACTERS))
    illegal_found = sorted({ch for ch in name if ch in rules.illegal_chars})
    if illegal_found:
        issues.append(Issue(code=IssueCode.ILLEGAL_CHARACTERS, detail="".join(illegal_found)))
    return issues


def _check_empty_and_trailing(name: str, composed_stem: str) -> list[Issue]:
    issues: list[Issue] = []
    if not name or not composed_stem:
        issues.append(Issue(code=IssueCode.EMPTY_FILENAME))
    if name.endswith((" ", ".")):
        issues.append(Issue(code=IssueCode.TRAILING_DOT_OR_SPACE))
    return issues


def _check_reserved_and_length(
    name: str,
    target: Path,
    rules: FilenameRules,
) -> list[Issue]:
    issues: list[Issue] = []
    base_before_dot = name.split(".", 1)[0].rstrip(" ").upper()
    if base_before_dot in rules.reserved_device_names:
        issues.append(Issue(code=IssueCode.RESERVED_NAME, detail=base_before_dot))
    if not rules.allow_long_paths and len(str(target)) > rules.max_path_length:
        issues.append(Issue(code=IssueCode.PATH_TOO_LONG, detail=str(len(str(target)))))
    return issues


def validate_target_path(
    target: Path,
    composed_stem: str,
    rules: FilenameRules,
) -> tuple[Issue, ...]:
    """Validate a candidate target path against Windows filename and length constraints."""
    name = target.name
    issues: list[Issue] = []
    issues.extend(_check_empty_and_trailing(name, composed_stem))
    issues.extend(_check_character_rules(name, rules))
    issues.extend(_check_reserved_and_length(name, target, rules))
    return tuple(issues)


def validate_filename_in_directory(
    directory: Path,
    raw_name: str,
    composed_stem: str,
    rules: FilenameRules,
) -> tuple[Path | None, tuple[Issue, ...]]:
    """Validate a user-supplied filename string before joining it onto a parent directory."""
    issues: list[Issue] = []
    issues.extend(_check_empty_and_trailing(raw_name, composed_stem))
    issues.extend(_check_character_rules(raw_name, rules))
    has_path_sep = "/" in raw_name or "\\" in raw_name
    if has_path_sep and not issues:
        issues.append(Issue(code=IssueCode.ILLEGAL_CHARACTERS, detail="/\\"))
    if has_path_sep:
        return (None, tuple(issues))

    candidate = directory / raw_name
    issues.extend(_check_reserved_and_length(raw_name, candidate, rules))
    if issues:
        return (None, tuple(issues))
    return (candidate, ())
