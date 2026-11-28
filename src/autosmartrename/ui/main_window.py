"""Main PyQt6 application window implementing the preview-first workflow."""

from __future__ import annotations

import itertools
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from autosmartrename.core.enums import ThemeMode
from autosmartrename.core.models import (
    ApplyResult,
    ContextData,
    ContextOptions,
    ReleaseAssetInfo,
    RenameOptions,
    RenamePlan,
    UndoResult,
    UpdateCheckResult,
)
from autosmartrename.ui.constants import (
    DEFAULT_CONTEXT_TEMPLATE_NAME,
    DEFAULT_WINDOW_HEIGHT,
    DEFAULT_WINDOW_WIDTH,
    ICON_BUTTON_SIZE,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
)
from autosmartrename.ui.icons import build_ui_icon, load_window_icon
from autosmartrename.ui.preview_model import PreviewTableModel
from autosmartrename.ui.strings import UiStrings
from autosmartrename.ui.theme import build_stylesheet, resolve_tokens
from autosmartrename.ui.widgets.advanced_options_dialog import AdvancedOptionsDialog
from autosmartrename.ui.widgets.context_drop import ContextDropWidget
from autosmartrename.ui.widgets.rules_panel import RulesPanel
from autosmartrename.ui.widgets.toast import ToastBanner

if TYPE_CHECKING:
    from collections.abc import Sequence

    from PyQt6.QtGui import QDragEnterEvent, QDropEvent

    from autosmartrename.ui.presenter import RenamePresenter

_COL_STATE = 2
_STATE_COLUMN_WIDTH = 140


