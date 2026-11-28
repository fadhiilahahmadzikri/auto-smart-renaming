"""Domain-owned boundary protocols implemented by infrastructure adapters."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from autosmartrename.core.enums import JournalStatus
    from autosmartrename.core.models import (
        AppPolicy,
        ContextData,
        FileEntry,
        JournalBatch,
        ReleaseAssetInfo,
        RenameOptions,
        RenamePair,
        UiOptions,
    )


class FileSystemPort(Protocol):
    """Abstract filesystem operations required by application services."""

    def list_directory_casefolded(self, directory: Path) -> frozenset[str]:
        """List all entry names in directory in casefolded form."""
        ...

    def read_file_entries(self, paths: Sequence[Path]) -> tuple[FileEntry, ...]:
        """Collect file entries with stat timestamps, skipping non-files."""
        ...

    def exists(self, path: Path) -> bool:
        """Return whether a filesystem entry currently exists at path."""
        ...

    def is_file(self, path: Path) -> bool:
        """Return whether path refers to an existing regular file."""
        ...

    def rename(self, source: Path, target: Path) -> None:
        """Rename source to target without overwriting an existing unrelated entry."""
        ...

    def write_text(self, path: Path, content: str) -> None:
        """Write UTF-8 text content to path."""
        ...


class JournalPort(Protocol):
    """Transactional batch history storage for recovery and undo."""

    def record_intent(self, batch: JournalBatch) -> None:
        """Append initial batch intent before touching filesystem entries."""
        ...

    def update_status(
        self,
        batch_id: str,
        status: JournalStatus,
        pairs: tuple[RenamePair, ...] | None = None,
    ) -> None:
        """Update batch lifecycle status and optionally recorded pairs."""
        ...

    def list_batches(self, limit: int | None = None) -> tuple[JournalBatch, ...]:
        """Return recorded batches ordered newest-first."""
        ...

    def latest_undoable(self) -> JournalBatch | None:
        """Return the newest batch eligible for undo, if any."""
        ...


class SettingsPort(Protocol):
    """Layered configuration persistence and named preset management."""

    def load_policy(self) -> tuple[AppPolicy, tuple[str, ...]]:
        """Load effective application policy along with non-fatal diagnostic warnings."""
        ...

    def save_naming_options(self, options: RenameOptions) -> None:
        """Persist last-used naming options to the user configuration file."""
        ...

    def save_ui_options(self, options: UiOptions) -> None:
        """Persist updated UI preferences to the user configuration file."""
        ...

    def save_preset(self, name: str, options: RenameOptions) -> None:
        """Persist or overwrite a named preset in user settings."""
        ...

    def delete_preset(self, name: str) -> None:
        """Remove a named preset from user settings."""
        ...


class ContextLoaderPort(Protocol):
    """JSON semantic context loading, template generation, and schema export."""

    def load_file(self, path: Path) -> ContextData:
        """Read and validate a JSON context file into immutable domain data."""
        ...

    def serialize_keyed_template(self, filenames: Sequence[str]) -> str:
        """Generate a valid empty keyed JSON template for the provided filenames."""
        ...

    def export_schema_json(self) -> str:
        """Export the JSON Schema string generated from the Pydantic contract."""
        ...


class ShellIntegrationPort(Protocol):
    """OS shell context-menu integration lifecycle."""

    def install(self, executable_path: Path) -> None:
        """Register per-user shell entries pointing to executable_path."""
        ...

    def uninstall(self) -> None:
        """Remove registered per-user shell entries cleanly."""
        ...

    def is_installed(self) -> bool:
        """Return whether the per-user shell integration is currently registered."""
        ...


class EditorOpenerPort(Protocol):
    """Open a generated text/JSON file in the user's code or text editor."""

    def open_file(self, path: Path) -> str | None:
        """Open path asynchronously and return editor display name, or None if unavailable."""
        ...


class UrlOpenerPort(Protocol):
    """Open an external web URL in the default desktop browser."""

    def open_url(self, url: str) -> bool:
        """Open url cleanly in the OS browser and return True on launch."""
        ...


class UpdateClientPort(Protocol):
    """Remote release lookup, verified installer download, and detached launch."""

    def fetch_latest_release(self) -> ReleaseAssetInfo | None:
        """Return latest release metadata, or None when no release is published."""
        ...

    def download_and_verify_installer(self, release: ReleaseAssetInfo, dest_dir: Path) -> Path:
        """Download the installer + checksum, verify SHA-256, and return installer path."""
        ...

    def launch_installer(self, installer_path: Path) -> None:
        """Launch the verified installer detached so the app can exit cleanly."""
        ...
