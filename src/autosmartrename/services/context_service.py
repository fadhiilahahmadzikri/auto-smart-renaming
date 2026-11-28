"""Semantic context loading and template generation use cases."""

from __future__ import annotations

from typing import TYPE_CHECKING

from autosmartrename.errors import ContextFileError, ErrorCode

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from autosmartrename.core.models import ContextData
    from autosmartrename.core.ports import ContextLoaderPort, FileSystemPort


class ContextService:
    """Use cases for validating context files and writing keyed templates."""

    def __init__(self, loader: ContextLoaderPort, fs: FileSystemPort) -> None:
        self._loader = loader
        self._fs = fs

    def load_context(self, path: Path) -> ContextData:
        """Load and schema-validate a JSON context file."""
        return self._loader.load_file(path)

    def generate_template(self, target_path: Path, files: Sequence[Path]) -> Path:
        """Write an empty keyed context template pre-filled with selected filenames."""
        filenames = [file_path.name for file_path in files]
        content = self._loader.serialize_keyed_template(filenames)
        try:
            self._fs.write_text(target_path, content)
        except OSError as exc:
            raise ContextFileError(
                ErrorCode.CONTEXT_TEMPLATE_WRITE_FAILED,
                str(exc),
                details={"path": str(target_path)},
            ) from exc
        return target_path

    def export_schema(self) -> str:
        """Return the generated JSON Schema document string."""
        return self._loader.export_schema_json()
