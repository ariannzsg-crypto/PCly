"""Custom painted visuals: ring gauges, charts, connection diagram, RGB preview, sliders."""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication, QSizePolicy, QWidget

from . import icons
from .fonts import font_families


def _color(value: Any, fallback: str = "#7c5cff") -> QColor:
    if isinstance(value, QColor):
        return QColor(value) if value.isValid() else QColor(fallback)
    color = QColor(str(value or fallback))
    return color if color.isValid() else QColor(fallback)


def _alpha(color: QColor, alpha: int) -> QColor:
    c = QColor(color)
    c.setAlpha(alpha)
    return c


def _ui_font(pixel_size: int, weight: QFont.Weight | None = None) -> QFont:
    app = QApplication.instance()
    rtl = app is not None and app.layoutDirection() == Qt.RightToLeft
    font = QFont()
    font.setFamilies(font_families(rtl))
    font.setPixelSize(pixel_size)
    if weight is not None:
        font.setWeight(weight)
    return font


def palette_from_theme(theme: dict[str, Any] | None) -> dict[str, QColor]:
    colors = (theme or {}).get("colors") or {}
    return {
        "bg": _color(colors.get("bg"), "#08080d"),
        "bg_alt": _color(colors.get("bgAlt"), "#0e0e16"),
        "surface": _color(colors.get("surface"), "#13131c"),
        "text": _color(colors.get("text"), "#f3f3f9"),
        "muted": _color(colors.get("muted"), "#8f93a6"),
        "primary": _color(colors.get("primary"), "#7c5cff"),
        "accent": _color(colors.get("accent"), "#a78bfa"),
        "success": _color(colors.get("success"), "#2dd4a8"),
        "warning": _color(colors.get("warning"), "#f5b84a"),
        "danger": _color(colors.get("danger"), "#ff5d6c"),
    }


class RingGauge(QWidget):
    """Circular percentage gauge used in stat tiles."""

    def __init__(self, size: int = 56, thickness: int = 5) -> None:
        super().__init__()
        self._value: float | None = None
        self._text = "—"
        self._thickness = thickness
        self._start = QColor("#7c5cff")
        self._end = QColor("#2dd4a8")
        self._track = QColor(255, 255, 255, 26)
        self._text_color = QColor("#f3f3f9")
        self.setFixedSize(size, size)

    def set_value(self, value: float | None, text: str | None = None) -> None:
        self._value = None if value is None else max(0.0, min(100.0, float(value)))
        if text is None:
            self._text = "—" if self._value is None else f"{int(round(self._value))}%"
        else:
            self._text = text
        self.update()

    def set_colors(self, start: QColor | str, end: QColor | str, track: QColor | str, text: QColor | str) -> None:
        self._start = _color(start)
        self._end = _color(end)
        self._track = _color(track, "#333344")
        self._text_color = _color(text, "#f3f3f9")
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        t = self._thickness
        rect = QRectF(self.rect()).adjusted(t / 2 + 1, t / 2 + 1, -t / 2 - 1, -t / 2 - 1)
        if rect.width() <= 2:
            return
        track_pen = QPen(self._track, t, Qt.SolidLine, Qt.RoundCap)
        painter.setPen(track_pen)
        painter.drawEllipse(rect)
        if self._value is not None and self._value > 0:
            gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
            gradient.setColorAt(0.0, self._start)
            gradient.setColorAt(1.0, self._end)
            pen = QPen(QBrush(gradient), t, Qt.SolidLine, Qt.RoundCap)
            painter.setPen(pen)
            path = QPainterPath()
            path.arcMoveTo(rect, 90)
            path.arcTo(rect, 90, -360.0 * (self._value / 100.0))
            painter.drawPath(path)
        painter.setFont(_ui_font(max(10, int(self.width() * 0.23)), QFont.Bold))
        painter.setPen(self._text_color)
        painter.drawText(self.rect(), Qt.AlignCenter, self._text)
        painter.end()