class MainWindow(QMainWindow):
    """Focused preview window with icon buttons, options dialog, and guided JSON context."""

    def __init__(
        self,
        presenter: RenamePresenter,
        *,
        theme_mode: ThemeMode = ThemeMode.SYSTEM,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._presenter = presenter
        self._theme_mode = theme_mode
        self._tokens = resolve_tokens(theme_mode)
        self._undo_available = False
        self._last_template_dir: Path | None = None

        self.setWindowTitle(UiStrings.app_title())
        icon = load_window_icon()
        if not icon.isNull():
            self.setWindowIcon(icon)
        self.resize(DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT)
        self.setMinimumSize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
        self.setAcceptDrops(True)

        central = QWidget(self)
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        self._build_header(layout)
        self._rules_panel = RulesPanel(presenter.current_options, central)
        layout.addWidget(self._rules_panel)

        self._advanced_dialog = AdvancedOptionsDialog(
            presenter.current_options,
            self,
            app_version=presenter.app_version,
            check_updates_on_startup=presenter.check_updates_on_startup,
        )

        self._context_panel = ContextDropWidget(presenter.current_options.context, central)
        layout.addWidget(self._context_panel)

        self._build_preview(layout)

        self._progress_bar = QProgressBar(central)
        self._progress_bar.setVisible(False)
        layout.addWidget(self._progress_bar)

        self._toast = ToastBanner(central)
        layout.addWidget(self._toast)

        self._build_footer(layout)
        self._setup_shortcuts_and_tab_order()
        self._connect_signals()
        self._apply_theme()
        self._refresh_options_badge()

    def _build_header(self, layout: QVBoxLayout) -> None:
        header = QHBoxLayout()
        header.setSpacing(8)

        self._count_label = QLabel(UiStrings.files_selected(0), self)
        self._count_label.setProperty("heading", True)

        self._options_badge = QLabel(self)
        self._options_badge.setProperty("pillBadge", True)
        self._options_badge.setVisible(False)

        self._github_btn = self._create_header_icon_btn(UiStrings.github_button(), icon_px=16)
        self._add_files_btn = self._create_header_icon_btn(UiStrings.add_files_button(), icon_px=17)
        self._clear_files_btn = self._create_header_icon_btn(
            UiStrings.clear_files_button(),
            icon_px=16,
            danger=True,
        )
        self._clear_files_btn.setVisible(False)

        self._options_btn = QPushButton(UiStrings.options_button(), self)
        self._options_btn.setIconSize(QSize(15, 15))
        self._options_btn.setToolTip(UiStrings.options_dialog_title())
        self._options_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        header.addWidget(self._count_label)
        header.addWidget(self._options_badge)
        header.addStretch(1)
        header.addWidget(self._github_btn)
        header.addWidget(self._add_files_btn)
        header.addWidget(self._clear_files_btn)
        header.addWidget(self._options_btn)
        layout.addLayout(header)

    def _build_preview(self, layout: QVBoxLayout) -> None:
        heading_row = QHBoxLayout()
        heading_row.setSpacing(8)
        heading = QLabel(UiStrings.preview_heading(), self)
        heading.setProperty("sectionTitle", True)
        heading_row.addWidget(heading)

        self._plan_warning_label = QLabel(self)
        self._plan_warning_label.setProperty("warningText", True)
        self._plan_warning_label.setVisible(False)
        heading_row.addWidget(self._plan_warning_label, 1)
        layout.addLayout(heading_row)

        self._preview_model = PreviewTableModel(tokens=self._tokens, parent=self)
        self._preview_table = QTableView(self)
        self._preview_table.setModel(self._preview_model)
        self._preview_table.setAlternatingRowColors(True)
        self._preview_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._preview_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._preview_table.setWordWrap(False)
        v_header = self._preview_table.verticalHeader()
        if v_header is not None:
            v_header.setVisible(False)

        header = self._preview_table.horizontalHeader()
        if header is not None:
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
            header.setSectionResizeMode(_COL_STATE, QHeaderView.ResizeMode.Fixed)
        self._preview_table.setColumnWidth(_COL_STATE, _STATE_COLUMN_WIDTH)

        layout.addWidget(self._preview_table, 1)

    def _build_footer(self, layout: QVBoxLayout) -> None:
        footer = QHBoxLayout()
        footer.setSpacing(8)
        self._author_label = QLabel(UiStrings.author_credit(), self)
        self._author_label.setObjectName("mutedAuthor")

        self._undo_btn = QPushButton(UiStrings.undo_last_button(), self)
        self._undo_btn.setEnabled(False)
        self._undo_btn.setVisible(False)
        self._cancel_btn = QPushButton(UiStrings.cancel_button(), self)
        self._rename_btn = QPushButton(UiStrings.rename_button(0), self)
        self._rename_btn.setProperty("primary", True)
        self._rename_btn.setDefault(True)
        self._rename_btn.setEnabled(False)

        footer.addWidget(self._author_label)
        footer.addWidget(self._undo_btn)
        footer.addStretch(1)
        footer.addWidget(self._cancel_btn)
        footer.addWidget(self._rename_btn)
        layout.addLayout(footer)

    def _setup_shortcuts_and_tab_order(self) -> None:
        QShortcut(QKeySequence.StandardKey.Undo, self, self._on_undo_shortcut)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.close)
        QShortcut(QKeySequence("Ctrl+Return"), self, self._on_apply_shortcut)
        QShortcut(QKeySequence("Ctrl+Enter"), self, self._on_apply_shortcut)

        order = (
            *self._rules_panel.focus_widgets(),
            self._options_btn,
            self._undo_btn,
            self._cancel_btn,
            self._rename_btn,
        )
        for first, second in itertools.pairwise(order):
            QWidget.setTabOrder(first, second)

    def _connect_signals(self) -> None:
        self._github_btn.clicked.connect(self._presenter.open_repository)
        self._add_files_btn.clicked.connect(self._on_add_files_clicked)
        self._clear_files_btn.clicked.connect(self._presenter.clear_files)
        self._options_btn.clicked.connect(self._open_advanced_options)
        self._cancel_btn.clicked.connect(self.close)
        self._rename_btn.clicked.connect(self._presenter.apply_current_plan)
        self._undo_btn.clicked.connect(self._presenter.undo_last)
        self._toast.undo_clicked.connect(self._presenter.undo_last)
        self._toast.action_clicked.connect(self._presenter.download_and_install_update)

        self._rules_panel.options_changed.connect(self._on_any_options_changed)
        dialog = self._advanced_dialog
        dialog.options_changed.connect(self._on_any_options_changed)
        dialog.preset_selected.connect(self._on_preset_selected)
        dialog.save_preset_requested.connect(self._presenter.save_preset)
        dialog.delete_preset_requested.connect(self._presenter.delete_preset)
        dialog.check_updates_startup_toggled.connect(self._presenter.set_check_updates_on_startup)
        dialog.check_updates_requested.connect(self._presenter.check_for_updates)
        dialog.install_update_requested.connect(self._presenter.download_and_install_update)

        self._context_panel.context_file_dropped.connect(self._presenter.load_context_file)
        self._context_panel.browse_requested.connect(self._on_browse_context_clicked)
        self._context_panel.generate_template_requested.connect(self._on_generate_template_clicked)
        self._context_panel.clear_requested.connect(self._presenter.clear_context)
        self._context_panel.context_options_changed.connect(self._on_context_options_changed)

        self._presenter.files_changed.connect(self._on_files_changed)
        self._presenter.plan_ready.connect(self._on_plan_ready)
        self._presenter.context_updated.connect(self._on_context_updated)
        self._presenter.context_error.connect(self._context_panel.show_inline_error)
        self._presenter.presets_changed.connect(self._on_presets_changed)
        self._presenter.undo_availability_changed.connect(self._on_undo_availability_changed)
        self._presenter.apply_progress.connect(self._on_apply_progress)
        self._presenter.apply_finished.connect(self._on_apply_finished)
        self._presenter.undo_finished.connect(self._on_undo_finished)
        self._presenter.operation_failed.connect(self._on_operation_failed)
        self._presenter.busy_changed.connect(self._on_busy_changed)
        self._presenter.notice_raised.connect(self._on_notice_raised)
        self._presenter.update_available.connect(self._on_update_available)
        self._presenter.update_check_completed.connect(self._on_update_check_completed)
        self._presenter.update_check_failed.connect(self._on_update_check_failed)
        self._presenter.installer_launched.connect(lambda _v: self.close())

    def _apply_theme(self) -> None:
        self._tokens = resolve_tokens(self._theme_mode)
        self.setStyleSheet(build_stylesheet(self._tokens))
        self._preview_model.set_tokens(self._tokens)
        icon_specs = (
            (self._github_btn, "github", self._tokens.text_primary, 16),
            (self._add_files_btn, "file_add", self._tokens.text_primary, 17),
            (self._clear_files_btn, "trash", self._tokens.status_invalid, 16),
            (self._options_btn, "sliders", self._tokens.text_primary, 15),
        )
        for btn, glyph, color, sz in icon_specs:
            btn.setIcon(build_ui_icon(glyph, color, size=sz))
        self._rules_panel.apply_tokens(self._tokens)
        self._advanced_dialog.apply_tokens(self._tokens)
        self._context_panel.apply_tokens(self._tokens)
        self._toast.apply_tokens(self._tokens)

    def _compose_options(self) -> RenameOptions:
        return RenameOptions(
            prefix=self._rules_panel.prefix(),
            suffix=self._rules_panel.suffix(),
            separator=self._advanced_dialog.separator(),
            case_style=self._advanced_dialog.case_style(),
            keep_original_stem=self._advanced_dialog.keep_original_stem(),
            order_by=self._advanced_dialog.order_by(),
            extension_mode=self._advanced_dialog.extension_mode(),
            counter=self._rules_panel.counter_options(),
            context=self._context_panel.current_options(),
        )

    def accept_shell_batch(self, paths: Sequence[Path]) -> None:
        """Accept files sent via IPC collector and bring the window to the foreground."""
        self._presenter.add_files(paths)
        self.show()
        self.raise_()
        self.activateWindow()

    def dragEnterEvent(self, event: QDragEnterEvent | None) -> None:
        if event is None:
            return
        mime = event.mimeData()
        if mime is not None and mime.hasUrls() and any(url.isLocalFile() for url in mime.urls()):
            event.acceptProposedAction()
            return
        event.ignore()

    def dropEvent(self, event: QDropEvent | None) -> None:
        if event is None:
            return
        mime = event.mimeData()
        if mime is None or not mime.hasUrls():
            return
        local_paths = [Path(url.toLocalFile()) for url in mime.urls() if url.isLocalFile()]
        if local_paths:
            event.acceptProposedAction()
            self._presenter.add_files(local_paths)

    def _open_advanced_options(self) -> None:
        self._advanced_dialog.show()
        self._advanced_dialog.raise_()
        self._advanced_dialog.activateWindow()

    def _on_any_options_changed(self) -> None:
        self._rules_panel.set_keep_original_stem(self._advanced_dialog.keep_original_stem())
        self._presenter.update_options(self._compose_options())
        self._refresh_options_badge()

    def _on_context_options_changed(self, _context_options: ContextOptions) -> None:
        self._presenter.update_options(self._compose_options(), immediate=True)

    def _on_preset_selected(self, name: str) -> None:
        loaded = self._presenter.select_preset(name)
        if loaded is not None:
            self._rules_panel.set_options(loaded)
            self._advanced_dialog.set_options(loaded)
            self._context_panel.set_context_options(loaded.context)
            self._refresh_options_badge()

    def _on_presets_changed(self, names: Sequence[str]) -> None:
        self._advanced_dialog.set_presets(names)
        self._refresh_options_badge()

    def _refresh_options_badge(self) -> None:
        preset = self._advanced_dialog.active_preset_name()
        if preset:
            self._options_badge.setText(preset)
            self._options_badge.setVisible(True)
        else:
            self._options_badge.clear()
            self._options_badge.setVisible(False)

    def _on_files_changed(self, count: int) -> None:
        self._count_label.setText(UiStrings.files_selected(count))
        self._clear_files_btn.setVisible(count > 0)

    def _on_plan_ready(self, rename_plan: RenamePlan) -> None:
        self._preview_model.set_plan(rename_plan)
        actionable_count = len(rename_plan.actionable_items)
        self._rename_btn.setText(UiStrings.rename_button(actionable_count))
        self._rename_btn.setEnabled(rename_plan.is_applicable)

        if rename_plan.warnings:
            warning_text = " | ".join(UiStrings.format_warning(w) for w in rename_plan.warnings)
            self._plan_warning_label.setText(warning_text)
            self._plan_warning_label.setVisible(True)
        else:
            self._plan_warning_label.clear()
            self._plan_warning_label.setVisible(False)

    def _on_context_updated(self, _data: ContextData | None, summary: str) -> None:
        self._context_panel.set_loaded_summary(summary)

    def _on_add_files_clicked(self) -> None:
        selected, _ = QFileDialog.getOpenFileNames(self, UiStrings.add_files_button())
        if selected:
            self._presenter.add_files([Path(item) for item in selected])

    def _on_browse_context_clicked(self) -> None:
        start_dir = (
            str(self._last_template_dir)
            if self._last_template_dir is not None
            else (str(self._presenter.files[0].parent) if self._presenter.files else "")
        )
        selected, _ = QFileDialog.getOpenFileName(
            self,
            UiStrings.browse_button(),
            start_dir,
            "JSON Files (*.json)",
        )
        if selected:
            self._presenter.load_context_file(Path(selected))

    def _on_generate_template_clicked(self) -> None:
        initial_dir = (
            str(self._presenter.files[0].parent / DEFAULT_CONTEXT_TEMPLATE_NAME)
            if self._presenter.files
            else DEFAULT_CONTEXT_TEMPLATE_NAME
        )
        selected, _ = QFileDialog.getSaveFileName(
            self,
            UiStrings.generate_template_button(),
            initial_dir,
            "JSON Files (*.json)",
        )
        if selected:
            target = Path(selected)
            self._last_template_dir = target.parent
            self._presenter.generate_context_template(target)

    def _on_apply_progress(self, done: int, total: int) -> None:
        self._progress_bar.setMaximum(max(1, total))
        self._progress_bar.setValue(done)

    def _on_apply_finished(self, result: ApplyResult) -> None:
        if result.failed_pairs:
            msg = UiStrings.partial_toast(result.applied_count, len(result.failed_pairs))
        else:
            msg = UiStrings.renamed_toast(result.applied_count)
        self._toast.show_message(msg, offer_undo=result.applied_count > 0)

    def _on_undo_finished(self, result: UndoResult) -> None:
        self._toast.show_message(UiStrings.undone_toast(result.restored_count), offer_undo=False)

    def _on_operation_failed(self, message: str) -> None:
        self._toast.show_message(message, offer_undo=False, is_error=True)

    def show_notice(self, message: str) -> None:
        """Display a non-blocking informational banner message."""
        self._toast.show_message(message, offer_undo=False)

    def _on_undo_availability_changed(self, available: bool) -> None:
        self._undo_available = available
        self._undo_btn.setEnabled(available)
        self._undo_btn.setVisible(available)

    def _on_notice_raised(self, message: str) -> None:
        self.show_notice(message)

    def _on_busy_changed(self, busy: bool) -> None:
        self._progress_bar.setVisible(busy)
        self._rename_btn.setEnabled(not busy and self._presenter.current_plan.is_applicable)
        self._undo_btn.setEnabled(not busy and self._undo_available)

    def _on_undo_shortcut(self) -> None:
        if self._undo_btn.isEnabled():
            self._presenter.undo_last()

    def _on_apply_shortcut(self) -> None:
        if self._rename_btn.isEnabled():
            self._presenter.apply_current_plan()

    def _on_update_available(self, release: ReleaseAssetInfo) -> None:
        self._toast.show_message(
            UiStrings.update_available_toast(release.version),
            action_label=UiStrings.install_update_button(),
            sticky=True,
        )

    def _on_update_check_completed(self, result: UpdateCheckResult, manual: bool) -> None:
        self._advanced_dialog.set_update_result(result)
        if manual and not result.is_update_available:
            self._toast.show_message(UiStrings.up_to_date_status(result.current_version))

    def _create_header_icon_btn(
        self,
        tooltip: str,
        *,
        icon_px: int,
        danger: bool = False,
    ) -> QPushButton:
        btn = QPushButton(self)
        btn.setProperty("iconBtn", True)
        if danger:
            btn.setProperty("dangerBtn", True)
        btn.setFixedSize(ICON_BUTTON_SIZE, ICON_BUTTON_SIZE)
        btn.setIconSize(QSize(icon_px, icon_px))
        btn.setToolTip(tooltip)
        btn.setAccessibleName(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return btn

    def _on_update_check_failed(self, message: str, manual: bool) -> None:
        if manual:
            self._advanced_dialog.set_update_error(message)
            self._toast.show_message(message, is_error=True)
