<div align="center">

<img src="docs/assets/app-icon.png" alt="Auto Smart Renaming application icon" width="88" height="88" />

# Auto Smart Renaming

**Fast, preview-first batch file renamer for Windows 11 with native Explorer context menu integration, atomic undo, JSON semantic mapping, and verified auto-updates.**

[![Release](https://img.shields.io/github/v/release/fadhiilahahmadzikri/auto-smart-renaming?color=155EEF&label=Release)](https://github.com/fadhiilahahmadzikri/auto-smart-renaming/releases/latest)
[![Build & Smoke CI](https://github.com/fadhiilahahmadzikri/auto-smart-renaming/actions/workflows/release.yml/badge.svg)](https://github.com/fadhiilahahmadzikri/auto-smart-renaming/actions/workflows/release.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Platform: Windows 11](https://img.shields.io/badge/Platform-Windows%2011%20x64-0078D4.svg)](installer/installer.iss)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg)](pyproject.toml)
[![Rust COM](https://img.shields.io/badge/Rust-COM%20Shell%20DLL-DEA584.svg)](native/asr_shell_ext/Cargo.toml)

Created by **Fadhiilah Ahmad Zikri**

<br />

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/preview-dark.png" />
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/preview-light.png" />
  <img src="docs/assets/preview-dark.png" alt="Auto Smart Renaming main dry-run preview window in Windows 11" width="820" />
</picture>

</div>

---

## Overview

**Auto Smart Renaming** is a lightweight desktop utility for Windows 11 engineered for safe, deterministic bulk file renaming. Select one or dozens of files directly from Windows Explorer, inspect every new filename in a live three-column dry-run table before modifying a single byte on disk, and roll back any completed batch in one click (`Ctrl+Z`).

## Key Capabilities

### Windows 11 Explorer, Send To & Share Integration
- **Modern Top-Level Context Menu & Classic Menu:** Native x64 Rust COM handler (`asr_shell_ext.dll` implementing `IExplorerCommand` + `IShellExtInit`) packaged with Sparse MSIX metadata and custom crisp icon resources (`resources.pri`).
- **Send To & Share Target:** Pre-configured `SendTo\Auto Smart Renaming.lnk` forwarding and native WinRT Windows **Share** sheet integration.
- **Named-Pipe Multi-Selection Coalescing:** Selecting multiple files in Explorer launches one single preview window containing the entire batch rather than spawning duplicate processes.

### Preview-First Safety & Deterministic Conflict Resolution
- **Live 3-Column Dry-Run Table:** Displays `Original`, `New name`, and validation `State` (`OK`, `Unchanged`, `Conflict`, `Invalid`, `Missing context`) cleanly prior to execution.
- **Collision-Free Execution DAG:** Detects self-swaps, filename cycles, Windows reserved names (`CON`, `NUL`, `PRN`), illegal characters, and max-path rules cleanly via multi-step temporary renames.
- **Atomic Journal Undo:** Every batch writes an execution journal allowing deterministic one-click or `Ctrl+Z` restoration.

### Progressive Controls & JSON Semantic Mapping
- **Clean Rule Bar:** Configure prefix, suffix, increment/decrement counters with vector `-` / `+` numeric steppers (`Start`, `Step`, `Width`), and conditional `Counter position` (`After stem` / `Before stem`) that automatically hides when `Keep original stem` is unchecked.
- **Direct Inline Conflict Editing:** Double-click, press `F2`, right-click, or click the inline pencil icon on any **New name** cell to resolve conflicts directly in the preview table with live Windows filename/conflict re-validation and one-click **Reset edits**.
- **JSON Context Drop Zone & Instant Sync:** Drop a positional JSON array or keyed map (`docs/context.schema.json`), or click **Generate template** to open in VS Code, Zed, or Notepad — then edit and save (`Ctrl+S`) for automatic background **Sync** (or click **Sync** / press `F5`) without re-dropping the file.
- **Separate Options & Auto-Updater Window:** Manage sort order, separator, case style, extension handling (`Last` / `All`), TOML presets, and GitHub release checks without cluttering the primary workspace.

<details>
<summary>Preview: Advanced Options, Presets & Auto-Updater Window</summary>

<br />

<div align="center">
  <img src="docs/assets/options-dialog.png" alt="Auto Smart Renaming Advanced Options, Presets, and Updates dialog" width="440" />
</div>

</details>

---

## Download & Installation (Windows 11)

### Quick Install via PowerShell (`irm`)

Install the latest verified release automatically (downloads from GitHub Releases, verifies SHA-256, and registers per-user Explorer context menu + Send To):

```powershell
irm https://raw.githubusercontent.com/fadhiilahahmadzikri/auto-smart-renaming/main/scripts/install.ps1 | iex
```

### Manual Installer Download

Prefer inspecting the binary first? Download `AutoSmartRenaming-Setup-<version>.exe` and its companion `.sha256` file from **[GitHub Releases](https://github.com/fadhiilahahmadzikri/auto-smart-renaming/releases/latest)**:

```powershell
# Optional: verify installer integrity before running
Get-FileHash .\AutoSmartRenaming-Setup-0.3.0.exe -Algorithm SHA256
```

- Installs per-user under `%LOCALAPPDATA%\Programs\Auto Smart Renaming` (no administrator elevation required).
- Registers Windows Explorer context menu, Send To shortcut, and Windows Share integration automatically.
- Built-in non-blocking GitHub Releases updater checks cleanly on startup (silent when offline) and verifies SHA-256 digests prior to launching upgrades.

---

## Development & Build

### Prerequisites

- Windows 11 x64
- Python 3.12+ and [uv](https://docs.astral.sh/uv/)
- Rust toolchain (`cargo`) for `native/asr_shell_ext`
- [Inno Setup 6](https://jrsoftware.org/isinfo.php) for packaging `AutoSmartRenaming-Setup-*.exe`

### Setup & Verification

```powershell
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run lint-imports
uv run pytest -q --benchmark-disable
```

### Build, Smoke Test & Local Reinstall

```powershell
# Compile Rust COM shell DLL, run static checks & tests, freeze via PyInstaller, and build Setup.exe
.\scripts\build.ps1

# Verify silent install, COM + SendTo registration, --self-test, and clean uninstall
.\scripts\smoke_install.ps1

# Cleanly replace/upgrade local installation with Modern Shell Sparse MSIX registration
.\scripts\reinstall.ps1

# Remove all Auto Smart Renaming files, registry entries, Sparse MSIX package, and local state
.\scripts\clean_asr.ps1
```

---

## Architecture

Strictly structured under **Feature-First Clean Architecture**, continuously verified by `importlinter` contracts in [pyproject.toml](pyproject.toml):

- [`src/autosmartrename/core/`](src/autosmartrename/core) — Pure domain models, sanitization, collision graph planning, execution step planner, boundary protocols (`ports.py`), and SemVer update checks (zero I/O or UI imports).
- [`src/autosmartrename/services/`](src/autosmartrename/services) — Application use cases (`RenameService`, `UndoService`, `ContextService`, `UpdateService`).
- [`src/autosmartrename/adapters/`](src/autosmartrename/adapters) — Filesystem I/O, layered TOML settings, JSON-lines undo journal, named-pipe IPC, Windows COM shell registry/editor/URL adapters, and HTTPS GitHub release client.
- [`src/autosmartrename/ui/`](src/autosmartrename/ui) — PyQt6 preview window, presenter, off-thread workers, theme tokens, vector icons, and reusable widgets.
- [`native/asr_shell_ext/`](native/asr_shell_ext) — Native Rust x64 COM `IExplorerCommand` + `IShellExtInit` Windows Explorer extension DLL.

Additional specifications and JSON schemas reside in [`docs/`](docs).

---

## License

This project's source code is licensed under the **[MIT License](LICENSE)** — Copyright (c) 2026 **Fadhiilah Ahmad Zikri**.

*Note: Compiled Windows binary distributions bundle third-party runtime dependencies including PyQt6 and native Windows/Rust crates under their respective upstream licenses.*
