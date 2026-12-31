"""Reusable glassmorphism widgets for the PCly Desktop UI."""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTreeWidget,
    QVBoxLayout,
    QWidget,
)

from . import icons

BADGE_VARIANTS = {
    "default": "Badge",
    "success": "BadgeSuccess",
    "warning": "BadgeSoon",
    "danger": "BadgeDanger",
    "muted": "BadgeMuted",
}


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def confirm_dialog(parent: QWidget, title: str, text: str) -> bool:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Question)
    box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    box.setDefaultButton(QMessageBox.No)
    return box.exec() == QMessageBox.Yes


def make_label(text: str = "", obj: str | None = None, wrap: bool = False, tone: str | None = None) -> QLabel:
    label = QLabel(text)
    if obj:
        label.setObjectName(obj)
    label.setWordWrap(wrap)
    if tone:
        label.setProperty("tone", tone)
    return label


def set_tone(label: QLabel, text: str, tone: str | None = None) -> None:
    """Set status text with a semantic tone (error, success, warning, muted)."""
    label.setText(text)
    label.setProperty("tone", tone)
    _repolish(label)


def make_badge(text: str = "", variant: str = "default") -> QLabel:
    label = QLabel(text)
    label.setObjectName(BADGE_VARIANTS.get(variant, "Badge"))
    label.setAlignment(Qt.AlignCenter)
    return label


def set_badge_variant(label: QLabel, variant: str) -> None:
    name = BADGE_VARIANTS.get(variant, "Badge")
    if label.objectName() != name:
        label.setObjectName(name)
        _repolish(label)


def make_button(
    text: str,
    obj: str | None = None,
    on_click=None,
    tooltip: str | None = None,
    icon: str | None = None,
    icon_color: str | None = None,
    small: bool = False,
) -> QPushButton:
    button = QPushButton(text.replace("&", "&&"))
    if obj:
        button.setObjectName(obj)
    if small:
        button.setProperty("variant", "small")
    if tooltip:
        button.setToolTip(tooltip)
    if icon:
        button.setIcon(QIcon(icons.icon_pixmap(icon, icon_color or "#f6f1e9", 16)))
        button.setIconSize(QSize(16, 16))
    if on_click is not None:
        button.clicked.connect(on_click)
    button.setCursor(Qt.PointingHandCursor)
    return button


def hbox(*items: Any, spacing: int = 8, margins: tuple[int, int, int, int] | None = None) -> QHBoxLayout:
    layout = QHBoxLayout()
    layout.setSpacing(spacing)
    if margins is not None:
        layout.setContentsMargins(*margins)
    for item in items:
        if item is None:
            layout.addStretch(1)
        elif isinstance(item, QWidget):
            layout.addWidget(item)
        elif isinstance(item, int):
            layout.addSpacing(item)
        else:
            layout.addLayout(item)
    return layout


def vbox(*items: Any, spacing: int = 8, margins: tuple[int, int, int, int] | None = None) -> QVBoxLayout:
    layout = QVBoxLayout()
    layout.setSpacing(spacing)
    if margins is not None:
        layout.setContentsMargins(*margins)
    for item in items:
        if item is None:
            layout.addStretch(1)
        elif isinstance(item, QWidget):
            layout.addWidget(item)
        elif isinstance(item, int):
            layout.addSpacing(item)
        else:
            layout.addLayout(item)
    return layout


def card(title: str | None = None, subtitle: str | None = None) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("GlassCard")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(12)
    if title or subtitle:
        header = QHBoxLayout()
        header.setSpacing(10)
        bar = QFrame()
        bar.setObjectName("TitleBar")
        header.addWidget(bar, 0, alignment=Qt.AlignTop)
        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        if title:
            text_col.addWidget(make_label(title, "SectionTitle"))
        if subtitle:
            text_col.addWidget(make_label(subtitle, "CardSubtitle", wrap=True))
        header.addLayout(text_col, 1)
        layout.addLayout(header)
    return frame, layout


def make_table(headers: list[str], stretch_last: bool = True) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(38)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setAlternatingRowColors(True)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.setMinimumHeight(160)
    table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    header = table.horizontalHeader()
    header.setStretchLastSection(stretch_last)
    header.setSectionResizeMode(QHeaderView.ResizeToContents)
    header.setMinimumSectionSize(64)
    header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    table.setFocusPolicy(Qt.NoFocus)
    return table


