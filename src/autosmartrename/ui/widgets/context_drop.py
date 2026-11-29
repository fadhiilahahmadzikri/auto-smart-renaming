"""Guided progressive JSON context panel: quiet prompt -> centered drop box -> conditional rules."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from autosmartrename.core.enums import ContextPlacement, MissingContextPolicy, SlugStyle
from autosmartrename.core.models import ContextOptions
from autosmartrename.ui.constants import DROP_ZONE_MIN_HEIGHT
from autosmartrename.ui.icons import build_ui_icon
from autosmartrename.ui.strings import UiStrings

if TYPE_CHECKING:
    from PyQt6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent

    from autosmartrename.ui.theme import ThemeTokens

_JSON_EXTENSION = ".json"
_PAGE_PROMPT = 0
_PAGE_DROP = 1


class _ContextDropFrame(QFrame):
    file_dropped = pyqtSignal(Path, arguments=())

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("dropZone", True)
        self.setProperty("dragActive", False)
        self.setMinimumHeight(DROP_ZONE_MIN_HEIGHT)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event: QDragEnterEvent | None) -> None:
        if event is None:
            return
        mime = event.mimeData()
        if mime is not None and mime.hasUrls():
            urls = mime.urls()
            if (
                len(urls) == 1
                and urls[0].isLocalFile()
                and Path(urls[0].toLocalFile()).suffix.casefold() == _JSON_EXTENSION
            ):
                self._set_drag_active(True)
                event.acceptProposedAction()
                return
        event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent | None) -> None:
        self._set_drag_active(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent | None) -> None:
        self._set_drag_active(False)
        if event is None:
            return
        mime = event.mimeData()
        if mime is None or not mime.hasUrls():
            return
        urls = mime.urls()
        if len(urls) == 1 and urls[0].isLocalFile():
            local_path = Path(urls[0].toLocalFile())
            if local_path.suffix.casefold() == _JSON_EXTENSION:
                event.acceptProposedAction()
                self.file_dropped.emit(local_path)

    def _set_drag_active(self, active: bool) -> None:
        self.setProperty("dragActive", active)
        style = self.style()
        if style is not None:
            style.unpolish(self)
            style.polish(self)


class _AutoHeightStack(QStackedWidget):
    """Stacked container that sizes itself to the active page's current geometry."""

    def sizeHint(self) -> QSize:
        current = self.currentWidget()
        return current.sizeHint() if current is not None else super().sizeHint()

    def minimumSizeHint(self) -> QSize:
        current = self.currentWidget()
        return current.minimumSizeHint() if current is not None else super().minimumSizeHint()


