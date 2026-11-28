# Auto Smart Renaming

**Deterministic batch file renaming for Windows Explorer with live dry-run preview, atomic rollback/undo, and JSON semantic context mapping.**

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-blue.svg)](pyproject.toml)
[![Platform: Windows 11](https://img.shields.io/badge/Platform-Windows%2011-0078D4.svg)](installer/installer.iss)

Created by **Fadhiilah Ahmad Zikri**.

---

## Features

- **Native Windows 11 Integration:**
  - Classic Explorer context menu and modern Windows 11 right-click entry (`asr_shell_ext.dll` IExplorerCommand COM handler via Sparse MSIX package)
  - **Send To** multi-file shortcut forwarding (`SendTo\Auto Smart Renaming.lnk`)
  - Windows **Share** sheet ShareTarget activation
  - Multi-selection batch coalescing over Windows named pipes so dozens of selected files open together in one single window
- **Preview-First Safety:**
  - Live three-column dry-run table (`Original`, `New name`, `State`) before touching a single file
  - Deterministic Windows filename sanitization, cycle/temp-step collision planning, and atomic transaction journaling with `Ctrl+Z` / one-click Undo
- **Flexible Renaming & Progressive UI:**
  - Prefix, suffix, case conversion, extension mode (`Last` / `All`), optional original stem removal, and clean numeric stepper (`Start`, `Step`, `Width`) with increment/decrement counters
  - Optional progressive JSON context drop zone supporting positional arrays and per-filename keyed maps, plus instant template generation opening in your editor (`code`, `zed`, Notepad)
  - Separate **Advanced Options & Presets** window with persistent TOML presets and light/dark/system theme tokens
- **Automatic Release Updates:**
  - Non-blocking background check against GitHub Releases (silent when offline), optional startup check toggle, SHA-256 installer verification, and one-click upgrade launch

## Installation (Windows)

Download the latest signed/verified setup executable (`AutoSmartRenaming-Setup-<version>.exe`) and its `.sha256` checksum from [GitHub Releases](https://github.com/fadhiilahahmadzikri/auto-smart-renaming/releases):

```powershell
# Verify SHA-256 before running
Get-FileHash .\AutoSmartRenaming-Setup-0.2.0.exe -Algorithm SHA256
```

Per-user installation (`%LOCALAPPDATA%\Programs\Auto Smart Renaming`) requires zero administrator elevation and automatically registers Explorer context menu, Send To, and Windows Share integration.

## Development & Build

### Prerequisites

- Windows 11 x64
- Python 3.12+ and [uv](https://docs.astral.sh/uv/)
- Rust toolchain (`cargo`) for `native/asr_shell_ext`
- [Inno Setup 6](https://jrsoftware.org/isinfo.php) for producing `AutoSmartRenaming-Setup-*.exe`

### Setup & Verification

```powershell
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run lint-imports
uv run pytest -q --benchmark-disable
```

### Build & Local Reinstall

```powershell
# Compile Rust COM shell DLL, run checks, freeze with PyInstaller, and build Inno Setup installer
.\scripts\build.ps1

# Verify install/uninstall lifecycle cleanly
.\scripts\smoke_install.ps1

# Upgrade or cleanly reinstall locally from the built installer
.\scripts\reinstall.ps1

# Remove all Auto Smart Renaming files, registry entries, Sparse MSIX package, and local state
.\scripts\clean_asr.ps1
```

## Architecture

Follows strict **Feature-First Clean Architecture** verified by `importlinter` contracts (`pyproject.toml`):

- `src/autosmartrename/core/` — Pure deterministic domain models, sanitization, conflict planning, execution DAG, ports, and SemVer update checks (zero I/O or UI imports)
- `src/autosmartrename/services/` — Application use cases (`RenameService`, `UndoService`, `ContextService`, `UpdateService`)
- `src/autosmartrename/adapters/` — OS filesystem, TOML settings, JSON journal, named-pipe IPC, Windows shell/editor/URL adapters, and HTTPS GitHub updater
- `src/autosmartrename/ui/` — PyQt6 preview window, presenter, theme tokens, vector icons, and modular widgets
- `native/asr_shell_ext/` — Native Rust x64 COM `IExplorerCommand` + `IShellExtInit` shell extension DLL

Architecture blueprints and JSON schemas live in [`docs/`](docs/).

## License

Licensed under the [GNU General Public License v3.0 or later](LICENSE).
