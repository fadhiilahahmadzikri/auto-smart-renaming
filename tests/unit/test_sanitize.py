"""Unit tests for filename splitting, context slugifying, and Windows validation."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from autosmartrename.core.enums import ExtensionMode, IssueCode, SlugStyle
from autosmartrename.core.sanitize import slugify_context, split_filename, validate_target_path

if TYPE_CHECKING:
    from autosmartrename.core.models import FilenameRules


def test_split_filename_handles_last_all_and_dotfiles() -> None:
    assert split_filename("archive.tar.gz", ExtensionMode.LAST) == ("archive.tar", ".gz")
    assert split_filename("archive.tar.gz", ExtensionMode.ALL) == ("archive", ".tar.gz")
    assert split_filename(".gitignore", ExtensionMode.LAST) == (".gitignore", "")
    assert split_filename(".gitignore", ExtensionMode.ALL) == (".gitignore", "")
    assert split_filename(".env.local", ExtensionMode.ALL) == (".env", ".local")
    assert split_filename("README", ExtensionMode.LAST) == ("README", "")


def test_slugify_context_styles_and_illegal_chars(windows_rules: FilenameRules) -> None:
    raw = "Demo: Project / Landing-Page?"
    assert slugify_context(raw, SlugStyle.SNAKE, windows_rules) == "Demo_Project_Landing_Page"
    assert slugify_context(raw, SlugStyle.KEBAB, windows_rules) == "Demo-Project-Landing-Page"
    assert slugify_context(raw, SlugStyle.PRESERVE, windows_rules) == "Demo Project Landing-Page"


def test_validate_target_path_catches_windows_violations(windows_rules: FilenameRules) -> None:
    parent = Path("C:/work")
    illegal = validate_target_path(parent / "bad:name.txt", "bad:name", windows_rules)
    assert any(issue.code == IssueCode.ILLEGAL_CHARACTERS for issue in illegal)

    ctrl = validate_target_path(parent / "a\x01b.txt", "a\x01b", windows_rules)
    assert any(issue.code == IssueCode.CONTROL_CHARACTERS for issue in ctrl)

    trailing = validate_target_path(parent / "file ", "file ", windows_rules)
    assert any(issue.code == IssueCode.TRAILING_DOT_OR_SPACE for issue in trailing)

    reserved = validate_target_path(parent / "con.png", "con", windows_rules)
    assert any(issue.code == IssueCode.RESERVED_NAME for issue in reserved)

    long_target = Path("C:/" + ("a" * 260) + ".txt")
    too_long = validate_target_path(long_target, "a" * 260, windows_rules)
    assert any(issue.code == IssueCode.PATH_TOO_LONG for issue in too_long)
