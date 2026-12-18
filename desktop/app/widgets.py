"""Reusable glassmorphism widgets for the PCly Desktop UI."""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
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


def confirm_dialog(parent: QWidget, title: str, text: str) -> bool:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Question)
    box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    box.setDefaultButton(QMessageBox.No)
    return box.exec() == QMessageBox.Yes


def make_label(text: str = "", obj: str | None = None, wrap: bool = False) -> QLabel:
    label = QLabel(text)
    if obj:
        label.setObjectName(obj)
    label.setWordWrap(wrap)
    return label


def make_button(text: str, obj: str | None = None, on_click=None, tooltip: str | None = None) -> QPushButton:
    button = QPushButton(text)
    if obj:
        button.setObjectName(obj)
    if tooltip:
        button.setToolTip(tooltip)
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


def card(title: str | None = None, subtitle: str | None = None) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("GlassCard")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(10)
    if title:
        header = QVBoxLayout()
        header.setSpacing(2)
        header.addWidget(make_label(title, "SectionTitle"))
        if subtitle:
            header.addWidget(make_label(subtitle, "Muted", wrap=True))
        layout.addLayout(header)
    return frame, layout


def make_table(headers: list[str], stretch_last: bool = True) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setAlternatingRowColors(True)
    table.setShowGrid(False)
    table.setMinimumHeight(160)
    header = table.horizontalHeader()
    header.setStretchLastSection(stretch_last)
    header.setSectionResizeMode(QHeaderView.ResizeToContents)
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
    def __init__(self, title: str, unit: str = "", icon: str = "") -> None:
        super().__init__()
        self.setObjectName("GlassCard")
        self.setMinimumHeight(118)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._unit = unit
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(make_label(title, "Muted"))
        top.addStretch(1)
        if icon:
            top.addWidget(make_label(icon, "Badge"))
        layout.addLayout(top)
        self.value_label = make_label("—", "MetricValue")
        layout.addWidget(self.value_label)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(10)
        layout.addWidget(self.progress)
        self.sub_label = make_label("", "Muted", wrap=True)
        layout.addWidget(self.sub_label)
        self.set_value(None)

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
            suffix = f"  {unit if unit is not None else self._unit}".rstrip()
            self.value_label.setText(f"{text}{('  ' + suffix) if suffix else ''}")
            self.value_label.setProperty("state", "ok")
            if progress is None:
                self.progress.setVisible(False)
            else:
                self.progress.setVisible(True)
                self.progress.setValue(int(max(0, min(100, progress))))
        self.value_label.style().unpolish(self.value_label)
        self.value_label.style().polish(self.value_label)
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
        rect = self.rect().adjusted(2, 2, -2, -2)
        if rect.width() <= 4 or rect.height() <= 4:
            return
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
            painter.setPen(QPen(QColor(128, 128, 128, 120), 1))
            painter.drawLine(rect.left(), rect.bottom(), rect.right(), rect.bottom())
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
        top_color.setAlpha(110)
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

        diameter = max(self.width(), self.height())
        for center, color_hex, alpha, radius_factor in (
            ((0.12, 0.02), colors.get("primary", "#ff7a1a"), 78, 0.8),
            ((0.9, 0.16), colors.get("accent", "#ffb347"), 56, 0.65),
            ((0.5, 1.05), colors.get("primary", "#ff7a1a"), 46, 0.9),
        ):
            color = QColor(color_hex)
            faint = QColor(color)
            faint.setAlpha(0)
            color.setAlpha(alpha if (self._theme or {}).get("mode") != "light" else alpha // 2)
            gradient = QRadialGradient(self.width() * center[0], self.height() * center[1], diameter * radius_factor)
            gradient.setColorAt(0.0, color)
            gradient.setColorAt(1.0, faint)
            painter.fillRect(self.rect(), gradient)


class ScrollPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setObjectName("PageScroll")
        inner = QWidget()
        inner.setObjectName("PageInner")
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(4, 4, 10, 20)
        self.body.setSpacing(14)
        scroll.setWidget(inner)
        outer.addWidget(scroll)

    def page_title(self, title: str, subtitle: str = "") -> None:
        self.body.addWidget(make_label(title, "PageTitle"))
        if subtitle:
            self.body.addWidget(make_label(subtitle, "Muted", wrap=True))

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


def scroll_tree() -> QTreeWidget:
    tree = QTreeWidget()
    tree.setRootIsDecorated(False)
    tree.setAlternatingRowColors(True)
    tree.setSelectionMode(QAbstractItemView.SingleSelection)
    tree.setFocusPolicy(Qt.NoFocus)
    return tree
