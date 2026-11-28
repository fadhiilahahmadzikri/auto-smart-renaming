"""Render build/version_info.txt from pyproject.toml and installer/version_info.txt.tmpl."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

from autosmartrename.meta import resolve_app_identity

_VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)")
_COMPANY_NAME = "Fadhiilah Ahmad Zikri"
_COPYRIGHT = "Copyright (C) 2026 Fadhiilah Ahmad Zikri"


def main() -> int:
    """Populate Windows version resource tokens from pyproject.toml."""
    repo_root = Path(__file__).resolve().parent.parent
    pyproject_data = tomllib.loads((repo_root / "pyproject.toml").read_text(encoding="utf-8"))
    version_str = str(pyproject_data["project"]["version"])
    match = _VERSION_RE.match(version_str)
    if match is None:
        raise ValueError(f"Project version '{version_str}' must start with MAJOR.MINOR.PATCH")

    major, minor, patch = match.groups()
    identity = resolve_app_identity()

    template_path = repo_root / "installer" / "version_info.txt.tmpl"
    template_text = template_path.read_text(encoding="utf-8")
    replacements = {
        "@MAJOR@": major,
        "@MINOR@": minor,
        "@PATCH@": patch,
        "@VERSION@": version_str,
        "@NAME@": identity.display_name,
        "@COMPANY@": _COMPANY_NAME,
        "@COPYRIGHT@": _COPYRIGHT,
    }
    rendered = template_text
    for token, value in replacements.items():
        rendered = rendered.replace(token, value)

    out_path = repo_root / "build" / "version_info.txt"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(rendered, encoding="utf-8")
    print(f"Wrote {out_path} ({version_str})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
