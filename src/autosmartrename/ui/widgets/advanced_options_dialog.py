"""Separate dialog window for advanced formatting options and preset management."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from autosmartrename.core.enums import CaseStyle, ExtensionMode, OrderBy
from autosmartrename.ui.constants import ICON_BUTTON_SIZE
from autosmartrename.ui.icons import build_ui_icon
from autosmartrename.ui.strings import UiStrings

if TYPE_CHECKING:
    from collections.abc import Sequence

    from autosmartrename.core.models import RenameOptions, UpdateCheckResult
    from autosmartrename.ui.theme import ThemeTokens

_SEPARATOR_MAX_LEN = 16
_SEPARATOR_MAX_WIDTH = 84
_DIALOG_MIN_WIDTH = 440


class AdvancedOptionsDialog(QDialog):
    """Floating window housing ordering, case, extension rules, and named presets."""

    options_changed = pyqtSignal(arguments=())
    preset_selected = pyqtSignal(str, arguments=())
    save_preset_requested = pyqtSignal(str, arguments=())
    delete_preset_requested = pyqtSignal(str, arguments=())
    check_updates_startup_toggled = pyqtSignal(bool, arguments=())
    check_updates_requested = pyqtSignal(arguments=())
    install_update_requested = pyqtSignal(arguments=())

    def __init__(
        self,
        initial: RenameOptions,
        parent: QWidget | None = None,
        *,
        app_version: str = "0.0.0",
        check_updates_on_startup: bool = True,
    ) -> None:
        super().__init__(parent)
        self._suppress_emit = False
        self._app_version = app_version
        self.setWindowTitle(UiStrings.options_dialog_title())
        self.setMinimumWidth(_DIALOG_MIN_WIDTH)
        self.setModal(False)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        self._build_formatting_section(root)
        self._build_presets_section(root)
        self._build_updates_section(root, check_on_startup=check_updates_on_startup)
        self._build_footer(root)
        self._connect_signals()
        self.set_options(initial)

    def _build_formatting_section(self, root: QVBoxLayout) -> None:
        title = QLabel(UiStrings.formatting_section_title(), self)
        title.setProperty("sectionTitle", True)
        root.addWidget(title)

        card = QFrame(self)
        card.setProperty("panelCard", True)
        form = QFormLayout(card)
        form.setContentsMargins(14, 12, 14, 12)
        form.setSpacing(10)

        self._order_combo = QComboBox(card)
        for item in OrderBy:
            self._order_combo.addItem(UiStrings.order_label_for(item), item)

        self._separator_edit = QLineEdit(card)
        self._separator_edit.setMaxLength(_SEPARATOR_MAX_LEN)
        self._separator_edit.setMaximumWidth(_SEPARATOR_MAX_WIDTH)

        self._case_combo = QComboBox(card)
        for case_item in CaseStyle:
            self._case_combo.addItem(UiStrings.case_label_for(case_item), case_item)

        self._ext_combo = QComboBox(card)
        for ext_item in ExtensionMode:
            self._ext_combo.addItem(UiStrings.extension_label_for(ext_item), ext_item)

        self._keep_stem_check = QCheckBox(UiStrings.keep_stem_label(), card)

        form.addRow(UiStrings.order_label(), self._order_combo)
        form.addRow(UiStrings.separator_label(), self._separator_edit)
        form.addRow(UiStrings.case_label(), self._case_combo)
        form.addRow(UiStrings.extension_label(), self._ext_combo)
        form.addRow("", self._keep_stem_check)
        root.addWidget(card)

    def _build_presets_section(self, root: QVBoxLayout) -> None:
        title = QLabel(UiStrings.preset_label(), self)
        title.setProperty("sectionTitle", True)
        root.addWidget(title)

        card = QFrame(self)
        card.setProperty("panelCard", True)
        row = QHBoxLayout(card)
        row.setContentsMargins(14, 12, 14, 12)
        row.setSpacing(8)

        self._preset_combo = QComboBox(card)
        self._preset_combo.addItem(UiStrings.preset_none(), "")

        self._save_preset_btn = QPushButton(UiStrings.preset_save_button(), card)
        self._save_preset_btn.setIconSize(QSize(15, 15))
        self._save_preset_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self._delete_preset_btn = QPushButton(card)
        self._delete_preset_btn.setProperty("iconBtn", True)
        self._delete_preset_btn.setProperty("dangerBtn", True)
        self._delete_preset_btn.setFixedSize(ICON_BUTTON_SIZE, ICON_BUTTON_SIZE)
        self._delete_preset_btn.setIconSize(QSize(16, 16))
        self._delete_preset_btn.setToolTip(UiStrings.preset_delete_button())
        self._delete_preset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._delete_preset_btn.setVisible(False)

        row.addWidget(self._preset_combo, 1)
        row.addWidget(self._save_preset_btn)
        row.addWidget(self._delete_preset_btn)
        root.addWidget(card)

    def _build_updates_section(self, root: QVBoxLayout, *, check_on_startup: bool) -> None:
        title = QLabel(UiStrings.updates_section_title(), self)
        title.setProperty("sectionTitle", True)
        root.addWidget(title)

        card = QFrame(self)
        card.setProperty("panelCard", True)
        col = QVBoxLayout(card)
        col.setContentsMargins(14, 12, 14, 12)
        col.setSpacing(8)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        self._update_status_label = QLabel(f"v{self._app_version}", card)
        self._update_status_label.setProperty("muted", True)
        self._install_update_btn = QPushButton(UiStrings.install_update_button(), card)
        self._install_update_btn.setProperty("primary", True)
        self._install_update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._install_update_btn.setVisible(False)
        self._check_updates_btn = QPushButton(UiStrings.check_updates_now_button(), card)
        self._check_updates_btn.setIconSize(QSize(15, 15))
        self._check_updates_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        top_row.addWidget(self._update_status_label, 1)
        top_row.addWidget(self._install_update_btn)
        top_row.addWidget(self._check_updates_btn)
        col.addLayout(top_row)

        self._check_updates_check = QCheckBox(UiStrings.check_updates_startup_label(), card)
        self._check_updates_check.setChecked(check_on_startup)
        col.addWidget(self._check_updates_check)
        root.addWidget(card)

    def _build_footer(self, root: QVBoxLayout) -> None:
        footer = QHBoxLayout()
        footer.addStretch(1)
        self._done_btn = QPushButton(UiStrings.done_button(), self)
        self._done_btn.setProperty("primary", True)
        self._done_btn.setDefault(True)
        footer.addWidget(self._done_btn)
        root.addLayout(footer)

    def _connect_signals(self) -> None:
        self._order_combo.currentIndexChanged.connect(self._emit_changed)
        self._separator_edit.textChanged.connect(self._emit_changed)
        self._case_combo.currentIndexChanged.connect(self._emit_changed)
        self._ext_combo.currentIndexChanged.connect(self._emit_changed)
        self._keep_stem_check.toggled.connect(self._emit_changed)
        self._preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        self._save_preset_btn.clicked.connect(self._on_save_preset_clicked)
        self._delete_preset_btn.clicked.connect(self._on_delete_preset_clicked)
        self._check_updates_check.toggled.connect(self._on_check_startup_toggled)
        self._check_updates_btn.clicked.connect(self._on_check_updates_clicked)
        self._install_update_btn.clicked.connect(self.install_update_requested)
        self._done_btn.clicked.connect(self.accept)

    def apply_tokens(self, tokens: ThemeTokens) -> None:
        """Apply theme-tinted icons to preset and update action buttons."""
        self._save_preset_btn.setIcon(build_ui_icon("save", tokens.text_primary, size=15))
        self._delete_preset_btn.setIcon(build_ui_icon("trash", tokens.status_invalid, size=16))
        self._check_updates_btn.setIcon(build_ui_icon("refresh", tokens.text_primary, size=15))

    def set_update_result(self, result: UpdateCheckResult) -> None:
        """Update inline update banner from a completed version comparison."""
        self._check_updates_btn.setEnabled(True)
        if result.is_update_available and result.latest_release is not None:
            self._update_status_label.setText(
                UiStrings.update_available_status(result.latest_release.version)
            )
            self._install_update_btn.setVisible(True)
            return
        self._update_status_label.setText(UiStrings.up_to_date_status(result.current_version))
        self._install_update_btn.setVisible(False)

    def set_update_error(self, message: str) -> None:
        """Show inline failure notice when manual update check could not reach GitHub."""
        self._check_updates_btn.setEnabled(True)
        self._update_status_label.setText(message)
        self._install_update_btn.setVisible(False)

    def set_check_updates_on_startup(self, enabled: bool) -> None:
        """Synchronize startup update checkbox without emitting toggled event."""
        self._suppress_emit = True
        try:
            self._check_updates_check.setChecked(enabled)
        finally:
            self._suppress_emit = False

    def set_options(self, options: RenameOptions) -> None:
        """Synchronize advanced controls from domain options without emitting change signals."""
        self._suppress_emit = True
        try:
            self._separator_edit.setText(options.separator)
            self._keep_stem_check.setChecked(options.keep_original_stem)
            self._set_combo_value(self._order_combo, options.order_by)
            self._set_combo_value(self._case_combo, options.case_style)
            self._set_combo_value(self._ext_combo, options.extension_mode)
        finally:
            self._suppress_emit = False

    def set_presets(self, names: Sequence[str]) -> None:
        """Refresh preset selector and conditionally display delete action."""
        current = self._preset_combo.currentData()
        self._preset_combo.blockSignals(True)
        try:
            self._preset_combo.clear()
            self._preset_combo.addItem(UiStrings.preset_none(), "")
            for name in names:
                self._preset_combo.addItem(name, name)
            idx = self._preset_combo.findData(current)
            self._preset_combo.setCurrentIndex(idx if idx >= 0 else 0)
            self._delete_preset_btn.setVisible(bool(self._preset_combo.currentData()))
        finally:
            self._preset_combo.blockSignals(False)

    def active_preset_name(self) -> str:
        """Return currently selected preset name, or empty string when custom."""
        return str(self._preset_combo.currentData() or "")

    def order_by(self) -> OrderBy:
        return OrderBy(self._order_combo.currentData())

    def separator(self) -> str:
        return self._separator_edit.text()

    def case_style(self) -> CaseStyle:
        return CaseStyle(self._case_combo.currentData())

    def extension_mode(self) -> ExtensionMode:
        return ExtensionMode(self._ext_combo.currentData())

    def keep_original_stem(self) -> bool:
        return self._keep_stem_check.isChecked()

    def _on_preset_changed(self) -> None:
        name = self.active_preset_name()
        self._delete_preset_btn.setVisible(bool(name))
        if name:
            self.preset_selected.emit(name)

    def _on_save_preset_clicked(self) -> None:
        name, accepted = QInputDialog.getText(
            self,
            UiStrings.preset_prompt_title(),
            UiStrings.preset_prompt_label(),
        )
        if accepted and name.strip():
            self.save_preset_requested.emit(name.strip())

    def _on_delete_preset_clicked(self) -> None:
        name = self.active_preset_name()
        if name:
            self.delete_preset_requested.emit(name)

    def _emit_changed(self) -> None:
        if not self._suppress_emit:
            self.options_changed.emit()

    def _on_check_startup_toggled(self, checked: bool) -> None:
        if not self._suppress_emit:
            self.check_updates_startup_toggled.emit(checked)

    def _on_check_updates_clicked(self) -> None:
        self._check_updates_btn.setEnabled(False)
        self._update_status_label.setText(UiStrings.checking_updates_status())
        self.check_updates_requested.emit()

    @staticmethod
    def _set_combo_value(combo: QComboBox, value: object) -> None:
        idx = combo.findData(value, flags=Qt.MatchFlag.MatchExactly)
        if idx >= 0:
            combo.setCurrentIndex(idx)
