"""Canonical domain enumerations with zero external dependencies."""

from __future__ import annotations

from enum import StrEnum


class Direction(StrEnum):
    """Counter progression direction."""

    INCREMENT = "increment"
    DECREMENT = "decrement"


class CounterPosition(StrEnum):
    """Position of the counter segment relative to the original file stem."""

    BEFORE_STEM = "before_stem"
    AFTER_STEM = "after_stem"


class ContextPlacement(StrEnum):
    """Slot where optional JSON context is inserted."""

    AFTER_PREFIX = "after_prefix"
    BEFORE_SUFFIX = "before_suffix"
    END = "end"


class OrderBy(StrEnum):
    """Deterministic file ordering strategies."""

    NATURAL_NAME = "natural_name"
    MTIME = "mtime"
    CTIME = "ctime"


class ExtensionMode(StrEnum):
    """How file extensions are split from the stem."""

    LAST = "last"
    ALL = "all"


class CaseStyle(StrEnum):
    """Case transformation applied to the composed filename stem."""

    PRESERVE = "preserve"
    LOWER = "lower"
    UPPER = "upper"


class SlugStyle(StrEnum):
    """Normalization style applied to semantic context strings."""

    SNAKE = "snake"
    KEBAB = "kebab"
    PRESERVE = "preserve"


class MissingContextPolicy(StrEnum):
    """Behavior when a context file is active but lacks an entry for a file."""

    WARN = "warn"
    SKIP = "skip"
    BLOCK = "block"


class OnErrorPolicy(StrEnum):
    """Failure handling policy during rename execution."""

    ROLLBACK = "rollback"
    CONTINUE = "continue"


class ThemeMode(StrEnum):
    """Application theme preference."""

    SYSTEM = "system"
    LIGHT = "light"
    DARK = "dark"


class ContextMode(StrEnum):
    """Supported JSON context mapping modes."""

    KEYED = "keyed"
    POSITIONAL = "positional"


class PlanStatus(StrEnum):
    """Validation and readiness state for a single planned file row."""

    OK = "ok"
    UNCHANGED = "unchanged"
    CONFLICT = "conflict"
    INVALID = "invalid"
    MISSING_CONTEXT = "missing_context"


class IssueCode(StrEnum):
    """Machine-readable diagnostic codes attached to plan rows and plan warnings."""

    ILLEGAL_CHARACTERS = "illegal_characters"
    CONTROL_CHARACTERS = "control_characters"
    TRAILING_DOT_OR_SPACE = "trailing_dot_or_space"
    RESERVED_NAME = "reserved_name"
    PATH_TOO_LONG = "path_too_long"
    EMPTY_FILENAME = "empty_filename"
    NEGATIVE_COUNTER = "negative_counter"
    INVALID_COUNTER_STEP = "invalid_counter_step"
    DUPLICATE_TARGET = "duplicate_target"
    TARGET_ALREADY_EXISTS = "target_already_exists"
    MISSING_CONTEXT = "missing_context"
    AMBIGUOUS_CONTEXT_KEY = "ambiguous_context_key"
    CONTEXT_LENGTH_MISMATCH = "context_length_mismatch"


class JournalStatus(StrEnum):
    """Lifecycle states of a rename batch recorded in the journal."""

    PENDING = "pending"
    APPLIED = "applied"
    ROLLED_BACK = "rolled_back"
    PARTIAL = "partial"
    UNDONE = "undone"
