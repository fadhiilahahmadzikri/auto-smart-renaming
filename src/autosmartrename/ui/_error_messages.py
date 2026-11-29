"""Formatting helpers mapping domain errors, issues, and plan warnings to UI text."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QCoreApplication

from autosmartrename.core.enums import IssueCode
from autosmartrename.errors import AsrError, ConfigError, ErrorCode

if TYPE_CHECKING:
    from autosmartrename.core.models import Issue, PlanWarning


def _tr(text: str) -> str:
    return QCoreApplication.translate("AutoSmartRenaming", text)


def format_issue_message(issue: Issue) -> str:
    """Format a domain Issue object into concise human-readable text."""
    mapping = {
        IssueCode.ILLEGAL_CHARACTERS: _tr("Illegal characters"),
        IssueCode.CONTROL_CHARACTERS: _tr("Control characters"),
        IssueCode.TRAILING_DOT_OR_SPACE: _tr("Ends with dot or space"),
        IssueCode.RESERVED_NAME: _tr("Reserved Windows device name"),
        IssueCode.PATH_TOO_LONG: _tr("Path exceeds max length"),
        IssueCode.EMPTY_FILENAME: _tr("Resulting filename is empty"),
        IssueCode.NEGATIVE_COUNTER: _tr("Counter becomes negative"),
        IssueCode.INVALID_COUNTER_STEP: _tr("Counter step must be positive"),
        IssueCode.DUPLICATE_TARGET: _tr("Duplicate target in batch"),
        IssueCode.TARGET_ALREADY_EXISTS: _tr("Target already exists on disk"),
        IssueCode.MISSING_CONTEXT: _tr("No context entry for file"),
        IssueCode.AMBIGUOUS_CONTEXT_KEY: _tr("Ambiguous context key"),
        IssueCode.CONTEXT_LENGTH_MISMATCH: _tr("Context entry count mismatch"),
    }
    label = mapping[issue.code]
    return f"{label}: {issue.detail}" if issue.detail else label


def format_warning_message(warning: PlanWarning) -> str:
    """Format a plan-level warning into UI status text."""
    if warning.code == IssueCode.CONTEXT_LENGTH_MISMATCH and ":" in warning.detail:
        entries_n, files_n = warning.detail.split(":", 1)
        return _tr(f"Positional context has {entries_n} entries for {files_n} files.")
    return warning.code.value


def format_error_message(exc: AsrError) -> str:
    """Format typed application errors cleanly for banners and inline notices."""
    code = exc.code
    details = exc.details
    if code == ErrorCode.CONTEXT_INVALID_JSON:
        return _tr(
            f"Invalid JSON at line {details.get('line', '?')}, "
            f"column {details.get('column', '?')}: {details.get('reason', '')}"
        )
    if code == ErrorCode.CONTEXT_UNSUPPORTED_VERSION:
        return _tr(
            f"Unsupported context version '{details.get('version', '?')}'. Expected version 1."
        )
    if code == ErrorCode.CONTEXT_INVALID_SCHEMA:
        return _tr(f"Invalid context schema: {details.get('reason', '')}")
    if code == ErrorCode.EXECUTION_RENAME_FAILED:
        return _tr(
            f"Rename failed and batch was rolled back ({details.get('source', '')}: "
            f"{details.get('reason', '')})."
        )
    simple_messages = {
        ErrorCode.CONTEXT_FILE_NOT_FOUND: _tr("Context file could not be found."),
        ErrorCode.CONTEXT_READ_FAILED: _tr("Could not read context file."),
        ErrorCode.CONTEXT_TEMPLATE_WRITE_FAILED: _tr("Could not write context template."),
        ErrorCode.PLAN_EMPTY: _tr("No files will change."),
        ErrorCode.PLAN_NOT_APPLICABLE: _tr("Resolve conflicts or invalid rows first."),
        ErrorCode.PLAN_ALREADY_APPLIED: _tr("This rename batch was already applied."),
        ErrorCode.UNDO_NOTHING_AVAILABLE: _tr("No completed batch available to undo."),
        ErrorCode.UNDO_TARGET_MISSING: _tr(
            f"Cannot undo: file missing at {details.get('path', '')}"
        ),
        ErrorCode.UNDO_SOURCE_OCCUPIED: _tr(
            f"Cannot undo: original name occupied at {details.get('path', '')}"
        ),
        ErrorCode.CONFIG_INVALID_TOML: _tr(
            "User settings TOML is invalid; using packaged defaults."
        ),
        ErrorCode.CONFIG_VALIDATION_FAILED: _tr(
            "User settings failed validation; using packaged defaults."
        ),
        ErrorCode.CONFIG_SAVE_FAILED: _tr("Could not save user settings."),
        ErrorCode.UPDATE_CHECK_FAILED: _tr("Could not check GitHub Releases for updates."),
        ErrorCode.UPDATE_INSTALL_FAILED: _tr(
            f"Failed to prepare update installer: {details.get('reason', str(exc))}"
        ),
    }
    return simple_messages.get(code, str(exc))


def format_config_warning_message(code_value: str) -> str:
    """Format a startup config warning string from an error code token."""
    try:
        return format_error_message(ConfigError(ErrorCode(code_value)))
    except ValueError:
        return code_value
