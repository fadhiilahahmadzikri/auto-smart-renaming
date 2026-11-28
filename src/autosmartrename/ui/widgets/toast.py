"""Non-blocking inline toast banner with optional Undo action."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QSize, QTimer, pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from autosmartrename.ui.constants import TOAST_AUTO_HIDE_MS
from autosmartrename.ui.icons import build_ui_icon
from autosmartrename.ui.strings import UiStrings

if TYPE_CHECKING:
    from autosmartrename.ui.theme import ThemeTokens


class ToastBanner(QFrame):
    """Inline notification bar offering quick Undo, custom CTA, or dismiss."""

    undo_clicked = pyqtSignal(arguments=())
    action_clicked = pyqtSignal(arguments=())

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("toastBanner", True)
        self.setVisible(False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(8)

        self._message_label = QLabel(self)
        self._message_label.setWordWrap(True)
        self._undo_btn = QPushButton(UiStrings.undo_action_button(), self)
        self._undo_btn.setVisible(False)
        self._action_btn = QPushButton(self)
        self._action_btn.setProperty("primary", True)
        self._action_btn.setVisible(False)
        self._close_btn = QPushButton(self)
        self._close_btn.setProperty("iconBtn", True)
        self._close_btn.setFixedSize(26, 26)
        self._close_btn.setIconSize(QSize(14, 14))

        layout.addWidget(self._message_label, 1)
        layout.addWidget(self._undo_btn)
        layout.addWidget(self._action_btn)
        layout.addWidget(self._close_btn)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(TOAST_AUTO_HIDE_MS)
        self._timer.timeout.connect(self.hide)

        self._undo_btn.clicked.connect(self._on_undo)
        self._action_btn.clicked.connect(self._on_action)
        self._close_btn.clicked.connect(self.hide)

    def apply_tokens(self, tokens: ThemeTokens) -> None:
        """Update vector dismiss icon tint to match active theme."""
        self._close_btn.setIcon(build_ui_icon("close", tokens.text_muted, size=14))

    def show_message(
        self,
        message: str,
        *,
        offer_undo: bool = False,
        action_label: str = "",
        is_error: bool = False,
        sticky: bool = False,
    ) -> None:
        """Display message banner and auto-hide transient notifications."""
        self._message_label.setProperty("errorText", is_error)
        style = self._message_label.style()
        if style is not None:
            style.unpolish(self._message_label)
            style.polish(self._message_label)
        self._message_label.setText(message)
        self._undo_btn.setVisible(offer_undo)
        if action_label:
            self._action_btn.setText(action_label)
            self._action_btn.setVisible(True)
        else:
            self._action_btn.setVisible(False)
        self.setVisible(True)
        if is_error or sticky:
            self._timer.stop()
        else:
            self._timer.start()

    def _on_undo(self) -> None:
        self.hide()
        self.undo_clicked.emit()

    def _on_action(self) -> None:
        self.action_clicked.emit()
