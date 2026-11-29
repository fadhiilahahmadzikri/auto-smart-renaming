"""Programmatic uniform-stroke vector icon helpers painted with QPainter."""

from __future__ import annotations

import importlib.resources

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

_DEFAULT_STROKE = 1.65


def build_ui_icon(name: str, color_hex: str, size: int = 16) -> QIcon:
    """Render a crisp theme-tinted monochrome icon onto a QPixmap at 1x and 2x scale."""
    icon = QIcon()
    color = QColor(color_hex)
    for dpr in (1, 2):
        px = size * dpr
        pixmap = QPixmap(px, px)
        pixmap.setDevicePixelRatio(float(dpr))
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(color, _DEFAULT_STROKE, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.scale(size / 24.0, size / 24.0)
        _draw_glyph(painter, name)
        painter.end()
        icon.addPixmap(pixmap)
    return icon


def _draw_close(p: QPainter) -> None:
    p.drawLine(QPointF(6, 6), QPointF(18, 18))
    p.drawLine(QPointF(18, 6), QPointF(6, 18))


def _draw_file_add(p: QPainter) -> None:
    path = QPainterPath()
    path.moveTo(14, 3)
    path.lineTo(7, 3)
    path.quadTo(5, 3, 5, 5)
    path.lineTo(5, 19)
    path.quadTo(5, 21, 7, 21)
    path.lineTo(17, 21)
    path.quadTo(19, 21, 19, 19)
    path.lineTo(19, 8)
    path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(14, 3), QPointF(14, 8))
    p.drawLine(QPointF(14, 8), QPointF(19, 8))
    p.drawLine(QPointF(12, 11.5), QPointF(12, 17.5))
    p.drawLine(QPointF(9, 14.5), QPointF(15, 14.5))


def _draw_trash(p: QPainter) -> None:
    p.drawLine(QPointF(4, 7), QPointF(20, 7))
    p.drawLine(QPointF(9, 7), QPointF(9, 4))
    p.drawLine(QPointF(9, 4), QPointF(15, 4))
    p.drawLine(QPointF(15, 4), QPointF(15, 7))
    body = QPainterPath()
    body.moveTo(6, 7)
    body.lineTo(7.2, 19.2)
    body.quadTo(7.4, 21, 9.2, 21)
    body.lineTo(14.8, 21)
    body.quadTo(16.6, 21, 16.8, 19.2)
    body.lineTo(18, 7)
    p.drawPath(body)
    p.drawLine(QPointF(10, 11), QPointF(10, 17))
    p.drawLine(QPointF(14, 11), QPointF(14, 17))


def _draw_sliders(p: QPainter) -> None:
    for y, cx in ((6.0, 9.0), (12.0, 15.0), (18.0, 10.0)):
        p.drawLine(QPointF(4, y), QPointF(cx - 2.2, y))
        p.drawLine(QPointF(cx + 2.2, y), QPointF(20, y))
        p.drawEllipse(QPointF(cx, y), 2.1, 2.1)


def _draw_save(p: QPainter) -> None:
    p.drawRoundedRect(QRectF(4, 4, 16, 16), 2.5, 2.5)
    p.drawRect(QRectF(8, 4, 7, 5.5))
    p.drawRect(QRectF(7.5, 13.5, 9, 6.5))


def _draw_braces(p: QPainter) -> None:
    p.drawRoundedRect(QRectF(4, 4, 16, 16), 3.0, 3.0)
    left = QPainterPath()
    left.moveTo(10, 8)
    left.quadTo(8, 8, 8, 10)
    left.lineTo(8, 11.2)
    left.quadTo(8, 12, 7, 12)
    left.quadTo(8, 12, 8, 12.8)
    left.lineTo(8, 14)
    left.quadTo(8, 16, 10, 16)
    p.drawPath(left)
    right = QPainterPath()
    right.moveTo(14, 8)
    right.quadTo(16, 8, 16, 10)
    right.lineTo(16, 11.2)
    right.quadTo(16, 12, 17, 12)
    right.quadTo(16, 12, 16, 12.8)
    right.lineTo(16, 14)
    right.quadTo(16, 16, 14, 16)
    p.drawPath(right)


def _draw_folder(p: QPainter) -> None:
    folder = QPainterPath()
    folder.moveTo(3, 7)
    folder.quadTo(3, 5, 5, 5)
    folder.lineTo(9.5, 5)
    folder.lineTo(11.5, 7.5)
    folder.lineTo(19, 7.5)
    folder.quadTo(21, 7.5, 21, 9.5)
    folder.lineTo(21, 18)
    folder.quadTo(21, 20, 19, 20)
    folder.lineTo(5, 20)
    folder.quadTo(3, 20, 3, 18)
    folder.closeSubpath()
    p.drawPath(folder)


def _draw_template(p: QPainter) -> None:
    p.drawRoundedRect(QRectF(5, 3, 14, 18), 2.5, 2.5)
    p.drawLine(QPointF(8.5, 8.5), QPointF(15.5, 8.5))
    p.drawLine(QPointF(8.5, 12.5), QPointF(15.5, 12.5))
    p.drawLine(QPointF(8.5, 16.5), QPointF(12.5, 16.5))


