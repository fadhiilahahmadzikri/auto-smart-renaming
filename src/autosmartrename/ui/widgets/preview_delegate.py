"""Custom item delegate rendering an inline pencil edit button on New name cells."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QAbstractItemModel, QEvent, QModelIndex, QRect, Qt
from PyQt6.QtGui import QColor, QIcon, QMouseEvent, QPainter
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QLineEdit,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from autosmartrename.core.enums import PlanStatus
from autosmartrename.ui.icons import build_ui_icon
from autosmartrename.ui.preview_model import MANUAL_OVERRIDE_ROLE, ROW_STATUS_ROLE
from autosmartrename.ui.theme import LIGHT_TOKENS, ThemeTokens

if TYPE_CHECKING:
    from PyQt6.QtCore import QObject

_PENCIL_SIZE = 14
_PENCIL_RIGHT_PAD = 8
_TEXT_LEFT_PAD = 6
_TEXT_RIGHT_RESERVE = _PENCIL_SIZE + _PENCIL_RIGHT_PAD + 8


class PreviewEditDelegate(QStyledItemDelegate):
    """Paints a clickable pencil affordance and provides Explorer-style stem preselection."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._tokens = LIGHT_TOKENS
        self._refresh_icons()

    def apply_tokens(self, tokens: ThemeTokens) -> None:
        """Update pencil icons when the active theme palette changes."""
        self._tokens = tokens
        self._refresh_icons()

    def _refresh_icons(self) -> None:
        self._icon_muted = build_ui_icon("pencil", self._tokens.text_muted, size=_PENCIL_SIZE)
        self._icon_accent = build_ui_icon("pencil", self._tokens.accent, size=_PENCIL_SIZE)
        self._icon_conflict = build_ui_icon(
            "pencil", self._tokens.status_conflict, size=_PENCIL_SIZE
        )

    def paint(
        self,
        painter: QPainter | None,
        option: QStyleOptionViewItem,
        index: QModelIndex,
    ) -> None:
        if painter is None:
            return
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text = opt.text
        opt.text = ""

        style = opt.widget.style() if opt.widget is not None else QApplication.style()
        if style is not None:
            style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)

        painter.save()
        text_rect = opt.rect.adjusted(_TEXT_LEFT_PAD, 0, -_TEXT_RIGHT_RESERVE, 0)
        elided = opt.fontMetrics.elidedText(
            text, Qt.TextElideMode.ElideRight, max(0, text_rect.width())
        )
        painter.setPen(self._resolve_text_color(opt))
        painter.setFont(opt.font)
        painter.drawText(
            text_rect,
            int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
            elided,
        )

        pencil_rect = self._pencil_rect(opt.rect)
        self._pick_pencil_icon(opt, index).paint(painter, pencil_rect)
        painter.restore()

    def createEditor(
        self,
        parent: QWidget | None,
        option: QStyleOptionViewItem,
        index: QModelIndex,
    ) -> QWidget | None:
        del option, index
        editor = QLineEdit(parent)
        editor.setObjectName("inlineRenameEditor")
        return editor

    def setEditorData(self, editor: QWidget | None, index: QModelIndex) -> None:
        if not isinstance(editor, QLineEdit):
            super().setEditorData(editor, index)
            return
        value = str(index.data(Qt.ItemDataRole.EditRole) or "")
        editor.setText(value)
        dot_index = value.rfind(".")
        if dot_index > 0:
            editor.setSelection(0, dot_index)
        else:
            editor.selectAll()

    def updateEditorGeometry(
        self,
        editor: QWidget | None,
        option: QStyleOptionViewItem,
        index: QModelIndex,
    ) -> None:
        del index
        if editor is not None:
            editor.setGeometry(option.rect.adjusted(1, 1, -1, -1))

    def editorEvent(
        self,
        event: QEvent | None,
        model: QAbstractItemModel | None,
        option: QStyleOptionViewItem,
        index: QModelIndex,
    ) -> bool:
        if (
            isinstance(event, QMouseEvent)
            and event.type() == QEvent.Type.MouseButtonRelease
            and event.button() == Qt.MouseButton.LeftButton
            and (index.flags() & Qt.ItemFlag.ItemIsEditable)
            and self._pencil_rect(option.rect).adjusted(-4, -4, 4, 4).contains(event.pos())
            and isinstance(option.widget, QAbstractItemView)
        ):
            option.widget.edit(index)
            return True
        return super().editorEvent(event, model, option, index)

    def _pick_pencil_icon(self, opt: QStyleOptionViewItem, index: QModelIndex) -> QIcon:
        row_status = index.data(ROW_STATUS_ROLE)
        if row_status in {PlanStatus.CONFLICT, PlanStatus.INVALID}:
            return self._icon_conflict
        is_manual = bool(index.data(MANUAL_OVERRIDE_ROLE))
        hovered = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        if is_manual or hovered or selected:
            return self._icon_accent
        return self._icon_muted

    @staticmethod
    def _pencil_rect(cell_rect: QRect) -> QRect:
        x = cell_rect.right() - _PENCIL_RIGHT_PAD - _PENCIL_SIZE
        y = cell_rect.top() + (cell_rect.height() - _PENCIL_SIZE) // 2
        return QRect(x, y, _PENCIL_SIZE, _PENCIL_SIZE)

    def _resolve_text_color(self, opt: QStyleOptionViewItem) -> QColor:
        if opt.state & QStyle.StateFlag.State_Selected:
            return opt.palette.highlightedText().color()
        return QColor(self._tokens.text_primary)
