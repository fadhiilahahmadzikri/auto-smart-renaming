"""Immutable domain value objects, options, plan structures, and journal records."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from autosmartrename.core.enums import (
    CaseStyle,
    ContextMode,
    ContextPlacement,
    CounterPosition,
    Direction,
    ExtensionMode,
    IssueCode,
    JournalStatus,
    MissingContextPolicy,
    OnErrorPolicy,
    OrderBy,
    PlanStatus,
    SlugStyle,
    ThemeMode,
)

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path


@dataclass(frozen=True, slots=True)
class FilenameRules:
    """OS-specific filename validity constraints injected into the pure domain."""

    illegal_chars: frozenset[str]
    control_char_max: int
    reserved_device_names: frozenset[str]
    max_path_length: int
    long_path_prefix: str
    allow_long_paths: bool
    temp_prefix: str


@dataclass(frozen=True, slots=True)
class FileEntry:
    """Input file path along with pre-fetched timestamps for deterministic sorting."""

    path: Path
    mtime_ns: int = 0
    ctime_ns: int = 0
    manual_name: str | None = None


@dataclass(frozen=True, slots=True)
class CounterOptions:
    """Counter configuration for sequential numbering."""

    enabled: bool = False
    direction: Direction = Direction.INCREMENT
    start: int = 1
    step: int = 1
    width: int = 3
    position: CounterPosition = CounterPosition.AFTER_STEM
    allow_negative: bool = False


@dataclass(frozen=True, slots=True)
class ContextOptions:
    """Options controlling optional JSON context insertion and missing-entry policy."""

    placement: ContextPlacement = ContextPlacement.END
    slug_style: SlugStyle = SlugStyle.SNAKE
    on_missing: MissingContextPolicy = MissingContextPolicy.WARN


@dataclass(frozen=True, slots=True)
class RenameOptions:
    """Complete rule specification for building target filenames."""

    prefix: str = ""
    suffix: str = ""
    separator: str = "_"
    case_style: CaseStyle = CaseStyle.PRESERVE
    keep_original_stem: bool = True
    order_by: OrderBy = OrderBy.NATURAL_NAME
    extension_mode: ExtensionMode = ExtensionMode.LAST
    counter: CounterOptions = CounterOptions()
    context: ContextOptions = ContextOptions()


@dataclass(frozen=True, slots=True)
class SafetyOptions:
    """Execution safety policy."""

    allow_overwrite: bool = False
    on_error: OnErrorPolicy = OnErrorPolicy.ROLLBACK
    max_path_length: int = 259
    allow_long_paths: bool = False
    undo_history: int = 20


@dataclass(frozen=True, slots=True)
class PerformanceOptions:
    """Runtime performance and debouncing thresholds."""

    async_threshold: int = 2000
    preview_debounce_ms: int = 150
    ipc_batch_debounce_ms: int = 300
    progress_throttle_ms: int = 50


@dataclass(frozen=True, slots=True)
class UiOptions:
    """User interface behavior preferences."""

    theme: ThemeMode = ThemeMode.SYSTEM
    remember_last_rules: bool = True
    check_updates_on_startup: bool = True


@dataclass(frozen=True, slots=True)
class ReleaseAssetInfo:
    """Metadata describing a published GitHub installer release."""

    version: str
    tag_name: str
    release_url: str
    installer_name: str
    installer_url: str
    checksum_url: str
    notes: str = ""


@dataclass(frozen=True, slots=True)
class UpdateCheckResult:
    """Comparison between running version and latest available GitHub release."""

    current_version: str
    is_update_available: bool
    latest_release: ReleaseAssetInfo | None = None


@dataclass(frozen=True, slots=True)
class AppPolicy:
    """Aggregated validated application configuration and user presets."""

    naming: RenameOptions
    safety: SafetyOptions
    performance: PerformanceOptions
    ui: UiOptions
    presets: Mapping[str, RenameOptions]


@dataclass(frozen=True, slots=True)
class ContextData:
    """Immutable semantic context payload parsed from a JSON context file."""

    mode: ContextMode
    keyed_entries: tuple[tuple[str, str], ...] = ()
    positional_entries: tuple[str, ...] = ()
    source_path: Path | None = None


@dataclass(frozen=True, slots=True)
class Issue:
    """Validation or conflict finding attached to a planned file item."""

    code: IssueCode
    detail: str = ""


@dataclass(frozen=True, slots=True)
class PlanWarning:
    """Plan-wide non-blocking or summary warning."""

    code: IssueCode
    detail: str = ""


@dataclass(frozen=True, slots=True)
class RenamePlanItem:
    """Single row of a dry-run or executable rename plan."""

    source: Path
    target: Path | None
    status: PlanStatus
    issues: tuple[Issue, ...] = ()
    context_used: str | None = None
    is_manual: bool = False

    @property
    def will_rename(self) -> bool:
        """Whether this row represents an actual valid rename operation."""
        return (
            self.target is not None
            and not exact_same_path(self.target, self.source)
            and self.status in {PlanStatus.OK, PlanStatus.MISSING_CONTEXT}
        )


def exact_same_path(first: Path, second: Path) -> bool:
    """Compare two paths preserving exact case of every component (even on Windows)."""
    return first.parts == second.parts


@dataclass(frozen=True, slots=True)
class RenamePlan:
    """Complete deterministic plan produced by the pure planner."""

    items: tuple[RenamePlanItem, ...]
    warnings: tuple[PlanWarning, ...] = ()

    @property
    def is_applicable(self) -> bool:
        """True when no blocking conflict or invalid row exists and at least one file renames."""
        has_blocking = any(
            item.status in {PlanStatus.CONFLICT, PlanStatus.INVALID} for item in self.items
        )
        return not has_blocking and any(item.will_rename for item in self.items)

    @property
    def actionable_items(self) -> tuple[RenamePlanItem, ...]:
        """All rows whose target differs from source and are allowed to execute."""
        return tuple(item for item in self.items if item.will_rename)


@dataclass(frozen=True, slots=True)
class RenamePair:
    """Persisted rename mapping from original path to final path."""

    old_path: Path
    new_path: Path


@dataclass(frozen=True, slots=True)
class JournalBatch:
    """One recorded batch operation in the undo journal."""

    batch_id: str
    timestamp_iso: str
    status: JournalStatus
    pairs: tuple[RenamePair, ...]


@dataclass(frozen=True, slots=True)
class RenameStep:
    """Atomic single rename step emitted by execution cycle resolution."""

    source: Path
    target: Path
    is_temp_hop: bool = False


@dataclass(frozen=True, slots=True)
class ApplyResult:
    """Outcome summary returned after executing a rename plan."""

    batch_id: str
    applied_count: int
    skipped_count: int
    applied_pairs: tuple[RenamePair, ...] = ()
    failed_pairs: tuple[tuple[Path, str], ...] = ()
    rolled_back: bool = False


@dataclass(frozen=True, slots=True)
class UndoResult:
    """Outcome summary returned after undoing the latest batch."""

    batch_id: str
    restored_count: int
    restored_pairs: tuple[RenamePair, ...] = ()
