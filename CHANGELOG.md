# Changelog

## 0.2.0
- Added `NumberStepper` with crisp vector `-` / `+` buttons for counter `Start`, `Step`, and `Width`
- Conditionally hide `Counter position` whenever `Keep original stem` is unchecked
- Fixed `Decrement` counter radio truncation on default window width
- Added GitHub repository shortcut button in header bar and author attribution in footer
- Added non-blocking GitHub Releases auto-update check, SHA-256 verification, and installer launch
- Organized architecture blueprints into `docs/` and published CI workflow with Rust shell extension build

## 0.1.0

- Deterministic dry-run preview bulk renamer with prefix, suffix, counter, and optional JSON context (`keyed` and `positional` modes).
- Transactional rename executor with cycle/swap resolution, rollback on error, and JSON Lines undo history.
- Windows Explorer `HKCU` shell verb integration with single-instance named-pipe batch collector.
- PyInstaller `onedir` packaging, `--self-test`, Inno Setup 6 per-user/all-users installer, and install/uninstall smoke checks.