def _draw_plus(p: QPainter) -> None:
    p.drawLine(QPointF(12.0, 5.5), QPointF(12.0, 18.5))
    p.drawLine(QPointF(5.5, 12.0), QPointF(18.5, 12.0))


def _draw_minus(p: QPainter) -> None:
    p.drawLine(QPointF(5.5, 12.0), QPointF(18.5, 12.0))


def _draw_pencil(p: QPainter) -> None:
    pen_path = QPainterPath()
    pen_path.moveTo(4.5, 19.5)
    pen_path.lineTo(5.6, 15.1)
    pen_path.lineTo(16.6, 4.1)
    pen_path.quadTo(17.8, 2.9, 19.0, 4.1)
    pen_path.lineTo(19.9, 5.0)
    pen_path.quadTo(21.1, 6.2, 19.9, 7.4)
    pen_path.lineTo(8.9, 18.4)
    pen_path.closeSubpath()
    p.drawPath(pen_path)
    p.drawLine(QPointF(14.5, 6.2), QPointF(17.8, 9.5))


def _draw_refresh(p: QPainter) -> None:
    p.drawArc(QRectF(4.5, 4.5, 15.0, 15.0), 35 * 16, 285 * 16)
    head = QPainterPath()
    head.moveTo(19.0, 5.0)
    head.lineTo(19.0, 9.5)
    head.lineTo(14.5, 9.5)
    p.drawPath(head)


def _draw_github(p: QPainter) -> None:
    p.save()
    color = p.pen().color()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    mark = QPainterPath()
    mark.moveTo(12.0, 2.0)
    mark.cubicTo(6.48, 2.0, 2.0, 6.48, 2.0, 12.02)
    mark.cubicTo(2.0, 16.44, 4.86, 20.20, 8.84, 21.52)
    mark.cubicTo(9.34, 21.61, 9.52, 21.30, 9.52, 21.04)
    mark.cubicTo(9.52, 20.80, 9.51, 20.17, 9.51, 19.34)
    mark.cubicTo(6.73, 19.94, 6.14, 17.99, 6.14, 17.99)
    mark.cubicTo(5.69, 16.84, 5.03, 16.53, 5.03, 16.53)
    mark.cubicTo(4.12, 15.91, 5.10, 15.92, 5.10, 15.92)
    mark.cubicTo(6.10, 15.99, 6.63, 16.95, 6.63, 16.95)
    mark.cubicTo(7.52, 18.48, 8.97, 18.04, 9.54, 17.78)
    mark.cubicTo(9.63, 17.14, 9.89, 16.70, 10.18, 16.45)
    mark.cubicTo(7.96, 16.19, 5.62, 15.33, 5.62, 11.50)
    mark.cubicTo(5.62, 10.40, 6.01, 9.51, 6.65, 8.81)
    mark.cubicTo(6.55, 8.55, 6.20, 7.53, 6.75, 6.16)
    mark.cubicTo(6.75, 6.16, 7.59, 5.89, 9.50, 7.18)
    mark.cubicTo(10.30, 6.96, 11.15, 6.85, 12.00, 6.84)
    mark.cubicTo(12.85, 6.85, 13.70, 6.96, 14.50, 7.18)
    mark.cubicTo(16.41, 5.89, 17.25, 6.16, 17.25, 6.16)
    mark.cubicTo(17.80, 7.53, 17.45, 8.55, 17.35, 8.81)
    mark.cubicTo(17.99, 9.51, 18.38, 10.40, 18.38, 11.50)
    mark.cubicTo(18.38, 15.34, 16.04, 16.19, 13.81, 16.44)
    mark.cubicTo(14.17, 16.75, 14.49, 17.36, 14.49, 18.30)
    mark.cubicTo(14.49, 19.63, 14.48, 20.71, 14.48, 21.04)
    mark.cubicTo(14.48, 21.31, 14.66, 21.62, 15.17, 21.52)
    mark.cubicTo(19.14, 20.19, 22.00, 16.44, 22.00, 12.02)
    mark.cubicTo(22.00, 6.48, 17.52, 2.0, 12.00, 2.0)
    mark.closeSubpath()
    p.drawPath(mark)
    p.restore()


_GLYPH_DRAWERS = {
    "file_add": _draw_file_add,
    "trash": _draw_trash,
    "sliders": _draw_sliders,
    "save": _draw_save,
    "braces": _draw_braces,
    "folder": _draw_folder,
    "template": _draw_template,
    "close": _draw_close,
    "plus": _draw_plus,
    "minus": _draw_minus,
    "refresh": _draw_refresh,
    "github": _draw_github,
    "pencil": _draw_pencil,
}


def _draw_glyph(p: QPainter, name: str) -> None:
    drawer = _GLYPH_DRAWERS.get(name)
    if drawer is not None:
        drawer(p)


def load_window_icon() -> QIcon:
    """Load the bundled application icon cleanly across source and frozen builds."""
    try:
        resource = importlib.resources.files("autosmartrename.ui.resources").joinpath("asr.ico")
    except ModuleNotFoundError:
        return QIcon()
    with importlib.resources.as_file(resource) as icon_path:
        return QIcon(str(icon_path)) if icon_path.exists() else QIcon()
