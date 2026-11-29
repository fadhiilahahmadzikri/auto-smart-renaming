"""PyQt6 UI smoke tests verifying progressive flow, conditional UI, preview, apply, and undo."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt

from autosmartrename.adapters.context_json import ContextJsonAdapter
from autosmartrename.adapters.filesystem import OsFileSystemAdapter
from autosmartrename.adapters.journal import JsonLinesJournalAdapter
from autosmartrename.adapters.settings import TomlSettingsAdapter
from autosmartrename.adapters.windows.rules import build_windows_filename_rules
from autosmartrename.config.constants import GITHUB_REPO_URL
from autosmartrename.core.enums import IssueCode, PlanStatus, ThemeMode
from autosmartrename.core.models import (
    AppPolicy,
    Issue,
    PerformanceOptions,
    ReleaseAssetInfo,
    RenameOptions,
    SafetyOptions,
    UiOptions,
)
from autosmartrename.errors import ContextFileError, ErrorCode, ExecutionError
from autosmartrename.services.context_service import ContextService
from autosmartrename.services.rename_service import RenameService
from autosmartrename.services.undo_service import UndoService
from autosmartrename.services.update_service import UpdateService
from autosmartrename.ui.main_window import MainWindow
from autosmartrename.ui.presenter import PresenterServices, RenamePresenter
from autosmartrename.ui.preview_model import COL_NEW_NAME, COL_ORIGINAL, COL_STATE
from autosmartrename.ui.strings import UiStrings
from autosmartrename.ui.theme import DARK_TOKENS, LIGHT_TOKENS, resolve_tokens

if TYPE_CHECKING:
    from pathlib import Path

    from pytestqt.qtbot import QtBot


class _FakeEditorOpener:
    def __init__(self, editor_name: str = "VS Code") -> None:
        self.opened: list[Path] = []
        self._editor_name = editor_name

    def open_file(self, path: Path) -> str | None:
        self.opened.append(path)
        return self._editor_name


class _FakeUrlOpener:
    def __init__(self) -> None:
        self.urls: list[str] = []

    def open_url(self, url: str) -> bool:
        self.urls.append(url)
        return True


class _FakeUpdateClient:
    def __init__(self, release: ReleaseAssetInfo | None) -> None:
        self._release = release
        self.launched: list[Path] = []

    def fetch_latest_release(self) -> ReleaseAssetInfo | None:
        return self._release

    def download_and_verify_installer(self, release: ReleaseAssetInfo, dest_dir: Path) -> Path:
        dest_dir.mkdir(parents=True, exist_ok=True)
        path = dest_dir / release.installer_name
        path.write_bytes(b"setup")
        return path

    def launch_installer(self, installer_path: Path) -> None:
        self.launched.append(installer_path)


def _build_window(
    tmp_path: Path,
    files: list[Path],
    *,
    async_threshold: int = 2000,
    editor: _FakeEditorOpener | None = None,
    url_opener: _FakeUrlOpener | None = None,
    updater: UpdateService | None = None,
) -> MainWindow:
    safety = SafetyOptions()
    policy = AppPolicy(
        naming=RenameOptions(),
        safety=safety,
        performance=PerformanceOptions(
            async_threshold=async_threshold,
            preview_debounce_ms=0,
            progress_throttle_ms=10,
        ),
        ui=UiOptions(remember_last_rules=False),
        presets={},
    )
    fs = OsFileSystemAdapter()
    journal = JsonLinesJournalAdapter(tmp_path / "journal.jsonl")
    settings = TomlSettingsAdapter(tmp_path / "settings.toml")
    rules = build_windows_filename_rules(safety)
    presenter = RenamePresenter(
        policy=policy,
        services=PresenterServices(
            rename=RenameService(fs, journal, rules, safety),
            undo=UndoService(fs, journal, rules),
            context=ContextService(ContextJsonAdapter(), fs),
            settings=settings,
            editor=editor,
            updater=updater,
            url_opener=url_opener,
            repo_url=GITHUB_REPO_URL,
            app_version="0.1.0",
        ),
    )
    window = MainWindow(presenter, theme_mode=policy.ui.theme)
    presenter.initialize(files)
    return window


def test_ui_progressive_conditional_controls(
    qtbot: QtBot,
    tmp_path: Path,
    fixtures_dir: Path,
) -> None:
    f1 = tmp_path / "IMG_001.png"
    f1.write_text("one", encoding="utf-8")

    window = _build_window(tmp_path, [f1])
    qtbot.addWidget(window)

    # Counter Off -> parameter spinboxes & position dropdown are unmounted (hidden).
    assert window._rules_panel._counter_details.isHidden()
    qtbot.mouseClick(window._rules_panel._counter_inc, Qt.MouseButton.LeftButton)
    assert not window._rules_panel._counter_details.isHidden()
    assert window._rules_panel._counter_pos_combo.isEnabled()

    # Clear files button visible when files > 0, hidden after clear.
    assert not window._clear_files_btn.isHidden()
    qtbot.mouseClick(window._clear_files_btn, Qt.MouseButton.LeftButton)
    assert window._clear_files_btn.isHidden()

    # Context prompt starts compact -> clicking Add JSON context opens dropzone (policies hidden).
    assert not window._context_panel.is_expanded()
    qtbot.mouseClick(window._context_panel._enter_context_btn, Qt.MouseButton.LeftButton)
    assert window._context_panel.is_expanded()
    assert window._context_panel._controls_container.isHidden()
    assert window._context_panel._clear_btn.isHidden()

    # Loading a context file mounts policies and Clear action.
    window._presenter.load_context_file(fixtures_dir / "sample_keyed.json")
    assert not window._context_panel._controls_container.isHidden()
    assert not window._context_panel._clear_btn.isHidden()

    # Separate options dialog opens on click and hides Delete when no preset is selected.
    qtbot.mouseClick(window._options_btn, Qt.MouseButton.LeftButton)
    assert window._advanced_dialog.isVisible()
    assert window._advanced_dialog._delete_preset_btn.isHidden()
    window._advanced_dialog.close()


def test_ui_preview_context_conflict_apply_and_undo(
    qtbot: QtBot,
    tmp_path: Path,
    fixtures_dir: Path,
) -> None:
    f1 = tmp_path / "IMG_0042.png"
    f2 = tmp_path / "IMG_0043.png"
    f1.write_text("one", encoding="utf-8")
    f2.write_text("two", encoding="utf-8")

    window = _build_window(tmp_path, [f1, f2])
    qtbot.addWidget(window)

    assert window._preview_model.rowCount() == 2
    assert not window._rename_btn.isEnabled()
    assert window._undo_btn.isHidden()

    window._rules_panel._prefix_edit.setText("shot")
    assert window._rename_btn.isEnabled()
    first_new_name = window._preview_model.index(0, 1).data(Qt.ItemDataRole.DisplayRole)
    assert first_new_name == "shot_IMG_0042.png"

    window._presenter.load_context_file(fixtures_dir / "sample_keyed.json")
    ctx_name = window._preview_model.index(0, 1).data(Qt.ItemDataRole.DisplayRole)
    assert ctx_name == "shot_IMG_0042_demo_project_landing_page.png"

    # Dropping stem on all files creates conflict -> Rename button disabled.
    window._advanced_dialog._keep_stem_check.setChecked(False)
    window._presenter.clear_context()
    assert not window._rename_btn.isEnabled()

    # Restore valid rules, apply, and undo via button.
    window._advanced_dialog._keep_stem_check.setChecked(True)
    assert window._rename_btn.isEnabled()
    qtbot.mouseClick(window._rename_btn, Qt.MouseButton.LeftButton)

    assert (tmp_path / "shot_IMG_0042.png").exists()
    assert (tmp_path / "shot_IMG_0043.png").exists()
    assert window._undo_btn.isEnabled()
    assert not window._undo_btn.isHidden()

    qtbot.mouseClick(window._undo_btn, Qt.MouseButton.LeftButton)
    assert f1.exists()
    assert f2.exists()


def test_ui_async_mode_presets_errors_and_theme(
    qtbot: QtBot,
    tmp_path: Path,
    fixtures_dir: Path,
) -> None:
    sub_dir = tmp_path / "folder"
    sub_dir.mkdir()
    f1 = tmp_path / "a.png"
    f2 = tmp_path / "b.png"
    f1.write_text("1", encoding="utf-8")
    f2.write_text("2", encoding="utf-8")

    fake_editor = _FakeEditorOpener("VS Code")
    window = _build_window(tmp_path, [f1], async_threshold=1, editor=fake_editor)
    qtbot.addWidget(window)

    with qtbot.waitSignal(window._presenter.plan_ready, timeout=3000):
        window._presenter.add_files([sub_dir, f2])

    assert "Folders were skipped" in window._toast._message_label.text()

    with qtbot.waitSignal(window._presenter.plan_ready, timeout=3000):
        window._rules_panel._prefix_edit.setText("async")

    assert window._preview_model.headerData(0, Qt.Orientation.Horizontal) == "Original"
    assert window._preview_model.index(0, 0).data(Qt.ItemDataRole.ToolTipRole) == str(f1)
    assert window._preview_model.index(0, 2).data(Qt.ItemDataRole.ToolTipRole) == "OK"

    window._presenter.load_context_file(fixtures_dir / "invalid_syntax.json")
    assert not window._context_panel._status_label.isHidden()
    assert "Invalid JSON" in window._context_panel._status_label.text()

    with qtbot.waitSignal(window._presenter.plan_ready, timeout=3000):
        window._presenter.load_context_file(fixtures_dir / "sample_positional.json")
    assert window._preview_model.rowCount() == 2

    template_path = tmp_path / "generated_context.json"
    window._presenter.generate_context_template(template_path)
    assert template_path.exists()
    assert fake_editor.opened == [template_path]
    assert "VS Code" in window._toast._message_label.text()

    window._presenter.save_preset("daily")
    assert "daily" in window._presenter._presets
    assert window._presenter.select_preset("daily") is not None
    window._presenter.delete_preset("daily")
    assert "daily" not in window._presenter._presets

    with qtbot.waitSignal(window._presenter.apply_finished, timeout=3000):
        qtbot.mouseClick(window._rename_btn, Qt.MouseButton.LeftButton)
    assert (tmp_path / "async_a_demo_project_landing_page.png").exists()

    window._presenter.clear_files()
    assert window._preview_model.rowCount() == 0

    assert resolve_tokens(ThemeMode.DARK) == DARK_TOKENS
    assert resolve_tokens(ThemeMode.LIGHT) == LIGHT_TOKENS
    assert "line 4" in UiStrings.format_error(
        ContextFileError(
            ErrorCode.CONTEXT_INVALID_JSON,
            details={"line": 4, "column": 2, "reason": "bad"},
        )
    )
    assert "CON" in UiStrings.format_issue(Issue(IssueCode.RESERVED_NAME, "CON"))
    assert UiStrings.plan_status_label(PlanStatus.CONFLICT) == "Conflict"
    assert "rolled back" in UiStrings.format_error(
        ExecutionError(
            ErrorCode.EXECUTION_RENAME_FAILED,
            details={"source": "a.txt", "reason": "locked"},
        )
    )


def test_ui_steppers_conditional_counter_position_author_and_updates(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    f1 = tmp_path / "IMG_001.png"
    f1.write_text("one", encoding="utf-8")

    fake_url = _FakeUrlOpener()
    release = ReleaseAssetInfo(
        version="0.2.0",
        tag_name="v0.2.0",
        release_url=f"{GITHUB_REPO_URL}/releases/tag/v0.2.0",
        installer_name="AutoSmartRenaming-Setup-0.2.0.exe",
        installer_url=f"{GITHUB_REPO_URL}/releases/download/v0.2.0/AutoSmartRenaming-Setup-0.2.0.exe",
        checksum_url=f"{GITHUB_REPO_URL}/releases/download/v0.2.0/AutoSmartRenaming-Setup-0.2.0.exe.sha256",
    )
    fake_client = _FakeUpdateClient(release)
    window = _build_window(
        tmp_path,
        [f1],
        url_opener=fake_url,
        updater=UpdateService(fake_client, tmp_path / "updates"),
    )
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)

    assert window._author_label.text() == "by Fadhiilah Ahmad Zikri"
    dec_btn = window._rules_panel._counter_dec
    assert dec_btn.width() >= dec_btn.sizeHint().width()

    qtbot.mouseClick(window._github_btn, Qt.MouseButton.LeftButton)
    assert fake_url.urls == [GITHUB_REPO_URL]

    # Enable counter -> Start/Step/Width steppers and Counter position visible when keep_stem=True
    qtbot.mouseClick(window._rules_panel._counter_inc, Qt.MouseButton.LeftButton)
    assert not window._rules_panel._counter_pos_group.isHidden()

    initial_start = window._rules_panel._start_spin.value()
    qtbot.mouseClick(window._rules_panel._start_spin._plus_btn, Qt.MouseButton.LeftButton)
    assert window._rules_panel._start_spin.value() == initial_start + 1
    qtbot.mouseClick(window._rules_panel._start_spin._minus_btn, Qt.MouseButton.LeftButton)
    assert window._rules_panel._start_spin.value() == initial_start

    # Uncheck Keep original stem -> Counter position hides cleanly (nonsensical without stem)
    window._advanced_dialog._keep_stem_check.setChecked(False)
    assert window._rules_panel._counter_pos_group.isHidden()
    window._advanced_dialog._keep_stem_check.setChecked(True)
    assert not window._rules_panel._counter_pos_group.isHidden()

    # Check startup update toggle persistence
    window._advanced_dialog._check_updates_check.setChecked(False)
    assert window._presenter.check_updates_on_startup is False

    # Background update check discovers v0.2.0 and exposes Install button on toast
    with qtbot.waitSignal(window._presenter.update_available, timeout=3000):
        window._presenter.check_for_updates(manual=True)
    assert not window._toast._action_btn.isHidden()

    with qtbot.waitSignal(window._presenter.installer_launched, timeout=3000):
        qtbot.mouseClick(window._toast._action_btn, Qt.MouseButton.LeftButton)
    assert len(fake_client.launched) == 1


def test_ui_inline_table_editing_resolves_conflicts_and_reverts(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    f1 = tmp_path / "one.png"
    f2 = tmp_path / "two.png"
    f1.write_text("1", encoding="utf-8")
    f2.write_text("2", encoding="utf-8")

    window = _build_window(tmp_path, [f1, f2])
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)

    # Create duplicate conflict on both rows -> Rename disabled.
    window._advanced_dialog._keep_stem_check.setChecked(False)
    window._rules_panel._prefix_edit.setText("dup")
    assert window._preview_model.index(0, COL_STATE).data() == "Conflict"
    assert window._preview_model.index(1, COL_STATE).data() == "Conflict"
    assert not window._rename_btn.isEnabled()

    # Only New name column is editable.
    assert not (window._preview_model.index(0, COL_ORIGINAL).flags() & Qt.ItemFlag.ItemIsEditable)
    row1_new = window._preview_model.index(1, COL_NEW_NAME)
    assert bool(row1_new.flags() & Qt.ItemFlag.ItemIsEditable)
    assert not (window._preview_model.index(1, COL_STATE).flags() & Qt.ItemFlag.ItemIsEditable)

    # Inline edit fixes conflict -> both rows become OK and Reset edits appears.
    assert row1_new.data(Qt.ItemDataRole.EditRole) == "dup.png"
    assert window._preview_model.setData(row1_new, "dup_second.png", Qt.ItemDataRole.EditRole)
    assert window._preview_model.index(0, COL_STATE).data() == "OK"
    assert window._preview_model.index(1, COL_STATE).data() == "OK"
    assert window._preview_model.index(1, COL_NEW_NAME).data() == "dup_second.png"
    assert window._preview_model.index(1, COL_NEW_NAME).data(Qt.ItemDataRole.FontRole) is not None
    assert window._rename_btn.isEnabled()
    assert not window._preview_section._reset_edits_btn.isHidden()

    # Clicking Reset edits restores automatic naming (and conflict returns).
    qtbot.mouseClick(window._preview_section._reset_edits_btn, Qt.MouseButton.LeftButton)
    assert window._preview_section._reset_edits_btn.isHidden()
    assert window._preview_model.index(1, COL_STATE).data() == "Conflict"

    # Re-apply manual fix and execute rename on disk cleanly.
    assert window._preview_model.setData(row1_new, "dup_custom.png", Qt.ItemDataRole.EditRole)
    qtbot.mouseClick(window._rename_btn, Qt.MouseButton.LeftButton)
    assert (tmp_path / "dup.png").exists()
    assert (tmp_path / "dup_custom.png").exists()
    assert window._preview_section._reset_edits_btn.isHidden()


def test_ui_json_context_sync_recovers_errors_and_watches_saves(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    import json

    f1 = tmp_path / "dup.png"
    f2 = tmp_path / "dup_custom.png"
    f1.write_text("1", encoding="utf-8")
    f2.write_text("2", encoding="utf-8")

    fake_editor = _FakeEditorOpener("VS Code")
    window = _build_window(tmp_path, [f1, f2], editor=fake_editor)
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)

    ctx_path = tmp_path / "context.json"
    ctx_path.write_text(
        json.dumps(
            {"version": 1, "mode": "keyed", "entries": {"dup.png": "alpha", "dup_custom.png": "b"}}
        ),
        encoding="utf-8",
    )
    window._presenter.load_context_file(ctx_path)
    assert not window._context_panel._sync_btn.isHidden()
    assert not window._context_panel._open_json_btn.isHidden()
    assert window._preview_model.index(0, COL_NEW_NAME).data() == "dup_alpha.png"

    qtbot.mouseClick(window._context_panel._open_json_btn, Qt.MouseButton.LeftButton)
    assert ctx_path in fake_editor.opened

    # Break JSON -> click Sync -> error inline displayed, Sync stays available.
    ctx_path.write_text("{invalid json", encoding="utf-8")
    qtbot.mouseClick(window._context_panel._sync_btn, Qt.MouseButton.LeftButton)
    assert not window._context_panel._status_label.isHidden()
    assert not window._context_panel._sync_btn.isHidden()

    # Repair JSON on disk -> QFileSystemWatcher OR Sync button reloads without re-drop.
    repaired = json.dumps(
        {"version": 1, "mode": "keyed", "entries": {"dup.png": "gamma", "dup_custom.png": "delta"}}
    )
    ctx_path.write_text(repaired, encoding="utf-8")
    qtbot.mouseClick(window._context_panel._sync_btn, Qt.MouseButton.LeftButton)
    assert window._context_panel._status_label.isHidden()
    assert window._preview_model.index(0, COL_NEW_NAME).data() == "dup_gamma.png"

    # Generate template -> enables Sync & Edit JSON on context panel cleanly.
    window._presenter.clear_context()
    assert window._context_panel._sync_btn.isHidden()
    tpl_path = tmp_path / "template_sync.json"
    window._presenter.generate_context_template(tpl_path)
    assert not window._context_panel._sync_btn.isHidden()
    assert tpl_path.name in window._context_panel._drop_hint_label.text()

    # Filling template and triggering watched file sync automatically updates preview.
    tpl_path.write_text(
        json.dumps({"version": 1, "mode": "keyed", "entries": {"dup.png": "watched"}}),
        encoding="utf-8",
    )
    with qtbot.waitSignal(window._presenter.context_updated, timeout=3000):
        window._presenter._context_sync._watcher._emit_if_ready()
    assert window._preview_model.index(0, COL_NEW_NAME).data() == "dup_watched.png"
