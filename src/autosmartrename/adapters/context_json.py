"""Pydantic v2 JSON context parser, template serializer, and JSON Schema exporter."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from autosmartrename.config.constants import CONTEXT_SCHEMA_REF, CONTEXT_SCHEMA_VERSION
from autosmartrename.core.enums import ContextMode
from autosmartrename.core.models import ContextData
from autosmartrename.errors import ContextFileError, ErrorCode

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path


class KeyedContextDocument(BaseModel):
    """Keyed JSON context contract mapping filenames or stems to semantic labels."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_ref: str | None = Field(default=None, alias="$schema")
    version: Literal[1]
    mode: Literal["keyed"]
    entries: dict[str, str]


class PositionalContextDocument(BaseModel):
    """Positional JSON context contract matching sorted files by list order."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_ref: str | None = Field(default=None, alias="$schema")
    version: Literal[1]
    mode: Literal["positional"]
    entries: list[str]


ContextDocumentUnion = Annotated[
    KeyedContextDocument | PositionalContextDocument,
    Field(discriminator="mode"),
]

_CONTEXT_ADAPTER: TypeAdapter[KeyedContextDocument | PositionalContextDocument] = TypeAdapter(
    ContextDocumentUnion
)


def _format_validation_error(exc: ValidationError) -> str:
    first = exc.errors()[0] if exc.errors() else None
    if first is None:
        return "Schema validation failed."
    loc = ".".join(str(part) for part in first.get("loc", ()))
    msg = str(first.get("msg", "Invalid field"))
    return f"{loc}: {msg}" if loc else msg


class ContextJsonAdapter:
    """Implements ContextLoaderPort over Pydantic v2 JSON models."""

    def load_file(self, path: Path) -> ContextData:
        """Read, parse, and validate a JSON context file."""
        if not path.exists():
            raise ContextFileError(
                ErrorCode.CONTEXT_FILE_NOT_FOUND,
                f"Context file not found: {path}",
                details={"path": str(path)},
            )
        try:
            raw_text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ContextFileError(
                ErrorCode.CONTEXT_READ_FAILED,
                str(exc),
                details={"path": str(path)},
            ) from exc

        try:
            decoded = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ContextFileError(
                ErrorCode.CONTEXT_INVALID_JSON,
                exc.msg,
                details={"line": exc.lineno, "column": exc.colno, "reason": exc.msg},
            ) from exc

        if isinstance(decoded, dict):
            raw_version = decoded.get("version")
            if raw_version is not None and raw_version != CONTEXT_SCHEMA_VERSION:
                raise ContextFileError(
                    ErrorCode.CONTEXT_UNSUPPORTED_VERSION,
                    f"Unsupported context schema version: {raw_version}",
                    details={"version": str(raw_version)},
                )

        try:
            document = _CONTEXT_ADAPTER.validate_python(decoded)
        except ValidationError as exc:
            raise ContextFileError(
                ErrorCode.CONTEXT_INVALID_SCHEMA,
                _format_validation_error(exc),
                details={"reason": _format_validation_error(exc)},
            ) from exc

        if isinstance(document, KeyedContextDocument):
            return ContextData(
                mode=ContextMode.KEYED,
                keyed_entries=tuple(document.entries.items()),
                source_path=path,
            )
        return ContextData(
            mode=ContextMode.POSITIONAL,
            positional_entries=tuple(document.entries),
            source_path=path,
        )

    def serialize_keyed_template(self, filenames: Sequence[str]) -> str:
        """Serialize a keyed JSON template pre-populated with empty strings."""
        payload = {
            "$schema": CONTEXT_SCHEMA_REF,
            "version": CONTEXT_SCHEMA_VERSION,
            "mode": ContextMode.KEYED.value,
            "entries": dict.fromkeys(filenames, ""),
        }
        return f"{json.dumps(payload, indent=2, ensure_ascii=False)}\n"

    def export_schema_json(self) -> str:
        """Generate the JSON Schema string from the Pydantic union model."""
        schema = _CONTEXT_ADAPTER.json_schema(by_alias=True)
        return f"{json.dumps(schema, indent=2, ensure_ascii=False)}\n"