def fill_table(table: QTableWidget, rows: list[list[Any]]) -> None:
    from PySide6.QtWidgets import QTableWidgetItem

    table.setRowCount(len(rows))
    for row_index, row in enumerate(rows):
        for column_index, value in enumerate(row):
            text = "—" if value is None else str(value)
            item = QTableWidgetItem(text)
            item.setToolTip(text)
            table.setItem(row_index, column_index, item)
    table.resizeColumnsToContents()


class MetricCard(QFrame):
    def __init__(self, title: str, unit: str = "", icon: str = "", theme: dict[str, Any] | None = None) -> None:
        super().__init__()
        self.setObjectName("GlassCard")
        self.setMinimumHeight(116)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._unit = unit
        self._icon = icon
        self._theme = theme or {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 13, 16, 14)
        layout.setSpacing(5)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.title_label = make_label(title, "MetricTitle")
        top.addWidget(self.title_label, 0, alignment=Qt.AlignVCenter)
        top.addStretch(1)
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(34, 34)
        top.addWidget(self.icon_label)
        layout.addLayout(top)
        self.value_label = make_label("—", "MetricValue")
        layout.addWidget(self.value_label)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        layout.addWidget(self.progress)
        self.sub_label = make_label("", "MetricSub", wrap=False)
        layout.addWidget(self.sub_label)
        self._paint_icon()
        self.set_value(None)

    def set_theme(self, theme: dict[str, Any]) -> None:
        self._theme = theme or {}
        self._paint_icon()

    def _paint_icon(self) -> None:
        if not self._icon:
            self.icon_label.setVisible(False)
            return
        colors = (self._theme or {}).get("colors") or {}
        primary = colors.get("primary", "#ff7a1a")
        accent = colors.get("accent", "#ffb347")
        tint = QColor(primary)
        tint.setAlpha(36)
        edge = QColor(primary)
        edge.setAlpha(80)
        pixmap = icons.badge_pixmap(self._icon, accent, tint, edge, 34)
        self.icon_label.setPixmap(pixmap)

    def set_value(
        self,
        text: str | None,
        progress: float | None = None,
        sub: str = "",
        unit: str | None = None,
        unavailable_text: str = "Unavailable",
    ) -> None:
        if text is None or text == "":
            self.value_label.setText(unavailable_text)
            self.value_label.setProperty("state", "unavailable")
            self.progress.setVisible(False)
        else:
            suffix = (unit if unit is not None else self._unit).strip()
            self.value_label.setText(f"{text}{(' ' + suffix) if suffix else ''}")
            self.value_label.setProperty("state", "ok")
            if progress is None:
                self.progress.setVisible(False)
            else:
                self.progress.setVisible(True)
                self.progress.setValue(int(max(0, min(100, progress))))
        _repolish(self.value_label)
        self.sub_label.setText(sub)
        self.sub_label.setVisible(bool(sub))


