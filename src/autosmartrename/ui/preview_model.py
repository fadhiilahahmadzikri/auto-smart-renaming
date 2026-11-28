"""Virtualized QAbstractTableModel backing the dry-run preview table."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, QObject, Qt

from autosmartrename.ui.constants import PREVIEW_COLUMN_COUNT
from autosmartrename.ui.strings import UiStrings
from autosmartrename.ui.theme import LIGHT_TOKENS, ThemeTokens, status_foreground_color

if TYPE_CHECKING:
    from collections.abc import Sequence

    from autosmartrename.core.models import RenamePlan, RenamePlanItem

_COL_ORIGINAL = 0
_COL_NEW_NAME = 1
_COL_STATE = 2


class PreviewTableModel(QAbstractTableModel):
    """Read-only table model displaying Original -> New name -> State rows."""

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
            top_left = self.index(0, _COL_STATE)
            bottom_right = self.index(len(self._items) - 1, _COL_STATE)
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

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        if parent.isValid():
            return 0
        return len(self._items)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        if parent.isValid():
            return 0
        return PREVIEW_COLUMN_COUNT

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> object:
        if orientation != Qt.Orientation.Horizontal or role != Qt.ItemDataRole.DisplayRole:
            return None
        headers = {
            _COL_ORIGINAL: UiStrings.col_original(),
            _COL_NEW_NAME: UiStrings.col_new_name(),
            _COL_STATE: UiStrings.col_state(),
        }
        return headers.get(section)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if not index.isValid():
            return None
        row = index.row()
        if row < 0 or row >= len(self._items):
            return None

        item = self._items[row]
        col = index.column()

        if role == Qt.ItemDataRole.DisplayRole:
            return self._display_value(item, col)
        if role == Qt.ItemDataRole.ToolTipRole:
            return self._tooltip_value(item, col)
        if role == Qt.ItemDataRole.ForegroundRole and col == _COL_STATE:
            return status_foreground_color(item.status, self._tokens)
        return None

    @staticmethod
    def _display_value(item: RenamePlanItem, col: int) -> str:
        if col == _COL_ORIGINAL:
            return item.source.name
        if col == _COL_NEW_NAME:
            return item.target.name if item.target is not None else "-"
        if col == _COL_STATE:
            return UiStrings.plan_status_label(item.status)
        return ""

    @staticmethod
    def _tooltip_value(item: RenamePlanItem, col: int) -> str:
        if col == _COL_ORIGINAL:
            return str(item.source)
        if col == _COL_NEW_NAME:
            return str(item.target) if item.target is not None else ""
        if item.issues:
            return "\n".join(UiStrings.format_issue(issue) for issue in item.issues)
        return UiStrings.plan_status_label(item.status)
