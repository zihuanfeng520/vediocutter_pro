"""Vector icon library rendered via QPainterPath (1.75px stroke, theme-colorable, zero emoji)."""

from typing import Dict, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

from ui import theme

_ICON_CACHE: Dict[Tuple[str, str, int], QIcon] = {}


def _draw_icon_path(painter: QPainter, name: str, color: QColor):
    pen = QPen(color, 1.75, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    if name == "play":
        p = QPainterPath()
        p.moveTo(7.5, 5.0)
        p.lineTo(18.5, 12.0)
        p.lineTo(7.5, 19.0)
        p.closeSubpath()
        painter.setBrush(color)
        painter.drawPath(p)

    elif name == "pause":
        painter.setBrush(color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(6.5, 5.0, 3.6, 14.0), 1.2, 1.2)
        painter.drawRoundedRect(QRectF(13.9, 5.0, 3.6, 14.0), 1.2, 1.2)

    elif name == "stop":
        painter.setBrush(color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(6.0, 6.0, 12.0, 12.0), 2.0, 2.0)

    elif name == "prev_frame":
        painter.drawLine(QPointF(6.5, 6.0), QPointF(6.5, 18.0))
        p = QPainterPath()
        p.moveTo(17.5, 6.5)
        p.lineTo(10.5, 12.0)
        p.lineTo(17.5, 17.5)
        p.closeSubpath()
        painter.drawPath(p)

    elif name == "next_frame":
        painter.drawLine(QPointF(17.5, 6.0), QPointF(17.5, 18.0))
        p = QPainterPath()
        p.moveTo(6.5, 6.5)
        p.lineTo(13.5, 12.0)
        p.lineTo(6.5, 17.5)
        p.closeSubpath()
        painter.drawPath(p)

    elif name == "step_back":
        p1 = QPainterPath()
        p1.moveTo(11.5, 6.5)
        p1.lineTo(5.5, 12.0)
        p1.lineTo(11.5, 17.5)
        p2 = QPainterPath()
        p2.moveTo(18.0, 6.5)
        p2.lineTo(12.0, 12.0)
        p2.lineTo(18.0, 17.5)
        painter.drawPath(p1)
        painter.drawPath(p2)

    elif name == "step_fwd":
        p1 = QPainterPath()
        p1.moveTo(6.0, 6.5)
        p1.lineTo(12.0, 12.0)
        p1.lineTo(6.0, 17.5)
        p2 = QPainterPath()
        p2.moveTo(12.5, 6.5)
        p2.lineTo(18.5, 12.0)
        p2.lineTo(12.5, 17.5)
        painter.drawPath(p1)
        painter.drawPath(p2)

    elif name == "loop_segment":
        # Repeat arrows
        p = QPainterPath()
        p.moveTo(17.0, 5.0)
        p.lineTo(20.0, 8.0)
        p.lineTo(17.0, 11.0)
        painter.drawPath(p)
        p2 = QPainterPath()
        p2.moveTo(4.5, 11.5)
        p2.lineTo(4.5, 9.5)
        p2.arcTo(QRectF(4.5, 8.0, 4.0, 4.0), 180, -90)
        p2.lineTo(19.5, 8.0)
        painter.drawPath(p2)

        p3 = QPainterPath()
        p3.moveTo(7.0, 19.0)
        p3.lineTo(4.0, 16.0)
        p3.lineTo(7.0, 13.0)
        painter.drawPath(p3)
        p4 = QPainterPath()
        p4.moveTo(19.5, 12.5)
        p4.lineTo(19.5, 14.5)
        p4.arcTo(QRectF(15.5, 12.0, 4.0, 4.0), 0, -90)
        p4.lineTo(4.5, 16.0)
        painter.drawPath(p4)

    elif name == "volume_on":
        p = QPainterPath()
        p.moveTo(4.5, 9.5)
        p.lineTo(8.5, 9.5)
        p.lineTo(13.0, 5.8)
        p.lineTo(13.0, 18.2)
        p.lineTo(8.5, 14.5)
        p.lineTo(4.5, 14.5)
        p.closeSubpath()
        painter.drawPath(p)
        painter.drawArc(QRectF(14.0, 8.5, 4.5, 7.0), -55 * 16, 110 * 16)
        painter.drawArc(QRectF(15.2, 5.8, 6.5, 12.4), -55 * 16, 110 * 16)

    elif name == "volume_mute":
        p = QPainterPath()
        p.moveTo(4.5, 9.5)
        p.lineTo(8.5, 9.5)
        p.lineTo(13.0, 5.8)
        p.lineTo(13.0, 18.2)
        p.lineTo(8.5, 14.5)
        p.lineTo(4.5, 14.5)
        p.closeSubpath()
        painter.drawPath(p)
        painter.drawLine(QPointF(16.0, 9.5), QPointF(20.5, 14.5))
        painter.drawLine(QPointF(20.5, 9.5), QPointF(16.0, 14.5))

    elif name == "folder":
        p = QPainterPath()
        p.moveTo(3.5, 7.0)
        p.lineTo(9.2, 7.0)
        p.lineTo(11.2, 9.2)
        p.lineTo(20.5, 9.2)
        p.lineTo(20.5, 18.2)
        p.lineTo(3.5, 18.2)
        p.closeSubpath()
        painter.drawPath(p)

    elif name == "file_video":
        painter.drawRoundedRect(QRectF(4.0, 5.5, 16.0, 13.0), 2.2, 2.2)
        p = QPainterPath()
        p.moveTo(10.0, 9.2)
        p.lineTo(15.2, 12.0)
        p.lineTo(10.0, 14.8)
        p.closeSubpath()
        painter.drawPath(p)

    elif name == "refresh":
        painter.drawArc(QRectF(5.0, 5.0, 14.0, 14.0), 35 * 16, 295 * 16)
        p = QPainterPath()
        p.moveTo(16.2, 4.5)
        p.lineTo(18.8, 7.8)
        p.lineTo(14.8, 8.2)
        painter.drawPath(p)

    elif name == "search":
        painter.drawEllipse(QRectF(5.0, 5.0, 11.0, 11.0))
        painter.drawLine(QPointF(14.8, 14.8), QPointF(19.2, 19.2))

    elif name == "trash":
        painter.drawLine(QPointF(4.5, 7.0), QPointF(19.5, 7.0))
        painter.drawLine(QPointF(9.0, 7.0), QPointF(9.6, 4.5))
        painter.drawLine(QPointF(15.0, 7.0), QPointF(14.4, 4.5))
        painter.drawLine(QPointF(9.6, 4.5), QPointF(14.4, 4.5))
        p = QPainterPath()
        p.moveTo(6.5, 7.0)
        p.lineTo(7.4, 19.0)
        p.lineTo(16.6, 19.0)
        p.lineTo(17.5, 7.0)
        painter.drawPath(p)
        painter.drawLine(QPointF(10.2, 10.2), QPointF(10.2, 15.8))
        painter.drawLine(QPointF(13.8, 10.2), QPointF(13.8, 15.8))

    elif name == "lock":
        painter.drawRoundedRect(QRectF(5.5, 11.0, 13.0, 8.5), 2.0, 2.0)
        painter.drawArc(QRectF(8.0, 5.0, 8.0, 10.0), 0, 180 * 16)

    elif name == "plus":
        painter.drawLine(QPointF(12.0, 5.5), QPointF(12.0, 18.5))
        painter.drawLine(QPointF(5.5, 12.0), QPointF(18.5, 12.0))

    elif name == "close":
        painter.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
        painter.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))

    elif name == "chevron_left":
        p = QPainterPath()
        p.moveTo(15.0, 6.0)
        p.lineTo(9.0, 12.0)
        p.lineTo(15.0, 18.0)
        painter.drawPath(p)

    elif name == "chevron_right":
        p = QPainterPath()
        p.moveTo(9.0, 6.0)
        p.lineTo(15.0, 12.0)
        p.lineTo(9.0, 18.0)
        painter.drawPath(p)

    elif name == "sidebar_left":
        painter.drawRoundedRect(QRectF(4.0, 5.0, 16.0, 14.0), 2.0, 2.0)
        painter.drawLine(QPointF(9.5, 5.0), QPointF(9.5, 19.0))

    elif name == "sidebar_right":
        painter.drawRoundedRect(QRectF(4.0, 5.0, 16.0, 14.0), 2.0, 2.0)
        painter.drawLine(QPointF(14.5, 5.0), QPointF(14.5, 19.0))

    elif name == "keyboard":
        painter.drawRoundedRect(QRectF(3.5, 6.5, 17.0, 11.0), 2.2, 2.2)
        for x in (6.8, 10.2, 13.6, 17.0):
            painter.drawPoint(QPointF(x, 10.0))
        painter.drawLine(QPointF(8.0, 14.0), QPointF(16.0, 14.0))

    elif name == "cpu":
        painter.drawRoundedRect(QRectF(7.0, 7.0, 10.0, 10.0), 1.8, 1.8)
        for pos in (9.5, 14.5):
            painter.drawLine(QPointF(pos, 4.2), QPointF(pos, 7.0))
            painter.drawLine(QPointF(pos, 17.0), QPointF(pos, 19.8))
            painter.drawLine(QPointF(4.2, pos), QPointF(7.0, pos))
            painter.drawLine(QPointF(17.0, pos), QPointF(19.8, pos))

    elif name == "mark_in":
        p = QPainterPath()
        p.moveTo(14.5, 5.5)
        p.lineTo(9.5, 5.5)
        p.lineTo(9.5, 18.5)
        p.lineTo(14.5, 18.5)
        painter.drawPath(p)

    elif name == "mark_out":
        p = QPainterPath()
        p.moveTo(9.5, 5.5)
        p.lineTo(14.5, 5.5)
        p.lineTo(14.5, 18.5)
        p.lineTo(9.5, 18.5)
        painter.drawPath(p)

    elif name == "jump_to":
        painter.drawEllipse(QRectF(9.0, 9.0, 6.0, 6.0))
        painter.drawLine(QPointF(12.0, 4.5), QPointF(12.0, 7.5))
        painter.drawLine(QPointF(12.0, 16.5), QPointF(12.0, 19.5))
        painter.drawLine(QPointF(4.5, 12.0), QPointF(7.5, 12.0))
        painter.drawLine(QPointF(16.5, 12.0), QPointF(19.5, 12.0))

    elif name == "scissors":
        painter.drawEllipse(QRectF(4.5, 5.0, 4.5, 4.5))
        painter.drawEllipse(QRectF(4.5, 14.5, 4.5, 4.5))
        painter.drawLine(QPointF(8.6, 8.6), QPointF(19.0, 17.0))
        painter.drawLine(QPointF(8.6, 15.4), QPointF(19.0, 7.0))


def render_pixmap(name: str, color: str = theme.TEXT_PRIMARY, size: int = 18) -> QPixmap:
    dpr = 2
    px = size * dpr
    pix = QPixmap(px, px)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    scale = px / 24.0
    painter.scale(scale, scale)
    _draw_icon_path(painter, name, QColor(color))
    painter.end()
    pix.setDevicePixelRatio(dpr)
    return pix


def get_icon(name: str, color: str = theme.TEXT_PRIMARY, size: int = 18) -> QIcon:
    key = (name, color, size)
    cached = _ICON_CACHE.get(key)
    if cached is not None:
        return cached
    icon = QIcon()
    icon.addPixmap(render_pixmap(name, color, size), QIcon.Mode.Normal)
    icon.addPixmap(render_pixmap(name, theme.TEXT_DISABLED, size), QIcon.Mode.Disabled)
    _ICON_CACHE[key] = icon
    return icon
