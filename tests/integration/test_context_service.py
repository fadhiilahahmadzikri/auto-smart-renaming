"""Integration tests for JSON context loading, validation, template generation, and schema."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from autosmartrename.adapters.context_json import ContextJsonAdapter
from autosmartrename.adapters.filesystem import OsFileSystemAdapter
from autosmartrename.core.enums import ContextMode
from autosmartrename.errors import ContextFileError, ErrorCode
from autosmartrename.services.context_service import ContextService

if TYPE_CHECKING:
    from pathlib import Path


def test_load_keyed_and_positional_fixtures(fixtures_dir: Path) -> None:
    service = ContextService(ContextJsonAdapter(), OsFileSystemAdapter())

    keyed = service.load_context(fixtures_dir / "sample_keyed.json")
    assert keyed.mode == ContextMode.KEYED
    assert dict(keyed.keyed_entries)["IMG_0042.png"] == "demo project landing page"

    positional = service.load_context(fixtures_dir / "sample_positional.json")
    assert positional.mode == ContextMode.POSITIONAL
    assert positional.positional_entries == ("demo project landing page", "login flow error state")


def test_invalid_json_version_and_schema_produce_typed_errors(
    tmp_path: Path, fixtures_dir: Path
) -> None:
    service = ContextService(ContextJsonAdapter(), OsFileSystemAdapter())

    with pytest.raises(ContextFileError) as syntax_err:
        service.load_context(fixtures_dir / "invalid_syntax.json")
    assert syntax_err.value.code == ErrorCode.CONTEXT_INVALID_JSON
    assert int(syntax_err.value.details["line"]) >= 1

    bad_version = tmp_path / "v2.json"
    bad_version.write_text('{"version": 99, "mode": "keyed", "entries": {}}', encoding="utf-8")
    with pytest.raises(ContextFileError) as ver_err:
        service.load_context(bad_version)
    assert ver_err.value.code == ErrorCode.CONTEXT_UNSUPPORTED_VERSION

    bad_schema = tmp_path / "extra.json"
    bad_schema.write_text(
        '{"version": 1, "mode": "keyed", "entries": {}, "unexpected": true}',
        encoding="utf-8",
    )
    with pytest.raises(ContextFileError) as schema_err:
        service.load_context(bad_schema)
    assert schema_err.value.code == ErrorCode.CONTEXT_INVALID_SCHEMA


def test_generate_template_roundtrip_and_schema_export(tmp_path: Path) -> None:
    service = ContextService(ContextJsonAdapter(), OsFileSystemAdapter())
    target = tmp_path / "context.json"
    service.generate_template(target, [tmp_path / "a.png", tmp_path / "b.png"])

    loaded = service.load_context(target)
    assert loaded.mode == ContextMode.KEYED
    assert dict(loaded.keyed_entries) == {"a.png": "", "b.png": ""}

    schema_doc = json.loads(service.export_schema())
    assert "$defs" in schema_doc or "oneOf" in schema_doc or "anyOf" in schema_doc
