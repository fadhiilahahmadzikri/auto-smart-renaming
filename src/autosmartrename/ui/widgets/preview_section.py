"""Preview table widget encapsulating dry-run view, warning banner, and inline editing."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QPoint, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from autosmartrename.ui.preview_model import (
    COL_NEW_NAME,
    COL_ORIGINAL,
    COL_STATE,
    PreviewTableModel,
)
from autosmartrename.ui.strings import UiStrings
from autosmartrename.ui.theme import LIGHT_TOKENS, ThemeTokens
from autosmartrename.ui.widgets.preview_delegate import PreviewEditDelegate

if TYPE_CHECKING:
    from autosmartrename.core.models import RenamePlan

_STATE_COLUMN_WIDTH = 140


class PreviewSection(QWidget):
    """Dry-run preview table section supporting inline overrides and conflict highlighting."""

    manual_override_requested = pyqtSignal(object, str, arguments=())
    reset_manual_edits_requested = pyqtSignal(arguments=())

    def __init__(
        self,
        *,
        tokens: ThemeTokens = LIGHT_TOKENS,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)  # type: ignore[arg-type]  # PyQt6 6.12 stub types parent as Self
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)

        heading_row = QHBoxLayout()
        heading_row.setSpacing(8)
        heading = QLabel(UiStrings.preview_heading(), self)
        heading.setProperty("sectionTitle", True)
        heading_row.addWidget(heading)

        self._plan_warning_label = QLabel(self)
        self._plan_warning_label.setProperty("warningText", True)
        self._plan_warning_label.setVisible(False)
        heading_row.addWidget(self._plan_warning_label)
        heading_row.addStretch(1)

        self._reset_edits_btn = QPushButton(self)
        self._reset_edits_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._reset_edits_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._reset_edits_btn.setVisible(False)
        heading_row.addWidget(self._reset_edits_btn)
        root.addLayout(heading_row)

        self._model = PreviewTableModel(tokens=tokens, parent=self)
        self._delegate = PreviewEditDelegate(self)

        self._table = QTableView(self)
        self._table.setModel(self._model)
        self._table.setItemDelegateForColumn(COL_NEW_NAME, self._delegate)
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self._table.setMouseTracking(True)
        self._table.setWordWrap(False)
        self._table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

        v_header = self._table.verticalHeader()
        if v_header is not None:
            v_header.setVisible(False)

        header = self._table.horizontalHeader()
        if header is not None:
            header.setSectionResizeMode(COL_ORIGINAL, QHeaderView.ResizeMode.Stretch)
            header.setSectionResizeMode(COL_NEW_NAME, QHeaderView.ResizeMode.Stretch)
            header.setSectionResizeMode(COL_STATE, QHeaderView.ResizeMode.Fixed)
        self._table.setColumnWidth(COL_STATE, _STATE_COLUMN_WIDTH)
        root.addWidget(self._table, 1)

        self._model.manual_override_requested.connect(self.manual_override_requested)
        self._reset_edits_btn.clicked.connect(self.reset_manual_edits_requested)
        self._table.customContextMenuRequested.connect(self._open_context_menu)

    @property
    def model(self) -> PreviewTableModel:
        return self._model

    @property
    def table(self) -> QTableView:
        return self._table

    def apply_tokens(self, tokens: ThemeTokens) -> None:
        """Refresh model foreground colors and inline pencil icon tints."""
        self._model.set_tokens(tokens)
        self._delegate.apply_tokens(tokens)
        viewport = self._table.viewport()
        if viewport is not None:
            viewport.update()

    def set_plan(self, rename_plan: RenamePlan) -> None:
        """Update table rows and plan warning banner."""
        self._model.set_plan(rename_plan)
        if rename_plan.warnings:
            warning_text = " | ".join(UiStrings.format_warning(w) for w in rename_plan.warnings)
            self._plan_warning_label.setText(warning_text)
            self._plan_warning_label.setVisible(True)
        else:
            self._plan_warning_label.clear()
            self._plan_warning_label.setVisible(False)

    def set_manual_edits_count(self, count: int) -> None:
        """Show Reset edits button only when one or more rows carry inline overrides."""
        if count > 0:
            self._reset_edits_btn.setText(UiStrings.reset_manual_edits_button(count))
            self._reset_edits_btn.setVisible(True)
        else:
            self._reset_edits_btn.setVisible(False)

    def _open_context_menu(self, pos: QPoint) -> None:
        idx = self._table.indexAt(pos)
        if not idx.isValid():
            return
        item = self._model.item_at(idx.row())
        if item is None:
            return
        menu = QMenu(self)
        edit_action = menu.addAction(UiStrings.edit_name_action())
        revert_action = (
            menu.addAction(UiStrings.revert_manual_edit_action()) if item.is_manual else None
        )
        viewport = self._table.viewport()
        global_pos = viewport.mapToGlobal(pos) if viewport is not None else self.mapToGlobal(pos)
        chosen = menu.exec(global_pos)
        if chosen is None:
            return
        if chosen == edit_action:
            self._table.edit(self._model.index(idx.row(), COL_NEW_NAME))
        elif revert_action is not None and chosen == revert_action:
            self.manual_override_requested.emit(item.source, "")
