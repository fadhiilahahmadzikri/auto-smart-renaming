"""Compact primary naming rules bar with conditional counter parameter controls."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QRadioButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from autosmartrename.core.enums import CounterPosition, Direction
from autosmartrename.core.models import CounterOptions
from autosmartrename.ui.strings import UiStrings
from autosmartrename.ui.widgets.number_stepper import NumberStepper

if TYPE_CHECKING:
    from autosmartrename.core.models import RenameOptions
    from autosmartrename.ui.theme import ThemeTokens

_COUNTER_START_MIN = -999_999
_COUNTER_START_MAX = 999_999
_COUNTER_STEP_MIN = 1
_COUNTER_STEP_MAX = 10_000
_COUNTER_WIDTH_MIN = 1
_COUNTER_WIDTH_MAX = 12
_RADIO_ID_OFF = 0
_RADIO_ID_INC = 1
_RADIO_ID_DEC = 2


class RulesPanel(QFrame):
    """Focused prefix, suffix, and counter bar hiding counter parameters when Off."""

    options_changed = pyqtSignal(arguments=())

    def __init__(self, initial: RenameOptions, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("panelCard", True)
        self._suppress_emit = False
        self._keep_original_stem = initial.keep_original_stem

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        self._prefix_edit = QLineEdit(self)
        self._prefix_edit.setPlaceholderText(UiStrings.prefix_placeholder())
        self._prefix_edit.setMinimumWidth(110)
        self._suffix_edit = QLineEdit(self)
        self._suffix_edit.setPlaceholderText(UiStrings.suffix_placeholder())
        self._suffix_edit.setMinimumWidth(110)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        top_row.addWidget(QLabel(UiStrings.prefix_label(), self))
        top_row.addWidget(self._prefix_edit, 1)
        top_row.addWidget(QLabel(UiStrings.suffix_label(), self))
        top_row.addWidget(self._suffix_edit, 1)

        top_row.addSpacing(6)
        radio_container = QWidget(self)
        radio_container.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Preferred)
        radio_row = QHBoxLayout(radio_container)
        radio_row.setContentsMargins(0, 0, 0, 0)
        radio_row.setSpacing(8)
        radio_row.addWidget(QLabel(UiStrings.counter_label(), radio_container))

        self._counter_off = QRadioButton(UiStrings.counter_off(), radio_container)
        self._counter_inc = QRadioButton(UiStrings.counter_increment(), radio_container)
        self._counter_dec = QRadioButton(UiStrings.counter_decrement(), radio_container)
        for radio in (self._counter_off, self._counter_inc, self._counter_dec):
            radio.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Preferred)

        self._counter_group = QButtonGroup(self)
        self._counter_group.addButton(self._counter_off, _RADIO_ID_OFF)
        self._counter_group.addButton(self._counter_inc, _RADIO_ID_INC)
        self._counter_group.addButton(self._counter_dec, _RADIO_ID_DEC)

        radio_row.addWidget(self._counter_off)
        radio_row.addWidget(self._counter_inc)
        radio_row.addWidget(self._counter_dec)
        top_row.addWidget(radio_container)
        root.addLayout(top_row)

        self._build_counter_details(root)
        self._connect_signals()
        self.set_options(initial)

    def _build_counter_details(self, root: QVBoxLayout) -> None:
        self._counter_details = QWidget(self)
        row = QHBoxLayout(self._counter_details)
        row.setContentsMargins(0, 2, 0, 0)
        row.setSpacing(8)

        self._start_spin = NumberStepper(
            minimum=_COUNTER_START_MIN,
            maximum=_COUNTER_START_MAX,
            parent=self._counter_details,
        )
        self._start_spin.setAccessibleName(UiStrings.counter_start())
        self._step_spin = NumberStepper(
            minimum=_COUNTER_STEP_MIN,
            maximum=_COUNTER_STEP_MAX,
            parent=self._counter_details,
        )
        self._step_spin.setAccessibleName(UiStrings.counter_step())
        self._width_spin = NumberStepper(
            minimum=_COUNTER_WIDTH_MIN,
            maximum=_COUNTER_WIDTH_MAX,
            parent=self._counter_details,
        )
        self._width_spin.setAccessibleName(UiStrings.counter_width())

        self._counter_pos_group = QWidget(self._counter_details)
        pos_row = QHBoxLayout(self._counter_pos_group)
        pos_row.setContentsMargins(8, 0, 0, 0)
        pos_row.setSpacing(8)
        self._counter_pos_combo = QComboBox(self._counter_pos_group)
        for pos_item in CounterPosition:
            self._counter_pos_combo.addItem(UiStrings.counter_pos_label_for(pos_item), pos_item)
        pos_row.addWidget(QLabel(UiStrings.counter_position_label(), self._counter_pos_group))
        pos_row.addWidget(self._counter_pos_combo)

        row.addWidget(QLabel(UiStrings.counter_start(), self._counter_details))
        row.addWidget(self._start_spin)
        row.addWidget(QLabel(UiStrings.counter_step(), self._counter_details))
        row.addWidget(self._step_spin)
        row.addWidget(QLabel(UiStrings.counter_width(), self._counter_details))
        row.addWidget(self._width_spin)
        row.addWidget(self._counter_pos_group)
        row.addStretch(1)

        self._counter_details.setVisible(False)
        root.addWidget(self._counter_details)

    def _connect_signals(self) -> None:
        self._prefix_edit.textChanged.connect(self._emit_changed)
        self._suffix_edit.textChanged.connect(self._emit_changed)
        self._counter_group.idToggled.connect(self._on_counter_mode_changed)
        self._start_spin.valueChanged.connect(self._emit_changed)
        self._step_spin.valueChanged.connect(self._emit_changed)
        self._width_spin.valueChanged.connect(self._emit_changed)
        self._counter_pos_combo.currentIndexChanged.connect(self._emit_changed)

    def set_options(self, options: RenameOptions) -> None:
        """Populate controls from domain RenameOptions without emitting signals."""
        self._suppress_emit = True
        try:
            self._keep_original_stem = options.keep_original_stem
            self._prefix_edit.setText(options.prefix)
            self._suffix_edit.setText(options.suffix)

            if not options.counter.enabled:
                self._counter_off.setChecked(True)
            elif options.counter.direction == Direction.INCREMENT:
                self._counter_inc.setChecked(True)
            else:
                self._counter_dec.setChecked(True)

            self._start_spin.setValue(options.counter.start)
            self._step_spin.setValue(options.counter.step)
            self._width_spin.setValue(options.counter.width)
            idx = self._counter_pos_combo.findData(
                options.counter.position, flags=Qt.MatchFlag.MatchExactly
            )
            if idx >= 0:
                self._counter_pos_combo.setCurrentIndex(idx)
            self._sync_counter_visibility()
        finally:
            self._suppress_emit = False

    def set_keep_original_stem(self, keep_original_stem: bool) -> None:
        """Show or hide Counter position depending on whether stem text is kept."""
        if self._keep_original_stem == keep_original_stem:
            return
        self._keep_original_stem = keep_original_stem
        self._sync_counter_visibility()

    def apply_tokens(self, tokens: ThemeTokens) -> None:
        """Propagate active theme tokens to numeric stepper icons."""
        self._start_spin.apply_tokens(tokens)
        self._step_spin.apply_tokens(tokens)
        self._width_spin.apply_tokens(tokens)

    def prefix(self) -> str:
        return self._prefix_edit.text()

    def suffix(self) -> str:
        return self._suffix_edit.text()

    def counter_options(self) -> CounterOptions:
        """Build immutable CounterOptions from current controls."""
        checked_id = self._counter_group.checkedId()
        enabled = checked_id != _RADIO_ID_OFF
        direction = Direction.DECREMENT if checked_id == _RADIO_ID_DEC else Direction.INCREMENT
        return CounterOptions(
            enabled=enabled,
            direction=direction,
            start=self._start_spin.value(),
            step=self._step_spin.value(),
            width=self._width_spin.value(),
            position=self._counter_pos_combo.currentData(),
        )

    def focus_widgets(self) -> tuple[QWidget, ...]:
        """Expose primary keyboard tab targets for MainWindow."""
        return (
            self._prefix_edit,
            self._suffix_edit,
            self._counter_off,
            self._counter_inc,
            self._counter_dec,
            self._start_spin,
            self._step_spin,
            self._width_spin,
            self._counter_pos_combo,
        )

    def _on_counter_mode_changed(self, button_id: int, checked: bool) -> None:
        if not checked:
            return
        self._sync_counter_visibility(enabled_override=button_id != _RADIO_ID_OFF)
        self._emit_changed()

    def _sync_counter_visibility(self, *, enabled_override: bool | None = None) -> None:
        enabled = (
            enabled_override
            if enabled_override is not None
            else (self._counter_group.checkedId() != _RADIO_ID_OFF)
        )
        self._counter_details.setVisible(enabled)
        self._counter_pos_group.setVisible(enabled and self._keep_original_stem)

    def _emit_changed(self) -> None:
        if not self._suppress_emit:
            self.options_changed.emit()
