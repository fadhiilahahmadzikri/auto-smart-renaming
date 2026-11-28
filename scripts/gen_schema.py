"""Generate docs/context.schema.json from the authoritative Pydantic context contract."""

from __future__ import annotations

from pathlib import Path

from autosmartrename.adapters.context_json import ContextJsonAdapter


def main() -> int:
    """Write formatted JSON Schema to docs/context.schema.json."""
    repo_root = Path(__file__).resolve().parent.parent
    output_path = repo_root / "docs" / "context.schema.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    schema_json = ContextJsonAdapter().export_schema_json()
    output_path.write_text(schema_json, encoding="utf-8")
    print(f"Wrote {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