class Sparkline(QWidget):
    def __init__(self, color: str = "#ff7a1a", height: int = 90) -> None:
        super().__init__()
        self._values: list[float | None] = []
        self._color = QColor(color)
        self.setMinimumHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def set_values(self, values: list[float | None]) -> None:
        self._values = list(values[-90:])
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(2, 4, -2, -4)
        if rect.width() <= 4 or rect.height() <= 4:
            return
        grid_pen = QPen(QColor(255, 255, 255, 16), 1)
        for fraction in (0.25, 0.5, 0.75):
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
            painter.setPen(QPen(QColor(128, 128, 128, 90), 1))
            painter.drawLine(QPointF(rect.left(), rect.bottom()), QPointF(rect.right(), rect.bottom()))
            return
        path = QPainterPath(points[0])
        for point in points[1:]:
            path.lineTo(point)
        area = QPainterPath(path)
        area.lineTo(rect.right(), rect.bottom())
        area.lineTo(rect.left(), rect.bottom())
        area.closeSubpath()
        gradient = QLinearGradient(0, rect.top(), 0, rect.bottom())
        top_color = QColor(self._color)
        top_color.setAlpha(95)
        bottom_color = QColor(self._color)
        bottom_color.setAlpha(0)
        gradient.setColorAt(0, top_color)
        gradient.setColorAt(1, bottom_color)
        painter.fillPath(area, QBrush(gradient))
        pen_color = QColor(self._color)
        painter.setPen(QPen(pen_color, 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawPath(path)


class RootWidget(QWidget):
    """Main background: layered gradients painted with QPainter."""

    def __init__(self, theme: dict[str, Any] | None = None) -> None:
        super().__init__()
        self._theme = theme
        self.setObjectName("Root")

    def set_theme(self, theme: dict[str, Any]) -> None:
        self._theme = theme
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        colors = (self._theme or {}).get("colors") or {}
        bg = QColor(colors.get("bg", "#060608"))
        bg_alt = QColor(colors.get("bgAlt", "#0f0f14"))
        base = QLinearGradient(0, 0, self.width(), self.height())
        base.setColorAt(0.0, bg)
        base.setColorAt(0.5, bg_alt)
        base.setColorAt(1.0, bg)
        painter.fillRect(self.rect(), base)

        light = (self._theme or {}).get("mode") == "light"
        diameter = max(self.width(), self.height())
        for center, color_hex, alpha, radius_factor in (
            ((0.06, -0.02), colors.get("primary", "#ff7a1a"), 44, 0.78),
            ((0.96, 0.10), colors.get("accent", "#ffb347"), 24, 0.62),
            ((0.5, 1.08), colors.get("primary", "#ff7a1a"), 20, 0.9),
        ):
            color = QColor(color_hex)
            faint = QColor(color)
            faint.setAlpha(0)
            color.setAlpha(alpha // 2 if light else alpha)
            gradient = QRadialGradient(self.width() * center[0], self.height() * center[1], diameter * radius_factor)
            gradient.setColorAt(0.0, color)
            gradient.setColorAt(1.0, faint)
            painter.fillRect(self.rect(), gradient)


class PageHeader(QWidget):
    """Page heading with title, subtitle and right-aligned action widgets."""

    def __init__(self, title: str, subtitle: str = "") -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 6)
        layout.setSpacing(12)
        text_col = QVBoxLayout()
        text_col.setSpacing(3)
        text_col.addWidget(make_label(title, "PageTitle"))
        if subtitle:
            self.subtitle = make_label(subtitle, "PageSubtitle", wrap=True)
            text_col.addWidget(self.subtitle)
        else:
            self.subtitle = None
        layout.addLayout(text_col, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        layout.addLayout(self.actions, 0)
        layout.setAlignment(self.actions, Qt.AlignRight | Qt.AlignVCenter)

    def add_action(self, widget: QWidget) -> None:
        self.actions.addWidget(widget, 0, alignment=Qt.AlignVCenter)

    def add_stretch(self) -> None:
        self.actions.addStretch(1)


class ScrollPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.header: PageHeader | None = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setObjectName("PageScroll")
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll = scroll
        inner = QWidget()
        inner.setObjectName("PageInner")
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(2, 2, 8, 24)
        self.body.setSpacing(16)
        scroll.setWidget(inner)
        outer.addWidget(scroll)

    def page_title(self, title: str, subtitle: str = "") -> PageHeader:
        self.header = PageHeader(title, subtitle)
        self.body.addWidget(self.header)
        return self.header

    def add_action(self, widget: QWidget) -> None:
        if self.header is not None:
            self.header.add_action(widget)
        else:
            self.body.addWidget(widget)

    def add(self, widget: QWidget) -> None:
        self.body.addWidget(widget)

    def add_layout(self, layout) -> None:
        self.body.addLayout(layout)

    def finish(self) -> None:
        self.body.addStretch(1)

    def on_show(self) -> None:
        """Called when the page becomes visible."""

    def shutdown(self) -> None:
        """Called before the page is destroyed."""

    def on_theme(self, theme: dict[str, Any]) -> None:
        """Called when the theme changes; pages may repaint custom widgets."""


def scroll_tree() -> QTreeWidget:
    tree = QTreeWidget()
    tree.setRootIsDecorated(False)
    tree.setAlternatingRowColors(True)
    tree.setSelectionMode(QAbstractItemView.SingleSelection)
    tree.setFocusPolicy(Qt.NoFocus)
    tree.setUniformRowHeights(True)
    tree.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    tree.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    return tree