class Sparkline(QWidget):
    def __init__(self, color: str = "#7c5cff", height: int = 90) -> None:
        super().__init__()
        self._values: list[float | None] = []
        self._color = QColor(color)
        self._grid = QColor(255, 255, 255, 16)
        self.setMinimumHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_color(self, color: str | QColor) -> None:
        self._color = QColor(color)
        self.update()

    def set_grid_color(self, color: str | QColor) -> None:
        self._grid = QColor(color)
        self.update()

    def set_values(self, values: list[float | None]) -> None:
        self._values = list(values[-300:])
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(2, 6, -2, -4)
        if rect.width() <= 4 or rect.height() <= 4:
            return
        grid_pen = QPen(self._grid, 1, Qt.DashLine)
        grid_pen.setDashPattern([3, 5])
        for fraction in (0.0, 0.25, 0.5, 0.75, 1.0):
            y = rect.top() + rect.height() * fraction
            painter.setPen(grid_pen)
            painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
        points: list[QPointF] = []
        valid = [v for v in self._values if v is not None]
        if len(valid) >= 2:
            total = max(len(self._values) - 1, 1)
            for index, value in enumerate(self._values):
                if value is None:
                    continue
                y = rect.bottom() - (max(0.0, min(100.0, float(value))) / 100.0) * rect.height()
                x = rect.left() + (index / total) * rect.width()
                points.append(QPointF(x, y))
        if len(points) < 2:
            return
        path = QPainterPath(points[0])
        for point in points[1:]:
            path.lineTo(point)
        area = QPainterPath(path)
        area.lineTo(points[-1].x(), rect.bottom())
        area.lineTo(points[0].x(), rect.bottom())
        area.closeSubpath()
        gradient = QLinearGradient(0, rect.top(), 0, rect.bottom())
        top_color = _alpha(self._color, 70)
        bottom_color = _alpha(self._color, 0)
        gradient.setColorAt(0, top_color)
        gradient.setColorAt(1, bottom_color)
        painter.fillPath(area, QBrush(gradient))
        pen_color = QColor(self._color)
        painter.setPen(QPen(pen_color, 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawPath(path)
        last = points[-1]
        painter.setPen(QPen(QColor("#ffffff"), 1.5))
        painter.setBrush(QBrush(pen_color))
        painter.drawEllipse(last, 3.2, 3.2)


class BarChart(QWidget):
    """Simple vertical bar chart for real session durations."""

    def __init__(self, height: int = 96) -> None:
        super().__init__()
        self._items: list[tuple[str, float]] = []
        self._primary = QColor("#7c5cff")
        self._accent = QColor("#a78bfa")
        self._muted = QColor("#8f93a6")
        self._track = QColor(255, 255, 255, 18)
        self.setMinimumHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_data(self, items: list[tuple[str, float]]) -> None:
        self._items = list(items)
        self.update()

    def set_colors(self, primary: QColor | str, accent: QColor | str, muted: QColor | str) -> None:
        self._primary = _color(primary)
        self._accent = _color(accent)
        self._muted = _color(muted)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(4, 6, -4, -20)
        if rect.width() <= 10 or rect.height() <= 10:
            return
        painter.setPen(QPen(self._track, 1))
        painter.drawLine(QPointF(rect.left(), rect.bottom()), QPointF(rect.right(), rect.bottom()))
        if not self._items:
            return
        values = [max(0.0, float(v)) for _, v in self._items]
        peak = max(values) or 1.0
        count = len(values)
        gap = max(4.0, min(14.0, rect.width() / max(count * 4, 1)))
        bar_width = max(6.0, min(34.0, (rect.width() - gap * (count - 1)) / count))
        total_width = bar_width * count + gap * (count - 1)
        start_x = rect.left() + max(0.0, (rect.width() - total_width) / 2.0)
        painter.setFont(_ui_font(10))
        for index, (label, value) in enumerate(zip((lbl for lbl, _ in self._items), values)):
            x = start_x + index * (bar_width + gap)
            height = max(3.0, (value / peak) * rect.height())
            bar_rect = QRectF(x, rect.bottom() - height, bar_width, height)
            gradient = QLinearGradient(bar_rect.topLeft(), bar_rect.bottomLeft())
            gradient.setColorAt(0.0, self._accent)
            gradient.setColorAt(1.0, self._primary)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(gradient))
            painter.drawRoundedRect(bar_rect, min(4.0, bar_width / 2), min(4.0, bar_width / 2))
            if count <= 10:
                painter.setPen(self._muted)
                text_rect = QRectF(x - gap / 2, rect.bottom() + 4, bar_width + gap, 14)
                metrics = painter.fontMetrics()
                elided = metrics.elidedText(label, Qt.ElideRight, int(text_rect.width()))
                painter.drawText(text_rect, Qt.AlignHCenter | Qt.AlignTop, elided)
        painter.end()


class ConnectionDiagram(QWidget):
    """Painted PC -> Server / Telegram connection illustration."""

    def __init__(self, height: int = 168) -> None:
        super().__init__()
        self._palette = palette_from_theme(None)
        self._linked = False
        self._connected = False
        self._server_label = "Server"
        self._telegram_label = "Telegram"
        self._connected_text = "Connected"
        self._disconnected_text = "Not connected"
        self.setMinimumHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_theme(self, theme: dict[str, Any] | None) -> None:
        self._palette = palette_from_theme(theme)
        self.update()

    def set_state(self, linked: bool, connected: bool) -> None:
        self._linked = bool(linked)
        self._connected = bool(connected)
        self.update()

    def set_labels(self, server: str, telegram: str, connected_text: str, disconnected_text: str) -> None:
        self._server_label = server
        self._telegram_label = telegram
        self._connected_text = connected_text
        self._disconnected_text = disconnected_text
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        pal = self._palette
        w, h = float(self.width()), float(self.height())
        if w < 80 or h < 80:
            painter.end()
            return
        center_y = h / 2.0
        active = self._connected
        line_color = pal["success"] if active else _alpha(pal["muted"], 120)

        pc_x = max(54.0, w * 0.16)
        glow_color = _alpha(pal["primary"] if active else pal["muted"], 70 if active else 30)
        glow = QRadialGradient(QPointF(pc_x, center_y), 110)
        glow.setColorAt(0.0, glow_color)
        glow.setColorAt(1.0, _alpha(glow_color, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(QPointF(pc_x, center_y), 110, 110)

        # Monitor
        monitor = QRectF(pc_x - 52, center_y - 40, 68, 44)
        painter.setPen(QPen(_alpha(pal["text"], 70), 1.4))
        painter.setBrush(QBrush(pal["bg_alt"]))
        painter.drawRoundedRect(monitor, 6, 6)
        screen = monitor.adjusted(5, 5, -5, -5)
        screen_grad = QLinearGradient(screen.topLeft(), screen.bottomRight())
        if active:
            screen_grad.setColorAt(0.0, _alpha(pal["primary"], 200))
            screen_grad.setColorAt(1.0, _alpha(pal["success"], 170))
        else:
            screen_grad.setColorAt(0.0, _alpha(pal["muted"], 60))
            screen_grad.setColorAt(1.0, _alpha(pal["muted"], 30))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(screen_grad))
        painter.drawRoundedRect(screen, 3, 3)
        # Stand
        painter.setPen(QPen(_alpha(pal["text"], 90), 2.2, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(pc_x - 18, center_y + 4), QPointF(pc_x - 18, center_y + 16))
        painter.drawLine(QPointF(pc_x - 29, center_y + 17), QPointF(pc_x - 7, center_y + 17))
        # Tower
        tower = QRectF(pc_x + 22, center_y - 34, 26, 50)
        painter.setPen(QPen(_alpha(pal["text"], 70), 1.4))
        painter.setBrush(QBrush(pal["bg_alt"]))
        painter.drawRoundedRect(tower, 5, 5)
        for i in range(2):
            cy = tower.top() + 14 + i * 18
            ring_color = pal["success"] if active else pal["muted"]
            painter.setPen(QPen(_alpha(ring_color, 220 if active else 110), 1.8))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(tower.center().x(), cy), 6, 6)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(_alpha(ring_color, 120 if active else 50)))
            painter.drawEllipse(QPointF(tower.center().x(), cy), 2.4, 2.4)

        # Endpoints
        node_x = w - 176.0
        if node_x < pc_x + 80:
            node_x = pc_x + 80
        nodes = [
            (center_y - 34.0, self._server_label, "hardware", pal["primary"]),
            (center_y + 34.0, self._telegram_label, "send", pal["success"]),
        ]
        for cy, label, icon_name, tint in nodes:
            # Connection curve
            start = QPointF(pc_x + 52, center_y)
            end = QPointF(node_x - 12, cy)
            path = QPainterPath(start)
            mid_x = (start.x() + end.x()) / 2.0
            path.cubicTo(QPointF(mid_x, start.y()), QPointF(mid_x, cy), end)
            pen = QPen(line_color, 2.0, Qt.SolidLine, Qt.RoundCap)
            if not active:
                pen.setStyle(Qt.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(path)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(line_color))
            painter.drawEllipse(end, 3.2, 3.2)

            # Node tile
            tile = QRectF(node_x, cy - 18, 36, 36)
            painter.setPen(QPen(_alpha(tint, 110 if active else 60), 1.2))
            painter.setBrush(QBrush(_alpha(tint, 46 if active else 20)))
            painter.drawRoundedRect(tile, 10, 10)
            icons.paint_icon(painter, icon_name, tile.adjusted(8, 8, -8, -8), _alpha(tint, 255 if active else 150), 1.8)

            # Labels
            painter.setFont(_ui_font(12, QFont.DemiBold))
            painter.setPen(pal["text"])
            painter.drawText(QRectF(node_x + 46, cy - 17, 120, 16), Qt.AlignLeft | Qt.AlignVCenter, label)
            painter.setFont(_ui_font(10))
            painter.setPen(pal["success"] if active else pal["muted"])
            status = self._connected_text if active else self._disconnected_text
            painter.drawText(QRectF(node_x + 46, cy + 1, 120, 14), Qt.AlignLeft | Qt.AlignVCenter, status)
        painter.end()


class RgbPreview(QWidget):
    """Stylised PC case preview tinted with the selected RGB color/effect."""

    def __init__(self) -> None:
        super().__init__()
        self._color = QColor("#7c5cff")
        self._effect = "static"
        self._power = True
        self._palette = palette_from_theme(None)
        self.setMinimumHeight(250)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_theme(self, theme: dict[str, Any] | None) -> None:
        self._palette = palette_from_theme(theme)
        self.update()

    def set_state(self, color: str, effect: str, power: bool = True) -> None:
        self._color = _color(color)
        self._effect = effect or "static"
        self._power = bool(power)
        self.update()

    def _ring_gradient(self, center: QPointF, radius: float, index: int) -> QBrush | QColor:
        if not self._power:
            return QColor(80, 84, 100, 90)
        if self._effect == "rainbow":
            grad = QConicalGradient(center, index * 60)
            for step in range(7):
                hue = (step / 6.0)
                grad.setColorAt(hue, QColor.fromHsvF(hue, 0.75, 1.0))
            return QBrush(grad)
        if self._effect == "color_cycle":
            grad = QConicalGradient(center, 0)
            grad.setColorAt(0.0, QColor.fromHsvF(0.0, 0.8, 1.0))
            grad.setColorAt(0.33, QColor.fromHsvF(0.33, 0.8, 1.0))
            grad.setColorAt(0.66, QColor.fromHsvF(0.66, 0.8, 1.0))
            grad.setColorAt(1.0, QColor.fromHsvF(1.0, 0.8, 1.0))
            return QBrush(grad)
        if self._effect == "breathing":
            return _alpha(self._color, 170)
        if self._effect == "flashing":
            return QColor(self._color).lighter(140)
        return self._color

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        pal = self._palette
        w, h = float(self.width()), float(self.height())
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(pal["muted"].darker(250), 1))
        painter.setBrush(QBrush(pal["bg_alt"]))
        painter.drawRoundedRect(rect, 12, 12)
        # dot grid
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(_alpha(pal["muted"], 26)))
        step = 22
        y = 14
        while y < h - 8:
            x = 14
            while x < w - 8:
                painter.drawEllipse(QPointF(x, y), 1.0, 1.0)
                x += step
            y += step
        # Case
        case_w = min(w * 0.62, 300.0)
        case_h = min(h * 0.74, 190.0)
        case = QRectF((w - case_w) / 2.0, (h - case_h) / 2.0 + 6, case_w, case_h)
        glow_color = self._color if self._power else pal["muted"]
        glow = QRadialGradient(case.center(), case_w * 0.72)
        glow.setColorAt(0.0, _alpha(glow_color, 70 if self._power else 20))
        glow.setColorAt(1.0, _alpha(glow_color, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(case.center(), case_w * 0.75, case_h * 0.85)
        painter.setPen(QPen(_alpha(pal["text"], 60), 1.4))
        painter.setBrush(QBrush(_alpha(pal["surface"], 235)))
        painter.drawRoundedRect(case, 12, 12)
        inner = case.adjusted(10, 10, -10, -10)
        painter.setPen(QPen(_alpha(pal["text"], 35), 1))
        painter.setBrush(QBrush(_alpha(pal["bg"], 160)))
        painter.drawRoundedRect(inner, 8, 8)
        # Top light strip
        strip = QRectF(inner.left() + 10, inner.top() + 8, inner.width() - 20, 4)
        strip_grad = QLinearGradient(strip.topLeft(), strip.topRight())
        if self._power:
            strip_grad.setColorAt(0.0, _alpha(self._color, 60))
            strip_grad.setColorAt(0.5, self._color)
            strip_grad.setColorAt(1.0, _alpha(self._color, 60))
        else:
            strip_grad.setColorAt(0.0, _alpha(pal["muted"], 40))
            strip_grad.setColorAt(1.0, _alpha(pal["muted"], 40))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(strip_grad))
        painter.drawRoundedRect(strip, 2, 2)
        # Fans
        fan_centers = [
            QPointF(inner.center().x() - inner.width() * 0.24, inner.top() + inner.height() * 0.34),
            QPointF(inner.center().x() + inner.width() * 0.24, inner.top() + inner.height() * 0.34),
            QPointF(inner.center().x(), inner.top() + inner.height() * 0.72),
        ]
        radius = min(inner.width() * 0.16, inner.height() * 0.19)
        for index, center in enumerate(fan_centers):
            ring = self._ring_gradient(center, radius, index)
            if isinstance(ring, QBrush):
                painter.setBrush(ring)
                painter.setPen(Qt.NoPen)
            else:
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(ring, 3.0))
            painter.drawEllipse(center, radius, radius)
            painter.setPen(QPen(_alpha(pal["text"], 40), 1.2))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(center, radius * 0.62, radius * 0.62)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(_alpha(self._color if self._power else pal["muted"], 180)))
            painter.drawEllipse(center, radius * 0.18, radius * 0.18)
        painter.end()


