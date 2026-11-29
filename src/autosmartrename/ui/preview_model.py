"""Editable QAbstractTableModel backing the dry-run preview table."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, QObject, Qt, pyqtSignal
from PyQt6.QtGui import QFont

from autosmartrename.ui.constants import PREVIEW_COLUMN_COUNT
from autosmartrename.ui.strings import UiStrings
from autosmartrename.ui.theme import LIGHT_TOKENS, ThemeTokens, status_foreground_color

if TYPE_CHECKING:
    from collections.abc import Sequence

    from autosmartrename.core.models import RenamePlan, RenamePlanItem

COL_ORIGINAL = 0
COL_NEW_NAME = 1
COL_STATE = 2
MANUAL_OVERRIDE_ROLE = int(Qt.ItemDataRole.UserRole) + 1
ROW_STATUS_ROLE = int(Qt.ItemDataRole.UserRole) + 2


class PreviewTableModel(QAbstractTableModel):
    """Table model displaying Original -> editable New name -> State rows."""

    manual_override_requested = pyqtSignal(object, str, arguments=())

    def __init__(
        self,
        *,
        tokens: ThemeTokens = LIGHT_TOKENS,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._items: tuple[RenamePlanItem, ...] = ()
        self._tokens = tokens

    def set_tokens(self, tokens: ThemeTokens) -> None:
        """Update color tokens and refresh visible foreground colors."""
        self._tokens = tokens
        if self._items:
            top_left = self.index(0, COL_NEW_NAME)
            bottom_right = self.index(len(self._items) - 1, COL_STATE)
            self.dataChanged.emit(top_left, bottom_right, [Qt.ItemDataRole.ForegroundRole])

    def set_plan(self, rename_plan: RenamePlan) -> None:
        """Replace displayed rows cleanly using reset notification."""
        self.beginResetModel()
        self._items = rename_plan.items
        self.endResetModel()

    def clear(self) -> None:
        """Clear all rows."""
        self.beginResetModel()
        self._items = ()
        self.endResetModel()

    def items(self) -> Sequence[RenamePlanItem]:
        """Return current planned items."""
        return self._items

    def item_at(self, row: int) -> RenamePlanItem | None:
        """Return planned item at row, or None when out of range."""
        if 0 <= row < len(self._items):
            return self._items[row]
        return None

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        if parent.isValid():
            return 0
        return len(self._items)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        if parent.isValid():
            return 0
        return PREVIEW_COLUMN_COUNT

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        base = super().flags(index)
        if not index.isValid() or not (0 <= index.row() < len(self._items)):
            return base
        if index.column() == COL_NEW_NAME:
            return base | Qt.ItemFlag.ItemIsEditable
        return base

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> object:
        if orientation != Qt.Orientation.Horizontal or role != Qt.ItemDataRole.DisplayRole:
            return None
        headers = {
            COL_ORIGINAL: UiStrings.col_original(),
            COL_NEW_NAME: UiStrings.col_new_name(),
            COL_STATE: UiStrings.col_state(),
        }
        return headers.get(section)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if not index.isValid():
            return None
        item = self.item_at(index.row())
        if item is None:
            return None
        return self._value_for_role(item, index.column(), role)

    def _value_for_role(self, item: RenamePlanItem, col: int, role: int) -> object:
        if role == Qt.ItemDataRole.DisplayRole:
            return self._display_value(item, col)
        if role == Qt.ItemDataRole.EditRole and col == COL_NEW_NAME:
            return item.target.name if item.target is not None else item.source.name
        if role == Qt.ItemDataRole.ToolTipRole:
            return self._tooltip_value(item, col)
        if role == Qt.ItemDataRole.ForegroundRole and col == COL_STATE:
            return status_foreground_color(item.status, self._tokens)
        if role == Qt.ItemDataRole.FontRole and col == COL_NEW_NAME and item.is_manual:
            font = QFont()
            font.setItalic(True)
            return font
        role_map: dict[int, object] = {
            MANUAL_OVERRIDE_ROLE: item.is_manual,
            ROW_STATUS_ROLE: item.status,
        }
        return role_map.get(role)

    def setData(
        self,
        index: QModelIndex,
        value: object,
        role: int = Qt.ItemDataRole.EditRole,
    ) -> bool:
        if role != Qt.ItemDataRole.EditRole or not index.isValid():
            return False
        if index.column() != COL_NEW_NAME:
            return False
        item = self.item_at(index.row())
        if item is None:
            return False
        self.manual_override_requested.emit(item.source, str(value))
        return True

    @staticmethod
    def _display_value(item: RenamePlanItem, col: int) -> str:
        if col == COL_ORIGINAL:
            return item.source.name
        if col == COL_NEW_NAME:
            return item.target.name if item.target is not None else "-"
        if col == COL_STATE:
            return UiStrings.plan_status_label(item.status)
        return ""

    @staticmethod
    def _tooltip_value(item: RenamePlanItem, col: int) -> str:
        if col == COL_ORIGINAL:
            return str(item.source)
        if col == COL_NEW_NAME:
            hint = (
                UiStrings.manual_edit_tooltip()
                if item.is_manual
                else UiStrings.editable_cell_tooltip()
            )
            return f"{item.target}\n{hint}" if item.target is not None else hint
        if item.issues:
            return "\n".join(UiStrings.format_issue(issue) for issue in item.issues)
        return UiStrings.plan_status_label(item.status)
