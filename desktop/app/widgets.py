"""Reusable dark-glass widgets for the PCly Desktop UI."""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QRadialGradient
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
from .visuals import RingGauge, Sparkline, palette_from_theme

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
    """Set status text with a semantic tone (error, success, warning, muted, accent)."""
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


def make_chip(text: str = "", tone: str | None = None) -> QLabel:
    label = QLabel(text)
    label.setObjectName("Chip")
    label.setAlignment(Qt.AlignCenter)
    label.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    if tone:
        label.setProperty("tone", tone)
    return label


def set_chip(label: QLabel, text: str, tone: str | None = None) -> None:
    label.setText(text)
    label.setProperty("tone", tone)
    _repolish(label)


def theme_colors(theme: dict[str, Any] | None) -> dict[str, str]:
    colors = (theme or {}).get("colors") or {}
    return {
        "bg": colors.get("bg", "#08080d"),
        "text": colors.get("text", "#f3f3f9"),
        "muted": colors.get("muted", "#8f93a6"),
        "primary": colors.get("primary", "#7c5cff"),
        "accent": colors.get("accent", "#a78bfa"),
        "success": colors.get("success", "#2dd4a8"),
        "warning": colors.get("warning", "#f5b84a"),
        "danger": colors.get("danger", "#ff5d6c"),
    }


def icon_tile_pixmap(icon_name: str, theme: dict[str, Any] | None, tone: str = "primary", size: int = 34):
    colors = theme_colors(theme)
    base = {
        "primary": colors["primary"],
        "accent": colors["accent"],
        "success": colors["success"],
        "warning": colors["warning"],
        "danger": colors["danger"],
        "muted": colors["muted"],
    }.get(tone, colors["primary"])
    icon_color = colors["accent"] if tone == "primary" else base
    tint = QColor(base)
    tint.setAlpha(40)
    edge = QColor(base)
    edge.setAlpha(96)
    return icons.badge_pixmap(icon_name, icon_color, tint, edge, size)


def make_icon_tile(icon_name: str, theme: dict[str, Any] | None, tone: str = "primary", size: int = 34) -> QLabel:
    """Rounded tinted icon tile (e.g. status shield, list row icon, tile icon)."""
    label = QLabel()
    label.setFixedSize(size, size)
    label.setPixmap(icon_tile_pixmap(icon_name, theme, tone, size))
    return label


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
        button.setIcon(QIcon(icons.icon_pixmap(icon, icon_color or "#f3f3f9", 16)))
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


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()
        else:
            child = item.layout()
            if child is not None:
                clear_layout(child)


def _card_header_widget(title: str, subtitle: str = "", actions: list[QWidget] | None = None) -> QWidget:
    container = QWidget()
    container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
    header = QHBoxLayout(container)
    header.setContentsMargins(0, 0, 0, 0)
    header.setSpacing(9)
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
    for action in actions or []:
        header.addWidget(action, 0, alignment=Qt.AlignVCenter)
    return container


def card(title: str | None = None, subtitle: str | None = None) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("GlassCard")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(11)
    if title or subtitle:
        layout.addWidget(_card_header_widget(title or "", subtitle or ""))
    return frame, layout


def card_header(layout: QVBoxLayout, title: str, subtitle: str = "") -> None:
    layout.addWidget(_card_header_widget(title, subtitle))


def card_with_actions(title: str, subtitle: str = "", actions: list[QWidget] | None = None) -> tuple[QFrame, QVBoxLayout]:
    """Glass card with a title row that can host extra controls on the end side."""
    frame = QFrame()
    frame.setObjectName("GlassCard")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(11)
    layout.addWidget(_card_header_widget(title, subtitle, actions))
    return frame, layout


def list_row() -> tuple[QFrame, QHBoxLayout]:
    """Compact horizontal row used for lists inside cards."""
    frame = QFrame()
    frame.setObjectName("ListRow")
    layout = QHBoxLayout(frame)
    layout.setContentsMargins(11, 9, 11, 9)
    layout.setSpacing(9)
    return frame, layout