class ContextDropWidget(QWidget):
    """Progressive context workflow moving cleanly from optional prompt to centered drop zone."""

    context_file_dropped = pyqtSignal(Path, arguments=())
    browse_requested = pyqtSignal(arguments=())
    generate_template_requested = pyqtSignal(arguments=())
    sync_requested = pyqtSignal(arguments=())
    open_context_requested = pyqtSignal(arguments=())
    clear_requested = pyqtSignal(arguments=())
    context_options_changed = pyqtSignal(object, arguments=())

    def __init__(self, initial: ContextOptions, parent: QWidget | None = None) -> None:
        super().__init__(parent)  # type: ignore[arg-type]  # PyQt6 6.12 stub types parent as Self
        self._suppress_emit = False
        self._has_context = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._stack = _AutoHeightStack(self)
        self._stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self._build_prompt_page()
        self._build_drop_page()
        root.addWidget(self._stack)

        self._connect_signals()
        self.set_context_options(initial)
        self._set_active_page(_PAGE_PROMPT)

    def _build_prompt_page(self) -> None:
        page = QFrame(self._stack)
        page.setProperty("contextPrompt", True)
        row = QHBoxLayout(page)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(8)

        self._prompt_icon = QLabel(page)
        prompt_text = QLabel(UiStrings.context_prompt_question(), page)
        prompt_text.setProperty("muted", True)
        self._enter_context_btn = QPushButton(UiStrings.add_context_button(), page)
        self._enter_context_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        row.addWidget(self._prompt_icon)
        row.addWidget(prompt_text, 1)
        row.addWidget(self._enter_context_btn)
        self._stack.addWidget(page)

    def _build_drop_page(self) -> None:
        card = QFrame(self._stack)
        card.setProperty("panelCard", True)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)

        self._build_drop_zone(card, layout)
        self._build_action_buttons(card, layout)
        self._build_controls_row(card, layout)

        self._status_label = QLabel(card)
        self._status_label.setProperty("errorText", True)
        self._status_label.setWordWrap(True)
        self._status_label.setVisible(False)
        layout.addWidget(self._status_label)

        self._stack.addWidget(card)

    def _build_drop_zone(self, card: QFrame, layout: QVBoxLayout) -> None:
        self._drop_frame = _ContextDropFrame(card)
        box = QVBoxLayout(self._drop_frame)
        box.setContentsMargins(14, 10, 14, 12)
        box.setSpacing(4)

        top_bar = QHBoxLayout()
        top_bar.addStretch(1)
        self._close_prompt_btn = QPushButton(self._drop_frame)
        self._close_prompt_btn.setProperty("iconBtn", True)
        self._close_prompt_btn.setFixedSize(24, 24)
        self._close_prompt_btn.setIconSize(QSize(13, 13))
        self._close_prompt_btn.setToolTip(UiStrings.hide_context_tooltip())
        top_bar.addWidget(self._close_prompt_btn)
        box.addLayout(top_bar)

        self._drop_icon_label = QLabel(self._drop_frame)
        self._drop_icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._drop_hint_label = QLabel(UiStrings.context_drop_hint(), self._drop_frame)
        self._drop_hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._drop_hint_label.setProperty("sectionTitle", True)
        self._drop_subhint_label = QLabel(UiStrings.context_drop_subhint(), self._drop_frame)
        self._drop_subhint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._drop_subhint_label.setWordWrap(True)
        self._drop_subhint_label.setProperty("muted", True)

        box.addWidget(self._drop_icon_label)
        box.addWidget(self._drop_hint_label)
        box.addWidget(self._drop_subhint_label)
        layout.addWidget(self._drop_frame)

    def _build_action_buttons(self, card: QFrame, layout: QVBoxLayout) -> None:
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch(1)

        self._browse_btn = QPushButton(UiStrings.browse_button(), card)
        self._browse_btn.setIconSize(QSize(15, 15))
        self._browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self._template_btn = QPushButton(UiStrings.generate_template_button(), card)
        self._template_btn.setIconSize(QSize(15, 15))
        self._template_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self._open_json_btn = QPushButton(UiStrings.open_json_button(), card)
        self._open_json_btn.setIconSize(QSize(15, 15))
        self._open_json_btn.setToolTip(UiStrings.open_json_tooltip())
        self._open_json_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_json_btn.setVisible(False)

        self._sync_btn = QPushButton(UiStrings.sync_context_button(), card)
        self._sync_btn.setIconSize(QSize(15, 15))
        self._sync_btn.setToolTip(UiStrings.sync_context_tooltip())
        self._sync_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._sync_btn.setVisible(False)

        self._clear_btn = QPushButton(UiStrings.clear_context_button(), card)
        self._clear_btn.setProperty("dangerBtn", True)
        self._clear_btn.setIconSize(QSize(15, 15))
        self._clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_btn.setVisible(False)

        btn_row.addWidget(self._browse_btn)
        btn_row.addWidget(self._template_btn)
        btn_row.addWidget(self._open_json_btn)
        btn_row.addWidget(self._sync_btn)
        btn_row.addWidget(self._clear_btn)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

    def _build_controls_row(self, card: QFrame, layout: QVBoxLayout) -> None:
        self._controls_container = QWidget(card)
        row = QHBoxLayout(self._controls_container)
        row.setContentsMargins(0, 2, 0, 0)
        row.setSpacing(8)
        row.addWidget(QLabel(UiStrings.place_context_label(), self._controls_container))

        self._placement_group = QButtonGroup(self._controls_container)
        self._placement_buttons: dict[ContextPlacement, QRadioButton] = {}
        for index, placement in enumerate(
            (ContextPlacement.END, ContextPlacement.AFTER_PREFIX, ContextPlacement.BEFORE_SUFFIX)
        ):
            radio = QRadioButton(UiStrings.placement_label_for(placement), self._controls_container)
            self._placement_group.addButton(radio, index)
            self._placement_buttons[placement] = radio
            row.addWidget(radio)

        row.addSpacing(8)
        row.addWidget(QLabel(UiStrings.context_style_label(), self._controls_container))
        self._style_combo = QComboBox(self._controls_container)
        for style in SlugStyle:
            self._style_combo.addItem(UiStrings.slug_label_for(style), style)
        row.addWidget(self._style_combo)

        row.addWidget(QLabel(UiStrings.missing_context_label(), self._controls_container))
        self._missing_combo = QComboBox(self._controls_container)
        for policy in MissingContextPolicy:
            self._missing_combo.addItem(UiStrings.missing_policy_label_for(policy), policy)
        row.addWidget(self._missing_combo)
        row.addStretch(1)

        self._controls_container.setVisible(False)
        layout.addWidget(self._controls_container)

    def _connect_signals(self) -> None:
        self._enter_context_btn.clicked.connect(lambda: self.set_expanded(True))
        self._close_prompt_btn.clicked.connect(lambda: self.set_expanded(False))
        self._drop_frame.file_dropped.connect(self.context_file_dropped)
        self._browse_btn.clicked.connect(self.browse_requested)
        self._template_btn.clicked.connect(self.generate_template_requested)
        self._open_json_btn.clicked.connect(self.open_context_requested)
        self._sync_btn.clicked.connect(self.sync_requested)
        self._clear_btn.clicked.connect(self.clear_requested)
        self._placement_group.idToggled.connect(self._on_radio_toggled)
        self._style_combo.currentIndexChanged.connect(self._emit_options)
        self._missing_combo.currentIndexChanged.connect(self._emit_options)

    def apply_tokens(self, tokens: ThemeTokens) -> None:
        """Apply theme-tinted vector icons across prompt and dropzone actions."""
        self._prompt_icon.setPixmap(
            build_ui_icon("braces", tokens.text_muted, size=18).pixmap(18, 18)
        )
        self._drop_icon_label.setPixmap(
            build_ui_icon("braces", tokens.accent, size=24).pixmap(24, 24)
        )
        self._close_prompt_btn.setIcon(build_ui_icon("close", tokens.text_muted, size=13))
        self._browse_btn.setIcon(build_ui_icon("folder", tokens.text_primary, size=15))
        self._template_btn.setIcon(build_ui_icon("template", tokens.text_primary, size=15))
        self._open_json_btn.setIcon(build_ui_icon("pencil", tokens.text_primary, size=15))
        self._sync_btn.setIcon(build_ui_icon("refresh", tokens.text_primary, size=15))
        self._clear_btn.setIcon(build_ui_icon("trash", tokens.status_invalid, size=15))

    def set_context_options(self, options: ContextOptions) -> None:
        """Populate placement, slug style, and missing policy controls."""
        self._suppress_emit = True
        try:
            self._placement_buttons[options.placement].setChecked(True)
            style_idx = self._style_combo.findData(
                options.slug_style, flags=Qt.MatchFlag.MatchExactly
            )
            if style_idx >= 0:
                self._style_combo.setCurrentIndex(style_idx)
            missing_idx = self._missing_combo.findData(
                options.on_missing, flags=Qt.MatchFlag.MatchExactly
            )
            if missing_idx >= 0:
                self._missing_combo.setCurrentIndex(missing_idx)
        finally:
            self._suppress_emit = False

    def current_options(self) -> ContextOptions:
        """Return immutable ContextOptions from the current widget state."""
        placement = ContextPlacement.END
        for item, radio in self._placement_buttons.items():
            if radio.isChecked():
                placement = item
                break
        return ContextOptions(
            placement=placement,
            slug_style=self._style_combo.currentData(),
            on_missing=self._missing_combo.currentData(),
        )

    def set_loaded_summary(self, summary: str) -> None:
        """Mount context policies and Clear action only when a context file is loaded."""
        self._status_label.setVisible(False)
        self._status_label.clear()
        self._has_context = bool(summary)
        if self._has_context:
            self._drop_hint_label.setText(summary)
            self._drop_subhint_label.setVisible(False)
            self._clear_btn.setVisible(True)
            self._controls_container.setVisible(True)
            self._close_prompt_btn.setVisible(False)
            self.set_expanded(True)
        else:
            self._drop_hint_label.setText(UiStrings.context_drop_hint())
            self._drop_subhint_label.setText(UiStrings.context_drop_subhint())
            self._drop_subhint_label.setVisible(True)
            self._open_json_btn.setVisible(False)
            self._sync_btn.setVisible(False)
            self._clear_btn.setVisible(False)
            self._controls_container.setVisible(False)
            self._close_prompt_btn.setVisible(True)
            self.set_expanded(False)
        self._stack.updateGeometry()

    def set_sync_target(self, filename: str, is_loaded: bool) -> None:
        """Show Sync and Edit JSON actions when a context or template file path is tracked."""
        has_target = bool(filename)
        self._open_json_btn.setVisible(has_target)
        self._sync_btn.setVisible(has_target)
        if has_target and not is_loaded and not self._has_context:
            self._drop_hint_label.setText(UiStrings.template_sync_hint(filename))
            self._drop_subhint_label.setVisible(False)
            self.set_expanded(True)
        self._stack.updateGeometry()

    def show_inline_error(self, message: str) -> None:
        """Display non-modal inline JSON validation error without dialog boxes."""
        self.set_expanded(True)
        self._status_label.setText(message)
        self._status_label.setVisible(True)
        self._stack.updateGeometry()

    def set_expanded(self, expanded: bool) -> None:
        """Switch between quiet context prompt and expanded dropzone card."""
        self._set_active_page(_PAGE_DROP if expanded else _PAGE_PROMPT)

    def is_expanded(self) -> bool:
        """Return whether the dropzone view is currently shown."""
        return self._stack.currentIndex() == _PAGE_DROP

    def _set_active_page(self, index: int) -> None:
        self._stack.setCurrentIndex(index)
        self._stack.updateGeometry()

    def _on_radio_toggled(self, _button_id: int, checked: bool) -> None:
        if checked:
            self._emit_options()

    def _emit_options(self) -> None:
        if not self._suppress_emit:
            self.context_options_changed.emit(self.current_options())
