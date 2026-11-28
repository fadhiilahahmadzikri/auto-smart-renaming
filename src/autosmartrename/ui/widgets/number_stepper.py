"""Accessible theme-aware numeric stepper widget with crisp vector minus/plus controls."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QEvent, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QFrame,
    QHBoxLayout,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QWidget,
)

from autosmartrename.ui.icons import build_ui_icon

if TYPE_CHECKING:
    from collections.abc import Callable

    from PyQt6.QtGui import QFocusEvent

    from autosmartrename.ui.theme import ThemeTokens

_STEPPER_MIN_INPUT_WIDTH = 34
_STEPPER_BUTTON_SIZE = 24
_STEPPER_ICON_SIZE = 12


class _FocusableSpinBox(QSpinBox):
    def __init__(
        self,
        on_focus_change: Callable[[bool], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_focus_change = on_focus_change

    def focusInEvent(self, e: QFocusEvent | None) -> None:
        super().focusInEvent(e)
        self._on_focus_change(True)

    def focusOutEvent(self, e: QFocusEvent | None) -> None:
        super().focusOutEvent(e)
        self._on_focus_change(False)


class NumberStepper(QFrame):
    """Numeric input framed with explicit minus and plus vector buttons."""

    valueChanged = pyqtSignal(int, arguments=())

    def __init__(
        self,
        *,
        minimum: int = 0,
        maximum: int = 999,
        value: int = 0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("numberStepper")
        self.setProperty("focused", False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 1, 2, 1)
        layout.setSpacing(2)

        self._minus_btn = QPushButton(self)
        self._minus_btn.setObjectName("stepperBtn")
        self._minus_btn.setFixedSize(_STEPPER_BUTTON_SIZE, _STEPPER_BUTTON_SIZE)
        self._minus_btn.setAutoRepeat(True)
        self._minus_btn.setAutoRepeatDelay(350)
        self._minus_btn.setAutoRepeatInterval(60)
        self._minus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._minus_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self._spin = _FocusableSpinBox(self._set_frame_focused, self)
        self._spin.setObjectName("stepperInput")
        self._spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self._spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._spin.setMinimumWidth(_STEPPER_MIN_INPUT_WIDTH)
        self._spin.setRange(minimum, maximum)
        self._spin.setValue(value)

        self._plus_btn = QPushButton(self)
        self._plus_btn.setObjectName("stepperBtn")
        self._plus_btn.setFixedSize(_STEPPER_BUTTON_SIZE, _STEPPER_BUTTON_SIZE)
        self._plus_btn.setAutoRepeat(True)
        self._plus_btn.setAutoRepeatDelay(350)
        self._plus_btn.setAutoRepeatInterval(60)
        self._plus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._plus_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        layout.addWidget(self._minus_btn)
        layout.addWidget(self._spin)
        layout.addWidget(self._plus_btn)

        self._minus_btn.clicked.connect(self._spin.stepDown)
        self._plus_btn.clicked.connect(self._spin.stepUp)
        self._spin.valueChanged.connect(self._on_spin_changed)
        self._sync_button_bounds()

    def value(self) -> int:
        """Return current integer value."""
        return self._spin.value()

    def setValue(self, value: int) -> None:
        """Set integer value, clamped to configured bounds."""
        self._spin.setValue(value)

    def setRange(self, minimum: int, maximum: int) -> None:
        """Update allowed [minimum, maximum] range."""
        self._spin.setRange(minimum, maximum)
        self._sync_button_bounds()

    def setAccessibleName(self, name: str | None) -> None:
        """Forward accessible name to underlying spin input and step buttons."""
        label = name or ""
        super().setAccessibleName(label)
        self._spin.setAccessibleName(label)
        self._minus_btn.setAccessibleName(f"Decrease {label}".strip())
        self._plus_btn.setAccessibleName(f"Increase {label}".strip())

    def apply_tokens(self, tokens: ThemeTokens) -> None:
        """Refresh crisp vector minus and plus glyphs when theme changes."""
        icon_color = tokens.text_primary if self.isEnabled() else tokens.text_muted
        self._minus_btn.setIcon(build_ui_icon("minus", icon_color, _STEPPER_ICON_SIZE))
        self._plus_btn.setIcon(build_ui_icon("plus", icon_color, _STEPPER_ICON_SIZE))
        self._sync_button_bounds()

    def focusInEvent(self, a0: QFocusEvent | None) -> None:
        super().focusInEvent(a0)
        self._spin.setFocus()

    def changeEvent(self, a0: QEvent | None) -> None:
        """Keep minus/plus boundary states synchronized when enabled state toggles."""
        super().changeEvent(a0)
        if a0 is not None and a0.type() == QEvent.Type.EnabledChange:
            self._sync_button_bounds()

    def _set_frame_focused(self, focused: bool) -> None:
        self.setProperty("focused", focused)
        style = self.style()
        if style is not None:
            style.unpolish(self)
            style.polish(self)

    def _on_spin_changed(self, value: int) -> None:
        self._sync_button_bounds()
        self.valueChanged.emit(value)

    def _sync_button_bounds(self) -> None:
        enabled = self.isEnabled()
        current = self._spin.value()
        self._minus_btn.setEnabled(enabled and current > self._spin.minimum())
        self._plus_btn.setEnabled(enabled and current < self._spin.maximum())