def stat_block(parent_layout, title: str, value: str = "—") -> QLabel:
    col = QVBoxLayout()
    col.setSpacing(1)
    col.addWidget(make_label(title, "MetricSub"))
    label = make_label(value, "ValueLabel")
    col.addWidget(label)
    parent_layout.addLayout(col)
    return label


def make_table(headers: list[str], stretch_last: bool = True) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(40)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setAlternatingRowColors(False)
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
    def __init__(self, title: str, unit: str = "", icon: str = "", theme: dict[str, Any] | None = None, ring: bool = False) -> None:
        super().__init__()
        self.setObjectName("StatTile")
        self._ring_enabled = ring
        self._unit = unit
        self._icon = icon
        self._theme = theme or {}
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumHeight(126 if ring else 96)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 13)
        layout.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.title_label = make_label(title, "MetricTitle")
        top.addWidget(self.title_label, 0, alignment=Qt.AlignVCenter)
        top.addStretch(1)
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(18, 18)
        top.addWidget(self.icon_label, 0, alignment=Qt.AlignVCenter)
        layout.addLayout(top)

        body = QHBoxLayout()
        body.setSpacing(8)
        value_col = QVBoxLayout()
        value_col.setSpacing(2)
        value_col.addStretch(1)
        self.value_label = make_label("—", "MetricValue")
        value_col.addWidget(self.value_label)
        self.sub_label = make_label("", "MetricSub")
        value_col.addWidget(self.sub_label)
        value_col.addStretch(1)
        body.addLayout(value_col, 1)
        self.ring_gauge: RingGauge | None = None
        if ring:
            self.ring_gauge = RingGauge(56, 5)
            body.addWidget(self.ring_gauge, 0, alignment=Qt.AlignVCenter)
        layout.addLayout(body)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(7)
        self.progress.setVisible(False)
        layout.addWidget(self.progress)
        self._paint_theme()
        self.set_value(None)

    def set_theme(self, theme: dict[str, Any]) -> None:
        self._theme = theme or {}
        self._paint_theme()

    def _paint_theme(self) -> None:
        colors = theme_colors(self._theme)
        if self._icon:
            self.icon_label.setPixmap(icons.icon_pixmap(self._icon, colors["muted"], 18, 1.7))
        else:
            self.icon_label.setVisible(False)
        if self.ring_gauge is not None:
            pal = palette_from_theme(self._theme)
            track = QColor(255, 255, 255, 24) if (self._theme or {}).get("mode") != "light" else QColor(20, 24, 48, 30)
            self.ring_gauge.set_colors(pal["primary"], pal["success"], track, pal["text"])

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
            if self.ring_gauge is not None:
                self.ring_gauge.set_value(None)
            self.progress.setVisible(False)
        else:
            suffix = (unit if unit is not None else self._unit).strip()
            self.value_label.setText(f"{text}{(' ' + suffix) if suffix else ''}")
            self.value_label.setProperty("state", "ok")
            if self.ring_gauge is not None:
                self.ring_gauge.set_value(progress)
                self.progress.setVisible(False)
            elif progress is None:
                self.progress.setVisible(False)
            else:
                self.progress.setVisible(True)
                self.progress.setValue(int(max(0, min(100, progress))))
        _repolish(self.value_label)
        self.sub_label.setText(sub)
        self.sub_label.setVisible(bool(sub))


class SegmentedControl(QFrame):
    """Pill-style segmented tabs (reference-style filter/range switcher)."""

    changed = Signal(object)

    def __init__(self, options: list[tuple[str, Any]], current: Any = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Segmented")
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(3, 3, 3, 3)
        self._layout.setSpacing(2)
        self._buttons: list[tuple[QPushButton, Any]] = []
        for label, data in options:
            button = QPushButton(str(label))
            button.setObjectName("SegButton")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda checked=False, d=data: self._on_click(d))
            self._layout.addWidget(button)
            self._buttons.append((button, data))
        self._current = current if current is not None else (options[0][1] if options else None)
        self._sync_buttons()

    def _on_click(self, data: Any) -> None:
        if data == self._current:
            self._sync_buttons()
            return
        self._current = data
        self._sync_buttons()
        self.changed.emit(data)

    def _sync_buttons(self) -> None:
        for button, data in self._buttons:
            button.setChecked(data == self._current)

    def current_data(self) -> Any:
        return self._current

    def set_current(self, data: Any, emit: bool = False) -> None:
        if data == self._current:
            self._sync_buttons()
            return
        self._current = data
        self._sync_buttons()
        if emit:
            self.changed.emit(data)

    def set_enabled_all(self, enabled: bool) -> None:
        for button, _ in self._buttons:
            button.setEnabled(enabled)

    def buttons(self) -> list[QPushButton]:
        return [button for button, _ in self._buttons]


