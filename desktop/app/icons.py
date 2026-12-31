"""Consistent vector line icons painted with QPainter (no external image assets)."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

NAV_ICONS = {
    "dashboard": "dashboard",
    "hardware": "hardware",
    "gaming": "gaming",
    "recording": "recording",
    "rgb": "rgb",
    "fan": "fan",
    "gpu": "gpu",
    "network": "network",
    "windows": "windows",
    "files": "files",
    "notifications": "notifications",
    "settings": "settings",
    "connection": "connection",
}

METRIC_ICONS = {
    "cpu_usage": "hardware",
    "gpu_usage": "gpu",
    "ram_usage": "ram",
    "disk_usage": "disk",
    "cpu_temp": "temp",
    "gpu_temp": "temp",
    "cpu_clock": "clock",
    "gpu_clock": "clock",
    "fan_rpm": "fan",
    "power": "power",
    "network": "network",
    "ping_ms": "ping",
    "fps": "fps",
    "uptime_s": "clock",
    "recording": "recording",
    "connection": "connection",
}


def _pen(color: QColor, width: float) -> QPen:
    pen = QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    return pen


def _poly(painter: QPainter, points: list[tuple[float, float]]) -> None:
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(QPointF(*point))
    painter.drawPath(path)


def _arc(painter: QPainter, rect: QRectF, start: float, sweep: float) -> None:
    path = QPainterPath()
    path.arcMoveTo(rect, start)
    path.arcTo(rect, start, sweep)
    painter.drawPath(path)


def _dot(painter: QPainter, x: float, y: float, radius: float, color: QColor) -> None:
    painter.save()
    painter.setPen(Qt.NoPen)
    painter.setBrush(QBrush(color))
    painter.drawEllipse(QPointF(x, y), radius, radius)
    painter.restore()


def paint_icon(painter: QPainter, name: str, rect: QRectF, color: QColor, stroke: float = 1.9) -> None:
    """Paint ``name`` inside ``rect`` using a 24x24 design grid."""
    size = max(1.0, min(rect.width(), rect.height()))
    scale = size / 24.0
    width = max(1.4, stroke / max(scale, 0.01))
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.translate(rect.x() + (rect.width() - size) / 2.0, rect.y() + (rect.height() - size) / 2.0)
    painter.scale(scale, scale)
    painter.setPen(_pen(color, width))
    painter.setBrush(Qt.NoBrush)
    c = color

    if name == "dashboard":
        for x, y in ((3.5, 3.5), (13.5, 3.5), (3.5, 13.5), (13.5, 13.5)):
            painter.drawRoundedRect(QRectF(x, y, 7, 7), 1.8, 1.8)
    elif name in {"hardware", "cpu"}:
        painter.drawRoundedRect(QRectF(7, 7, 10, 10), 2, 2)
        painter.drawRoundedRect(QRectF(10, 10, 4, 4), 1, 1)
        for v in (10.0, 14.0):
            painter.drawLine(QPointF(v, 3.5), QPointF(v, 7))
            painter.drawLine(QPointF(v, 17), QPointF(v, 20.5))
            painter.drawLine(QPointF(3.5, v), QPointF(7, v))
            painter.drawLine(QPointF(17, v), QPointF(20.5, v))
    elif name == "gaming":
        painter.drawRoundedRect(QRectF(2.5, 7, 19, 10), 5, 5)
        painter.drawLine(QPointF(7, 9.8), QPointF(7, 14.2))
        painter.drawLine(QPointF(4.8, 12), QPointF(9.2, 12))
        _dot(painter, 15.3, 10.6, 0.95, c)
        _dot(painter, 17.8, 13.2, 0.95, c)
    elif name == "recording":
        painter.drawEllipse(QPointF(12, 12), 8.3, 8.3)
        painter.save()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(c))
        painter.drawEllipse(QPointF(12, 12), 3.6, 3.6)
        painter.restore()
    elif name == "rgb":
        path = QPainterPath(QPointF(12, 2.8))
        path.cubicTo(12.9, 8.2, 15.8, 11.1, 21.2, 12)
        path.cubicTo(15.8, 12.9, 12.9, 15.8, 12, 21.2)
        path.cubicTo(11.1, 15.8, 8.2, 12.9, 2.8, 12)
        path.cubicTo(8.2, 11.1, 11.1, 8.2, 12, 2.8)
        painter.drawPath(path)
        _dot(painter, 18.6, 5.4, 1.15, c)
    elif name == "fan":
        painter.drawEllipse(QPointF(12, 12), 2.3, 2.3)
        for angle in (0, 120, 240):
            painter.save()
            painter.translate(12, 12)
            painter.rotate(angle)
            path = QPainterPath()
            path.moveTo(1.2, -2.2)
            path.cubicTo(3.8, -6.2, 2.8, -9.4, 0.4, -9.6)
            path.cubicTo(-2.2, -9.8, -3.4, -6.0, -1.6, -2.2)
            painter.drawPath(path)
            painter.restore()
    elif name == "gpu":
        painter.drawRoundedRect(QRectF(2.5, 6.5, 19, 11), 2.5, 2.5)
        painter.drawEllipse(QPointF(8, 12), 2.7, 2.7)
        painter.drawLine(QPointF(13.5, 10), QPointF(18.3, 10))
        painter.drawLine(QPointF(13.5, 14), QPointF(18.3, 14))
        painter.drawLine(QPointF(7, 17.5), QPointF(7, 20.5))
        painter.drawLine(QPointF(12, 17.5), QPointF(12, 20.5))
    elif name == "network":
        painter.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        painter.drawEllipse(QPointF(12, 12), 3.9, 8.5)
        painter.drawLine(QPointF(4.1, 9), QPointF(19.9, 9))
        painter.drawLine(QPointF(4.1, 15), QPointF(19.9, 15))
    elif name == "windows":
        painter.drawRoundedRect(QRectF(3.5, 4.5, 17, 15), 2, 2)
        painter.drawLine(QPointF(3.5, 9), QPointF(20.5, 9))
        painter.drawLine(QPointF(9.5, 9), QPointF(9.5, 19.5))
    elif name == "files":
        path = QPainterPath(QPointF(3.5, 7.2))
        path.cubicTo(3.5, 6.3, 4.3, 5.5, 5.3, 5.5)
        path.lineTo(9.2, 5.5)
        path.lineTo(11.4, 8.0)
        path.lineTo(18.7, 8.0)
        path.cubicTo(19.7, 8.0, 20.5, 8.8, 20.5, 9.7)
        path.lineTo(20.5, 17.0)
        path.cubicTo(20.5, 18.0, 19.7, 18.7, 18.7, 18.7)
        path.lineTo(5.3, 18.7)
        path.cubicTo(4.3, 18.7, 3.5, 18.0, 3.5, 17.0)
        path.closeSubpath()
        painter.drawPath(path)
    elif name == "notifications":
        path = QPainterPath(QPointF(6.5, 16.5))
        path.lineTo(6.5, 11.5)
        path.cubicTo(6.5, 8.3, 8.9, 6.0, 12.0, 6.0)
        path.cubicTo(15.1, 6.0, 17.5, 8.3, 17.5, 11.5)
        path.lineTo(17.5, 16.5)
        path.lineTo(19.2, 18.5)
        path.lineTo(4.8, 18.5)
        path.closeSubpath()
        painter.drawPath(path)
        _arc(painter, QRectF(9.4, 17.6, 5.2, 5.2), 200, 140)
    elif name == "settings":
        painter.drawEllipse(QPointF(12, 12), 3.2, 3.2)
        for index in range(8):
            angle = math.radians(index * 45)
            x1 = 12 + math.cos(angle) * 5.9
            y1 = 12 + math.sin(angle) * 5.9
            x2 = 12 + math.cos(angle) * 8.4
            y2 = 12 + math.sin(angle) * 8.4
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
    elif name == "connection":
        painter.drawLine(QPointF(4, 8.5), QPointF(19, 8.5))
        _poly(painter, [(15.5, 5), (19, 8.5), (15.5, 12)])
        painter.drawLine(QPointF(20, 15.5), QPointF(5, 15.5))
        _poly(painter, [(8.5, 12), (5, 15.5), (8.5, 19)])
    elif name == "ram":
        painter.drawRoundedRect(QRectF(2.5, 7.5, 19, 9), 2, 2)
        for x in (6.5, 10, 13.5, 17):
            painter.drawLine(QPointF(x, 16.5), QPointF(x, 19.5))
        painter.drawLine(QPointF(7, 11), QPointF(17, 11))
        painter.drawLine(QPointF(7, 13.5), QPointF(13.5, 13.5))
    elif name == "disk":
        painter.drawRoundedRect(QRectF(3, 5.5, 18, 13), 2.5, 2.5)
        painter.drawLine(QPointF(3.5, 14), QPointF(20.5, 14))
        _dot(painter, 17, 16.8, 1.1, c)
    elif name == "temp":
        painter.drawLine(QPointF(12, 5.2), QPointF(12, 13.2))
        painter.drawEllipse(QPointF(12, 16.8), 3.1, 3.1)
        _dot(painter, 12, 16.8, 1.3, c)
        for y in (6.5, 10.0, 13.5):
            painter.drawLine(QPointF(15.6, y), QPointF(18.0, y))
    elif name == "clock":
        painter.drawEllipse(QPointF(12, 12), 8.4, 8.4)
        _poly(painter, [(12, 7), (12, 12), (15.8, 14)])
    elif name == "power":
        _arc(painter, QRectF(4.2, 4.2, 15.6, 15.6), 120, 300)
        painter.drawLine(QPointF(12, 3.2), QPointF(12, 11.5))
    elif name == "ping":
        _dot(painter, 12, 18, 1.5, c)
        _arc(painter, QRectF(6.5, 12.5, 11, 11), 40, 100)
        _arc(painter, QRectF(2.2, 8.2, 19.6, 19.6), 40, 100)
    elif name == "fps":
        path = QPainterPath(QPointF(8.5, 5.5))
        path.lineTo(18.5, 12)
        path.lineTo(8.5, 18.5)
        path.closeSubpath()
        painter.drawPath(path)
    elif name == "play":
        path = QPainterPath(QPointF(7.5, 5.2))
        path.lineTo(18.5, 12)
        path.lineTo(7.5, 18.8)
        path.closeSubpath()
        painter.drawPath(path)
    elif name == "pause":
        painter.drawLine(QPointF(9, 5.5), QPointF(9, 18.5))
        painter.drawLine(QPointF(15, 5.5), QPointF(15, 18.5))
    elif name == "stop":
        painter.drawRoundedRect(QRectF(6, 6, 12, 12), 2, 2)
    elif name == "camera":
        path = QPainterPath(QPointF(3.5, 8.5))
        path.lineTo(7.5, 8.5)
        path.lineTo(9.2, 6.0)
        path.lineTo(14.8, 6.0)
        path.lineTo(16.5, 8.5)
        path.lineTo(20.5, 8.5)
        path.cubicTo(21.2, 8.5, 21.5, 9.0, 21.5, 9.7)
        path.lineTo(21.5, 17.5)
        path.cubicTo(21.5, 18.3, 20.8, 19.0, 20.0, 19.0)
        path.lineTo(4.0, 19.0)
        path.cubicTo(3.2, 19.0, 2.5, 18.3, 2.5, 17.5)
        path.lineTo(2.5, 9.7)
        path.cubicTo(2.5, 9.0, 2.8, 8.5, 3.5, 8.5)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawEllipse(QPointF(12, 13.3), 3.1, 3.1)
    elif name == "download":
        painter.drawLine(QPointF(12, 4), QPointF(12, 15))
        _poly(painter, [(7.5, 10.8), (12, 15.3), (16.5, 10.8)])
        painter.drawLine(QPointF(5, 19.5), QPointF(19, 19.5))
    elif name == "upload":
        painter.drawLine(QPointF(12, 15.5), QPointF(12, 4.5))
        _poly(painter, [(7.5, 9.0), (12, 4.5), (16.5, 9.0)])
        painter.drawLine(QPointF(5, 19.5), QPointF(19, 19.5))
    elif name == "check":
        _poly(painter, [(5, 12.5), (10, 17.5), (19, 7)])
    elif name == "check_circle":
        painter.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        _poly(painter, [(8, 12.2), (11, 15.2), (16.2, 9.2)])
    elif name == "alert":
        painter.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        painter.drawLine(QPointF(12, 7.5), QPointF(12, 13))
        _dot(painter, 12, 16.3, 1.1, c)
    elif name == "refresh":
        _arc(painter, QRectF(4.5, 4.5, 15, 15), 60, 280)
        _poly(painter, [(12.5, 4.2), (17.2, 6.4), (15.4, 11.2)])
    elif name == "external":
        _poly(painter, [(13.5, 5.5), (18.5, 5.5), (18.5, 10.5)])
        painter.drawLine(QPointF(18.5, 5.5), QPointF(10.5, 13.5))
        path = QPainterPath(QPointF(9.5, 6.0))
        path.lineTo(6.5, 6.0)
        path.cubicTo(5.4, 6.0, 4.5, 6.9, 4.5, 8.0)
        path.lineTo(4.5, 17.5)
        path.cubicTo(4.5, 18.6, 5.4, 19.5, 6.5, 19.5)
        path.lineTo(16.0, 19.5)
        path.cubicTo(17.1, 19.5, 18.0, 18.6, 18.0, 17.5)
        path.lineTo(18.0, 14.5)
        painter.drawPath(path)
    elif name == "close":
        painter.drawLine(QPointF(6, 6), QPointF(18, 18))
        painter.drawLine(QPointF(18, 6), QPointF(6, 18))
    elif name == "shield":
        path = QPainterPath(QPointF(12, 3.5))
        path.lineTo(19, 6.0)
        path.lineTo(19, 11.5)
        path.cubicTo(19, 16.0, 16.0, 19.3, 12, 20.5)
        path.cubicTo(8, 19.3, 5, 16.0, 5, 11.5)
        path.lineTo(5, 6.0)
        path.closeSubpath()
        painter.drawPath(path)
        _poly(painter, [(9, 12), (11.3, 14.3), (15.2, 9.8)])
    elif name == "info":
        painter.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        painter.drawLine(QPointF(12, 11), QPointF(12, 16.5))
        _dot(painter, 12, 7.8, 1.1, c)
    elif name == "minimize":
        painter.drawLine(QPointF(5, 12), QPointF(19, 12))
    elif name == "maximize":
        painter.drawRoundedRect(QRectF(5, 5, 14, 14), 1.6, 1.6)
    elif name == "restore":
        painter.drawRoundedRect(QRectF(4.5, 8.5, 11, 11), 1.5, 1.5)
        _poly(painter, [(8.5, 8.5), (8.5, 4.5), (19.5, 4.5), (19.5, 15.5), (15.5, 15.5)])
    elif name in {"star", "star_filled"}:
        import math as _m
        pts = []
        for i in range(10):
            angle = _m.radians(-90 + i * 36)
            radius = 8.4 if i % 2 == 0 else 3.8
            pts.append(QPointF(12 + _m.cos(angle) * radius, 12 + _m.sin(angle) * radius))
        path = QPainterPath(pts[0])
        for pt in pts[1:]:
            path.lineTo(pt)
        path.closeSubpath()
        if name == "star_filled":
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(c))
            painter.drawPath(path)
        else:
            painter.drawPath(path)
    elif name == "volume":
        path = QPainterPath(QPointF(4, 9.2))
        path.lineTo(7.6, 9.2)
        path.lineTo(12.6, 5.2)
        path.lineTo(12.6, 18.8)
        path.lineTo(7.6, 14.8)
        path.lineTo(4, 14.8)
        path.closeSubpath()
        painter.drawPath(path)
        _arc(painter, QRectF(12.4, 8.2, 6.4, 7.6), -55, 110)
        _arc(painter, QRectF(11.4, 5.6, 10.4, 12.8), -50, 100)
    elif name == "mic":
        painter.drawRoundedRect(QRectF(9, 3, 6, 11.2), 3, 3)
        _arc(painter, QRectF(5.6, 9.6, 12.8, 9.4), 200, 140)
        painter.drawLine(QPointF(12, 19), QPointF(12, 21.2))
        painter.drawLine(QPointF(8.4, 21.2), QPointF(15.6, 21.2))
    elif name == "monitor":
        painter.drawRoundedRect(QRectF(3, 4.5, 18, 12.2), 2, 2)
        painter.drawLine(QPointF(12, 16.7), QPointF(12, 20.2))
        painter.drawLine(QPointF(8.2, 20.4), QPointF(15.8, 20.4))
    elif name == "crop":
        _poly(painter, [(4, 8.5), (4, 4), (8.5, 4)])
        _poly(painter, [(15.5, 4), (20, 4), (20, 8.5)])
        _poly(painter, [(20, 15.5), (20, 20), (15.5, 20)])
        _poly(painter, [(8.5, 20), (4, 20), (4, 15.5)])
    elif name == "sliders":
        painter.drawLine(QPointF(4, 7), QPointF(6.6, 7))
        painter.drawLine(QPointF(11.4, 7), QPointF(20, 7))
        painter.drawEllipse(QPointF(9, 7), 2.4, 2.4)
        painter.drawLine(QPointF(4, 12), QPointF(12.6, 12))
        painter.drawLine(QPointF(17.4, 12), QPointF(20, 12))
        painter.drawEllipse(QPointF(15, 12), 2.4, 2.4)
        painter.drawLine(QPointF(4, 17), QPointF(5.6, 17))
        painter.drawLine(QPointF(10.4, 17), QPointF(20, 17))
        painter.drawEllipse(QPointF(8, 17), 2.4, 2.4)
    elif name == "palette":
        painter.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        _dot(painter, 8.2, 10.0, 1.15, c)
        _dot(painter, 12.0, 7.6, 1.15, c)
        _dot(painter, 15.8, 10.0, 1.15, c)
        _dot(painter, 15.0, 14.8, 1.15, c)
        _dot(painter, 9.4, 15.2, 1.15, c)
    elif name == "send":
        path = QPainterPath(QPointF(20.8, 3.2))
        path.lineTo(3.2, 10.4)
        path.lineTo(10.2, 13.4)
        path.lineTo(13.4, 20.6)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(QPointF(10.2, 13.4), QPointF(20.8, 3.2))
    elif name == "bolt":
        path = QPainterPath(QPointF(13.2, 2.8))
        path.lineTo(5.4, 13.4)
        path.lineTo(11.2, 13.4)
        path.lineTo(10.6, 21.2)
        path.lineTo(18.6, 10.4)
        path.lineTo(12.8, 10.4)
        path.closeSubpath()
        painter.drawPath(path)
    elif name == "chevron_right":
        _poly(painter, [(9.5, 5.5), (16, 12), (9.5, 18.5)])
    elif name == "language":
        path = QPainterPath(QPointF(3.5, 6.4))
        path.cubicTo(3.5, 5.3, 4.4, 4.4, 5.5, 4.4)
        path.lineTo(18.5, 4.4)
        path.cubicTo(19.6, 4.4, 20.5, 5.3, 20.5, 6.4)
        path.lineTo(20.5, 13.2)
        path.cubicTo(20.5, 14.3, 19.6, 15.2, 18.5, 15.2)
        path.lineTo(11.4, 15.2)
        path.lineTo(7.2, 19.2)
        path.lineTo(7.2, 15.2)
        path.lineTo(5.5, 15.2)
        path.cubicTo(4.4, 15.2, 3.5, 14.3, 3.5, 13.2)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(QPointF(7.6, 8.4), QPointF(16.4, 8.4))
        painter.drawLine(QPointF(7.6, 11.6), QPointF(13.2, 11.6))
    else:
        painter.drawEllipse(QPointF(12, 12), 8.3, 8.3)
    painter.restore()


def icon_pixmap(name: str, color: str | QColor, size: int = 18, stroke: float = 1.9, dpr: float = 2.0) -> QPixmap:
    scale = dpr if dpr > 0 else 1.0
    pixmap = QPixmap(int(round(size * scale)), int(round(size * scale)))
    pixmap.fill(Qt.transparent)
    pixmap.setDevicePixelRatio(scale)
    painter = QPainter(pixmap)
    paint_icon(painter, name, QRectF(0, 0, size, size), QColor(color), stroke)
    painter.end()
    return pixmap


def make_icon(name: str, color: str | QColor, size: int = 18, checked_color: str | QColor | None = None) -> QIcon:
    icon = QIcon()
    normal = icon_pixmap(name, color, size)
    icon.addPixmap(normal, QIcon.Normal, QIcon.Off)
    if checked_color is not None:
        icon.addPixmap(icon_pixmap(name, checked_color, size), QIcon.Normal, QIcon.On)
        icon.addPixmap(icon_pixmap(name, checked_color, size), QIcon.Active, QIcon.On)
    icon.addPixmap(icon_pixmap(name, checked_color or color, size), QIcon.Active, QIcon.Off)
    return icon


def badge_pixmap(
    name: str,
    color: str | QColor,
    background: str | QColor,
    border: str | QColor,
    size: int = 36,
    icon_size: int | None = None,
) -> QPixmap:
    dpr = 2.0
    pixmap = QPixmap(int(size * dpr), int(size * dpr))
    pixmap.fill(Qt.transparent)
    pixmap.setDevicePixelRatio(dpr)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    rect = QRectF(0.5, 0.5, size - 1, size - 1)
    painter.setPen(QPen(QColor(border), 1.0))
    painter.setBrush(QBrush(QColor(background)))
    painter.drawRoundedRect(rect, size * 0.3, size * 0.3)
    inner = icon_size or int(round(size * 0.52))
    offset = (size - inner) / 2.0
    paint_icon(painter, name, QRectF(offset, offset, inner, inner), QColor(color), 1.85)
    painter.end()
    return pixmap


def logo_pixmap(size: int = 40, primary: str = "#7c5cff", accent: str = "#a78bfa", bg: str = "#08080d") -> QPixmap:
    dpr = 2.0
    pixmap = QPixmap(int(size * dpr), int(size * dpr))
    pixmap.fill(Qt.transparent)
    pixmap.setDevicePixelRatio(dpr)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    rect = QRectF(0, 0, size, size)
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0.0, QColor(primary))
    gradient.setColorAt(1.0, QColor(accent))
    painter.setPen(Qt.NoPen)
    painter.setBrush(QBrush(gradient))
    painter.drawRoundedRect(rect, size * 0.3, size * 0.3)
    font = QFont("Segoe UI")
    font.setPixelSize(int(size * 0.6))
    font.setWeight(QFont.Black)
    painter.setFont(font)
    painter.setPen(QColor("#ffffff"))
    painter.drawText(rect.adjusted(0, -1, 0, 0), Qt.AlignCenter, "P")
    painter.end()
    return pixmap
