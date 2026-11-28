"""Typed domain and application error hierarchy."""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping


class ErrorCode(StrEnum):
    """Machine-readable error codes mapped to UI text in the presentation layer."""

    CONFIG_INVALID_TOML = "config_invalid_toml"
    CONFIG_VALIDATION_FAILED = "config_validation_failed"
    CONFIG_SAVE_FAILED = "config_save_failed"

    CONTEXT_FILE_NOT_FOUND = "context_file_not_found"
    CONTEXT_READ_FAILED = "context_read_failed"
    CONTEXT_INVALID_JSON = "context_invalid_json"
    CONTEXT_UNSUPPORTED_VERSION = "context_unsupported_version"
    CONTEXT_INVALID_SCHEMA = "context_invalid_schema"
    CONTEXT_AMBIGUOUS_KEYS = "context_ambiguous_keys"
    CONTEXT_TEMPLATE_WRITE_FAILED = "context_template_write_failed"

    PLAN_NOT_APPLICABLE = "plan_not_applicable"
    PLAN_EMPTY = "plan_empty"
    PLAN_ALREADY_APPLIED = "plan_already_applied"
    PLAN_INVALID_OPTIONS = "plan_invalid_options"

    EXECUTION_RENAME_FAILED = "execution_rename_failed"
    EXECUTION_ROLLBACK_FAILED = "execution_rollback_failed"
    EXECUTION_JOURNAL_FAILED = "execution_journal_failed"
    UNDO_NOTHING_AVAILABLE = "undo_nothing_available"
    UNDO_TARGET_MISSING = "undo_target_missing"
    UNDO_SOURCE_OCCUPIED = "undo_source_occupied"

    SHELL_REGISTRY_FAILED = "shell_registry_failed"
    IPC_SEND_FAILED = "ipc_send_failed"

    UPDATE_CHECK_FAILED = "update_check_failed"
    UPDATE_INSTALL_FAILED = "update_install_failed"


class AsrError(Exception):
    """Base application exception carrying a stable error code and diagnostic details."""

    def __init__(
        self,
        code: ErrorCode,
        message: str = "",
        *,
        details: Mapping[str, str | int] | None = None,
    ) -> None:
        self.code = code
        self.details: dict[str, str | int] = dict(details) if details is not None else {}
        super().__init__(message or code.value)


class ConfigError(AsrError):
    """Raised when configuration loading, validation, or persistence fails."""


class ContextFileError(AsrError):
    """Raised when a JSON context file cannot be read or fails contract validation."""


class PlanError(AsrError):
    """Raised when a rename plan cannot be built or is invalid for execution."""


class ExecutionError(AsrError):
    """Raised when applying, rolling back, journaling, or undoing renames fails."""


class ShellIntegrationError(AsrError):
    """Raised when Windows shell registration or unregistration fails."""


class UpdateError(AsrError):
    """Raised when checking, downloading, or launching an application update fails."""