class SelectableTile(QFrame):
    """Clickable card tile with icon, title and optional subtitle."""

    clicked = Signal()

    def __init__(
        self,
        icon_name: str = "",
        title: str = "",
        subtitle: str = "",
        theme: dict[str, Any] | None = None,
        tone: str = "primary",
        vertical: bool = True,
        selected: bool = False,
        disabled: bool = False,
        icon_size: int = 32,
        extra: QWidget | None = None,
    ) -> None:
        super().__init__()
        self.setObjectName("SelectableTile")
        self._theme = theme
        self._tone = tone
        self._icon_name = icon_name
        self._icon_size = icon_size
        self._disabled = bool(disabled)
        self._selected = bool(selected)
        self.setAttribute(Qt.WA_Hover, True)
        self.setCursor(Qt.PointingHandCursor if not disabled else Qt.ArrowCursor)
        layout = QVBoxLayout(self) if vertical else QHBoxLayout(self)
        layout.setContentsMargins(11, 9, 11, 9)
        layout.setSpacing(7 if vertical else 9)
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(icon_size, icon_size)
        if icon_name:
            self._paint_icon()
        else:
            self.icon_label.setVisible(False)
        self.title_label = make_label(title, "ValueLabel", wrap=False)
        self.title_label.setAlignment(Qt.AlignCenter if vertical else Qt.AlignLeft | Qt.AlignVCenter)
        self.subtitle_label = make_label(subtitle, "MetricSub", wrap=False)
        self.subtitle_label.setAlignment(Qt.AlignCenter if vertical else Qt.AlignLeft | Qt.AlignVCenter)
        self.subtitle_label.setVisible(bool(subtitle))
        if vertical:
            layout.addWidget(self.icon_label, 0, alignment=Qt.AlignHCenter)
            layout.addWidget(self.title_label, 0, alignment=Qt.AlignHCenter)
            layout.addWidget(self.subtitle_label, 0, alignment=Qt.AlignHCenter)
            if extra is not None:
                layout.addWidget(extra, 0, alignment=Qt.AlignHCenter)
        else:
            layout.addWidget(self.icon_label, 0, alignment=Qt.AlignVCenter)
            text_col = QVBoxLayout()
            text_col.setSpacing(1)
            text_col.addWidget(self.title_label)
            text_col.addWidget(self.subtitle_label)
            layout.addLayout(text_col, 1)
            if extra is not None:
                layout.addWidget(extra, 0, alignment=Qt.AlignVCenter)
        self.setProperty("selected", "true" if selected else "false")
        self.setProperty("disabled", "true" if disabled else "false")

    def _paint_icon(self) -> None:
        self.icon_label.setPixmap(icon_tile_pixmap(self._icon_name, self._theme, self._tone, self._icon_size))

    def set_theme(self, theme: dict[str, Any]) -> None:
        self._theme = theme
        if self._icon_name:
            self._paint_icon()

    def set_selected(self, selected: bool) -> None:
        selected = bool(selected)
        if selected != self._selected:
            self._selected = selected
            self.setProperty("selected", "true" if selected else "false")
            _repolish(self)

    def is_selected(self) -> bool:
        return self._selected

    def set_disabled(self, disabled: bool) -> None:
        self._disabled = bool(disabled)
        self.setProperty("disabled", "true" if disabled else "false")
        self.setCursor(Qt.ArrowCursor if disabled else Qt.PointingHandCursor)
        _repolish(self)

    def set_subtitle(self, text: str) -> None:
        self.subtitle_label.setText(text)
        self.subtitle_label.setVisible(bool(text))

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and not self._disabled and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class IconActionTile(QFrame):
    """Large clickable action tile (power actions, etc.)."""

    clicked = Signal()

    def __init__(self, icon_name: str, title: str, theme: dict[str, Any] | None = None, tone: str = "primary", danger: bool = False) -> None:
        super().__init__()
        self.setObjectName("ActionTile")
        self._theme = theme
        self._tone = tone
        self._icon_name = icon_name
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        if danger:
            self.setProperty("danger", "true")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 11, 12, 11)
        layout.setSpacing(9)
        self.icon_label = make_icon_tile(icon_name, theme, tone, 32)
        self.title_label = make_label(title, "ValueLabel")
        layout.addWidget(self.icon_label, 0, alignment=Qt.AlignVCenter)
        layout.addWidget(self.title_label, 1, alignment=Qt.AlignVCenter)

    def set_theme(self, theme: dict[str, Any]) -> None:
        self._theme = theme
        self.icon_label.setPixmap(icon_tile_pixmap(self._icon_name, theme, self._tone, 32))

    def set_title(self, title: str) -> None:
        self.title_label.setText(title)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class ClickableFrame(QFrame):
    clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class RootWidget(QWidget):
    """Main background: near-black canvas with faint violet/teal ambient glows."""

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
        bg = QColor(colors.get("bg", "#08080d"))
        bg_alt = QColor(colors.get("bgAlt", "#0e0e16"))
        base = QLinearGradient(0, 0, self.width(), self.height())
        base.setColorAt(0.0, bg)
        base.setColorAt(0.5, bg_alt)
        base.setColorAt(1.0, bg)
        painter.fillRect(self.rect(), base)

        light = (self._theme or {}).get("mode") == "light"
        diameter = max(self.width(), self.height())
        for center, color_hex, alpha, radius_factor in (
            ((0.86, -0.06), colors.get("primary", "#7c5cff"), 34, 0.62),
            ((0.05, 1.04), colors.get("success", "#2dd4a8"), 16, 0.62),
            ((0.5, 0.45), colors.get("accent", "#a78bfa"), 10, 0.9),
        ):
            color = QColor(color_hex)
            faint = QColor(color)
            faint.setAlpha(0)
            color.setAlpha(alpha // 3 if light else alpha)
            gradient = QRadialGradient(self.width() * center[0], self.height() * center[1], diameter * radius_factor)
            gradient.setColorAt(0.0, color)
            gradient.setColorAt(1.0, faint)
            painter.fillRect(self.rect(), gradient)


class PageHeader(QWidget):
    """Page heading with title, subtitle and end-aligned action widgets."""

    def __init__(self, title: str, subtitle: str = "") -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 4)
        layout.setSpacing(12)
        text_col = QVBoxLayout()
        text_col.setSpacing(2)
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
        self.body.setContentsMargins(2, 2, 10, 24)
        self.body.setSpacing(14)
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
    tree.setAlternatingRowColors(False)
    tree.setSelectionMode(QAbstractItemView.SingleSelection)
    tree.setFocusPolicy(Qt.NoFocus)
    tree.setUniformRowHeights(True)
    tree.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    tree.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    return tree


def divider() -> QFrame:
    line = QFrame()
    line.setObjectName("Divider")
    line.setFixedHeight(1)
    return line


def empty_state(icon_name: str, title: str, subtitle: str = "", theme: dict[str, Any] | None = None) -> QWidget:
    """Centered empty-state block with tinted icon tile."""
    frame = QWidget()
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(16, 26, 16, 26)
    layout.setSpacing(8)
    tile = make_icon_tile(icon_name, theme, "muted", 44)
    layout.addWidget(tile, 0, alignment=Qt.AlignHCenter)
    title_label = make_label(title, "ValueLabel", wrap=True)
    title_label.setAlignment(Qt.AlignCenter)
    layout.addWidget(title_label)
    if subtitle:
        sub = make_label(subtitle, "Muted", wrap=True)
        sub.setAlignment(Qt.AlignCenter)
        layout.addWidget(sub)
    return frame