class QualitySlider(QWidget):
    """Tick-marked slider used for the recording quality/bitrate control."""

    valueChanged = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self._min = 0
        self._max = 100
        self._value = 0
        self._success = QColor("#2dd4a8")
        self._accent = QColor("#5eead4")
        self._track = QColor(255, 255, 255, 26)
        self._muted = QColor("#8f93a6")
        self.setMinimumHeight(48)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)

    def set_colors(self, success: QColor | str, accent: QColor | str, muted: QColor | str, track: QColor | str | None = None) -> None:
        self._success = _color(success)
        self._accent = _color(accent)
        self._muted = _color(muted)
        if track is not None:
            self._track = _color(track)
        self.update()

    def setRange(self, minimum: int, maximum: int) -> None:  # noqa: N802
        self._min = int(minimum)
        self._max = max(int(maximum), self._min + 1)
        self.update()

    def setValue(self, value: int) -> None:  # noqa: N802
        value = max(self._min, min(self._max, int(value)))
        if value != self._value:
            self._value = value
            self.update()

    def value(self) -> int:
        return self._value

    def _ratio(self) -> float:
        return (self._value - self._min) / float(self._max - self._min)

    def _set_from_x(self, x: float) -> None:
        left, right = 10.0, self.width() - 10.0
        ratio = max(0.0, min(1.0, (x - left) / max(right - left, 1.0)))
        value = int(round(self._min + ratio * (self._max - self._min)))
        if value != self._value:
            self._value = value
            self.update()
            self.valueChanged.emit(value)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._set_from_x(event.position().x())

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if event.buttons() & Qt.LeftButton:
            self._set_from_x(event.position().x())

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        w = float(self.width())
        left, right = 10.0, w - 10.0
        ratio = self._ratio()
        ticks = 64
        tick_top = 8.0
        for index in range(ticks + 1):
            x = left + (right - left) * index / ticks
            major = index % 8 == 0
            height = 14.0 if major else 9.0
            active = index / ticks <= ratio + 0.001
            color = self._accent if active else _alpha(self._muted, 70)
            painter.setPen(QPen(color, 2.0, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(QPointF(x, tick_top), QPointF(x, tick_top + height))
        track_y = 34.0
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(self._track))
        painter.drawRoundedRect(QRectF(left, track_y - 2.5, right - left, 5), 2.5, 2.5)
        fill_w = max(0.0, (right - left) * ratio)
        if fill_w > 0:
            gradient = QLinearGradient(left, 0, right, 0)
            gradient.setColorAt(0.0, self._success)
            gradient.setColorAt(1.0, self._accent)
            painter.setBrush(QBrush(gradient))
            painter.drawRoundedRect(QRectF(left, track_y - 2.5, fill_w, 5), 2.5, 2.5)
        handle_x = left + (right - left) * ratio
        painter.setPen(QPen(self._success, 2.2))
        painter.setBrush(QBrush(QColor("#ffffff")))
        painter.drawEllipse(QPointF(handle_x, track_y), 7.5, 7.5)
        painter.end()


class ColorSwatch(QWidget):
    clicked = Signal(str)

    def __init__(self, color: str, selected: bool = False) -> None:
        super().__init__()
        self._color = _color(color)
        self._hex = str(color)
        self._selected = selected
        self._ring = QColor("#ffffff")
        self.setFixedSize(28, 28)
        self.setCursor(Qt.PointingHandCursor)

    def color_hex(self) -> str:
        return self._hex

    def set_selected(self, selected: bool) -> None:
        if self._selected != selected:
            self._selected = bool(selected)
            self.update()

    def set_ring_color(self, color: QColor | str) -> None:
        self._ring = _color(color)
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self._hex)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        if self._selected:
            painter.setPen(QPen(self._ring, 2.0))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(rect)
            rect = rect.adjusted(4, 4, -4, -4)
        else:
            rect = rect.adjusted(2, 2, -2, -2)
        painter.setPen(QPen(QColor(255, 255, 255, 60), 1.0))
        painter.setBrush(QBrush(self._color))
        painter.drawEllipse(rect)
        painter.end()


class GradientSwatch(QWidget):
    def __init__(self, colors: list[str], height: int = 14) -> None:
        super().__init__()
        self._colors = [_color(c) for c in colors]
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_colors(self, colors: list[str]) -> None:
        self._colors = [_color(c) for c in colors]
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        if not self._colors:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        gradient = QLinearGradient(rect.topLeft(), rect.topRight())
        count = len(self._colors)
        for index, color in enumerate(self._colors):
            gradient.setColorAt(index / max(count - 1, 1), color)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(gradient))
        painter.drawRoundedRect(rect, 4, 4)
        painter.end()


def size_hint_width(widget: QWidget) -> QSize:
    return widget.sizeHint()
