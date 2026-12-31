"""PCly Desktop main window: frameless shell, sidebar, page stack, live theme/language."""
from __future__ import annotations

import logging

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..animations.animations import fade_in
from ..core.agent import AgentClient
from ..core.config import Config
from ..core.i18n import is_rtl, t
from ..core.router import CommandRouter
from ..core.themes import build_qss, effective_theme
from . import icons
from .fonts import font_families, load_fonts
from .pages.connection import ConnectionPage
from .pages.dashboard import DashboardPage
from .pages.fan import FanPage
from .pages.files import FilesPage
from .pages.gaming import GamingPage
from .pages.gpu import GpuPage
from .pages.hardware import HardwarePage
from .pages.network import NetworkPage
from .pages.notifications import NotificationsPage
from .pages.recording import RecordingPage
from .pages.rgb import RgbPage
from .pages.settings import SettingsPage
from .pages.windows_page import WindowsPage
from .ui_assets import ensure_ui_assets
from .updates_ui import UpdateBanner, UpdateController, footer_status
from .widgets import (
    ClickableFrame,
    RootWidget,
    _repolish,
    icon_tile_pixmap,
    make_button,
    make_label,
    theme_colors,
)

log = logging.getLogger("pcly.desktop")

NAV_GROUPS = [
    ("nav.group_overview", [
        ("dashboard", "dashboard", "nav.dashboard", DashboardPage),
    ]),
    ("nav.group_monitoring", [
        ("hardware", "hardware", "nav.hardware", HardwarePage),
        ("network", "network", "nav.network", NetworkPage),
        ("gpu", "gpu", "nav.gpu", GpuPage),
    ]),
    ("nav.group_control", [
        ("gaming", "gaming", "nav.gaming", GamingPage),
        ("recording", "recording", "nav.recording", RecordingPage),
        ("rgb", "rgb", "nav.rgb", RgbPage),
        ("fan", "fan", "nav.fan", FanPage),
        ("windows", "windows", "nav.windows", WindowsPage),
    ]),
    ("nav.group_tools", [
        ("files", "files", "nav.files", FilesPage),
        ("notifications", "notifications", "nav.notifications", NotificationsPage),
        ("connection", "connection", "nav.connection", ConnectionPage),
        ("settings", "settings", "nav.settings", SettingsPage),
    ]),
]


class AgentBridge(QObject):
    state_changed = Signal(bool, str)


class TitleBar(QWidget):
    """Custom frameless title bar: brand on the start side, quick actions + window controls."""

    def __init__(self, window: "MainWindow") -> None:
        super().__init__()
        self._window = window
        self.lang = window.lang
        colors = theme_colors(window._theme)
        self.setObjectName("TitleBar")
        self.setFixedHeight(54)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 10, 8)
        layout.setSpacing(8)

        self.logo_label = QLabel()
        self.logo_label.setFixedSize(30, 30)
        layout.addWidget(self.logo_label, 0, alignment=Qt.AlignVCenter)
        brand_col = QVBoxLayout()
        brand_col.setSpacing(0)
        brand_col.addWidget(make_label("PCly", "TitleBrand"))
        brand_col.addWidget(make_label(t("app.kicker", self.lang), "TitleKicker"))
        layout.addLayout(brand_col)
        layout.addStretch(1)

        self.updates_btn = make_button(
            "", "TitleIcon", on_click=window.open_updates, tooltip=t("update.section", self.lang),
            icon="refresh", icon_color=colors["muted"],
        )
        self.connection_btn = make_button(
            "", "TitleIcon", on_click=lambda: window.show_page("connection"), tooltip=t("nav.connection", self.lang),
            icon="connection", icon_color=colors["muted"],
        )
        self.lang_btn = QPushButton("EN" if self.lang == "fa" else "فارسی")
        self.lang_btn.setObjectName("TitleText")
        self.lang_btn.setCursor(Qt.PointingHandCursor)
        self.lang_btn.setToolTip(t("settings.language", self.lang))
        self.lang_btn.clicked.connect(window.toggle_language)
        layout.addWidget(self.updates_btn, 0, alignment=Qt.AlignVCenter)
        layout.addWidget(self.connection_btn, 0, alignment=Qt.AlignVCenter)
        layout.addWidget(self.lang_btn, 0, alignment=Qt.AlignVCenter)
        layout.addSpacing(6)

        self.min_btn = make_button(
            "", "WinButton", on_click=window.showMinimized, tooltip=t("title.minimize", self.lang),
            icon="minimize", icon_color=colors["muted"],
        )
        self.max_btn = make_button(
            "", "WinButton", on_click=window.toggle_maximize, tooltip=t("title.maximize", self.lang),
            icon="maximize", icon_color=colors["muted"],
        )
        self.close_btn = make_button(
            "", "WinButton", on_click=window.close, tooltip=t("title.close", self.lang),
            icon="close", icon_color=colors["muted"],
        )
        self.close_btn.setProperty("role", "close")
        for button in (self.min_btn, self.max_btn, self.close_btn):
            layout.addWidget(button, 0, alignment=Qt.AlignVCenter)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            handle = self._window.windowHandle()
            if handle is not None:
                handle.startSystemMove()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._window.toggle_maximize()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class MainWindow(QMainWindow):
    def __init__(self, config: Config | None = None) -> None:
        super().__init__()
        load_fonts()
        self.config = config or Config()
        self.lang = str(self.config.get_path("language", "en") or "en")
        self._theme = effective_theme(self.config.get_path("theme", {}) or {})
        self._assets: dict[str, str] = {}
        self.router = CommandRouter(self.config)
        self.bridge = AgentBridge(self)
        self.bridge.state_changed.connect(self._on_agent_state)
        self.agent = AgentClient(self.config, self.router, on_state=self._agent_state_from_thread)
        self.router.set_notifier(self.agent.notify)
        self.updater = UpdateController(self.config, self)
        self.updater.state_changed.connect(self._on_updater_state)

        self.pages: dict = {}
        self.nav_buttons: dict[str, QPushButton] = {}
        self.root: RootWidget | None = None
        self.stack: QStackedWidget | None = None
        self.title_bar: TitleBar | None = None
        self.banner: UpdateBanner | None = None
        self.status_card: ClickableFrame | None = None
        self.status_card_icon: QLabel | None = None
        self.status_card_title: QLabel | None = None
        self.status_card_detail: QLabel | None = None
        self.device_label = None
        self.status_dot = None
        self._current_key = "dashboard"
        self._auto_checked = False
        self._quitting_for_update = False
        self._resize_cursor_active = False

        self.setWindowTitle("PCly — Control Everything. From Anywhere.")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.resize(1440, 900)
        self.setMinimumSize(1120, 720)
        self._build_ui()
        self.apply_theme()
        self.router.start_monitoring()
        self.agent.start()
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        if bool(self.config.get_path("updates.auto_check", True)):
            QTimer.singleShot(1200, self._auto_check)

    # ---------- agent / updater state ----------
    def _agent_state_from_thread(self, connected: bool, error: str | None) -> None:
        self.bridge.state_changed.emit(bool(connected), str(error or ""))

    def _on_agent_state(self, connected: bool, _error: str) -> None:
        self._update_status(connected)

    def _on_updater_state(self) -> None:
        self._update_footer_status()

    def _update_status(self, connected: bool | None = None) -> None:
        if self.status_dot is None:
            return
        if connected is None:
            connected = bool(self.agent.connected)
        linked = bool(self.config.get_path("device_token"))
        if not linked:
            state = "unlinked"
        elif connected:
            state = "online"
        else:
            state = "offline"
        if self.device_label is not None:
            name = str(self.config.get_path("device_name") or "PCly Desktop")
            suffix = t("common.online" if connected else "common.offline", self.lang) if linked else t("common.not_linked", self.lang)
            self.device_label.setText(f"{name} · {suffix}")
        self.status_dot.setProperty("state", state)
        _repolish(self.status_dot)

    def _update_footer_status(self) -> None:
        if self.status_card is None or self.status_card_title is None:
            return
        info = footer_status(self.updater, self.lang)
        self.status_card_title.setText(str(info["title"]))
        self.status_card_detail.setText(str(info["detail"]))
        self.status_card.setProperty("state", str(info["card_state"]))
        _repolish(self.status_card)
        if self.status_card_icon is not None:
            self.status_card_icon.setPixmap(icon_tile_pixmap("shield", self._theme, str(info["tone"]), 36))

    # ---------- UI construction ----------
    def _apply_direction(self) -> None:
        direction = Qt.RightToLeft if is_rtl(self.lang) else Qt.LeftToRight
        self.setLayoutDirection(direction)
        app = QApplication.instance()
        if app is not None:
            app.setLayoutDirection(direction)
            font = app.font()
            font.setFamilies(font_families(is_rtl(self.lang)))
            app.setFont(font)

    def _build_ui(self) -> None:
        self._apply_direction()
        self.root = RootWidget(self._theme)
        self.setCentralWidget(self.root)
        outer = QVBoxLayout(self.root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.title_bar = TitleBar(self)
        outer.addWidget(self.title_bar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(236)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(12, 4, 12, 12)
        side.setSpacing(8)

        nav_scroll = QScrollArea()
        nav_scroll.setObjectName("NavScroll")
        nav_scroll.setWidgetResizable(True)
        nav_scroll.setFrameShape(QFrame.NoFrame)
        nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        nav_inner = QWidget()
        nav_inner.setObjectName("NavInner")
        nav_layout = QVBoxLayout(nav_inner)
        nav_layout.setContentsMargins(0, 0, 2, 0)
        nav_layout.setSpacing(2)
        nav_scroll.setWidget(nav_inner)
        side.addWidget(nav_scroll, 1)

        self.stack = QStackedWidget()
        self.pages = {}
        self.nav_buttons = {}
        for group_key, entries in NAV_GROUPS:
            nav_layout.addWidget(make_label(t(group_key, self.lang), "SidebarSection"))
            for key, icon_name, title_key, page_cls in entries:
                page = page_cls(self)
                self.pages[key] = page
                self.stack.addWidget(page)
                button = QPushButton(t(title_key, self.lang).replace("&", "&&"))
                button.setObjectName("NavButton")
                button.setCheckable(True)
                button.setCursor(Qt.PointingHandCursor)
                button.setIconSize(QSize(18, 18))
                button.setProperty("icon_name", icon_name)
                button.clicked.connect(lambda checked=False, k=key: self.show_page(k))
                nav_layout.addWidget(button)
                self.nav_buttons[key] = button
        nav_layout.addStretch(1)

        self.status_card = ClickableFrame()
        self.status_card.setObjectName("StatusCard")
        self.status_card.clicked.connect(self.open_updates)
        card_layout = QHBoxLayout(self.status_card)
        card_layout.setContentsMargins(11, 10, 11, 10)
        card_layout.setSpacing(10)
        self.status_card_icon = QLabel()
        self.status_card_icon.setFixedSize(36, 36)
        card_layout.addWidget(self.status_card_icon, 0, alignment=Qt.AlignVCenter)
        status_col = QVBoxLayout()
        status_col.setSpacing(2)
        self.status_card_title = make_label("", "StatusTitle", wrap=True)
        self.status_card_detail = make_label("", "StatusDetail", wrap=True)
        status_col.addWidget(self.status_card_title)
        status_col.addWidget(self.status_card_detail)
        card_layout.addLayout(status_col, 1)
        side.addWidget(self.status_card)

        device_row = QHBoxLayout()
        device_row.setSpacing(8)
        device_row.setContentsMargins(4, 0, 4, 0)
        self.status_dot = QLabel()
        self.status_dot.setObjectName("StatusDot")
        self.status_dot.setFixedSize(8, 8)
        device_row.addWidget(self.status_dot, 0, alignment=Qt.AlignVCenter)
        self.device_label = make_label("", "StatusDetail")
        device_row.addWidget(self.device_label, 1, alignment=Qt.AlignVCenter)
        side.addLayout(device_row)

        content = QVBoxLayout()
        content.setContentsMargins(20, 4, 20, 12)
        content.setSpacing(10)
        self.banner = UpdateBanner(self)
        content.addWidget(self.banner)
        content.addWidget(self.stack, 1)

        body.addWidget(sidebar)
        body.addLayout(content, 1)
        outer.addLayout(body, 1)

        self._refresh_icons()
        self._update_status()
        self._update_footer_status()
        self.show_page(self._current_key, animate=False)

    def _refresh_icons(self) -> None:
        colors = theme_colors(self._theme)
        primary, accent, muted, bg = colors["primary"], colors["accent"], colors["muted"], colors["bg"]
        logo = icons.logo_pixmap(30, primary, accent, bg)
        self.setWindowIcon(QIcon(icons.logo_pixmap(64, primary, accent, bg)))
        if self.title_bar is not None:
            self.title_bar.logo_label.setPixmap(logo)
            self.title_bar.updates_btn.setIcon(QIcon(icons.icon_pixmap("refresh", muted, 16)))
            self.title_bar.connection_btn.setIcon(QIcon(icons.icon_pixmap("connection", muted, 16)))
            self.title_bar.min_btn.setIcon(QIcon(icons.icon_pixmap("minimize", muted, 16)))
            max_icon = "restore" if self.isMaximized() else "maximize"
            self.title_bar.max_btn.setIcon(QIcon(icons.icon_pixmap(max_icon, muted, 16)))
            self.title_bar.close_btn.setIcon(QIcon(icons.icon_pixmap("close", muted, 16)))
        for key, button in self.nav_buttons.items():
            icon_name = button.property("icon_name") or icons.NAV_ICONS.get(key, "dashboard")
            button.setIcon(icons.make_icon(str(icon_name), muted, 18, checked_color=accent))
        if self.banner is not None and getattr(self.banner, "icon_label", None) is not None:
            self.banner.icon_label.setPixmap(icon_tile_pixmap("download", self._theme, "primary", 34))

    def _auto_check(self) -> None:
        if self._auto_checked:
            return
        self._auto_checked = True
        if self.updater.state == "idle":
            self.updater.check(auto=True)

    def open_updates(self) -> None:
        self.show_page("settings")
        page = self.pages.get("settings")
        if page is not None and hasattr(page, "focus_updates"):
            page.focus_updates()

    def quit_for_update(self) -> None:
        self._quitting_for_update = True
        self.close()
        app = QApplication.instance()
        if app is not None:
            QTimer.singleShot(150, app.quit)

    def toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def changeEvent(self, event) -> None:  # noqa: N802
        if event.type() == QEvent.Type.WindowStateChange and self.title_bar is not None:
            colors = theme_colors(self._theme)
            max_icon = "restore" if self.isMaximized() else "maximize"
            self.title_bar.max_btn.setIcon(QIcon(icons.icon_pixmap(max_icon, colors["muted"], 16)))
            self.title_bar.max_btn.setToolTip(t("title.restore" if self.isMaximized() else "title.maximize", self.lang))
        super().changeEvent(event)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        etype = event.type()
        if etype in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress) and isinstance(obj, QWidget):
            if obj.window() is self and not self.isMaximized() and not self.isFullScreen():
                global_pos = event.globalPosition().toPoint()
                pos = self.mapFromGlobal(global_pos)
                margin = 6
                edges = Qt.Edge(0)
                if pos.x() <= margin:
                    edges |= Qt.Edge.LeftEdge
                elif pos.x() >= self.width() - margin:
                    edges |= Qt.Edge.RightEdge
                if pos.y() <= margin:
                    edges |= Qt.Edge.TopEdge
                elif pos.y() >= self.height() - margin:
                    edges |= Qt.Edge.BottomEdge
                if edges:
                    if etype == QEvent.Type.MouseButtonPress and event.button() == Qt.LeftButton:
                        handle = self.windowHandle()
                        if handle is not None:
                            handle.startSystemResize(edges)
                        return True
                    self._set_resize_cursor(edges)
                    return False
            self._restore_resize_cursor()
        return super().eventFilter(obj, event)

    def _set_resize_cursor(self, edges) -> None:
        horizontal = bool(edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge))
        vertical = bool(edges & (Qt.Edge.TopEdge | Qt.Edge.BottomEdge))
        if horizontal and vertical:
            cursor = Qt.CursorShape.SizeFDiagCursor
        elif horizontal:
            cursor = Qt.CursorShape.SizeHorCursor
        else:
            cursor = Qt.CursorShape.SizeVerCursor
        if not self._resize_cursor_active:
            QApplication.setOverrideCursor(QCursor(cursor))
            self._resize_cursor_active = True
        else:
            QApplication.changeOverrideCursor(QCursor(cursor))

    def _restore_resize_cursor(self) -> None:
        if self._resize_cursor_active:
            QApplication.restoreOverrideCursor()
            self._resize_cursor_active = False

    def show_page(self, key: str, animate: bool = True) -> None:
        page = self.pages.get(key)
        if page is None or self.stack is None:
            return
        self._current_key = key
        self.stack.setCurrentWidget(page)
        for nav_key, button in self.nav_buttons.items():
            button.setChecked(nav_key == key)
        try:
            page.on_show()
        except Exception:
            log.exception("page on_show failed: %s", key)
        if animate and bool(self.config.get_path("theme.animations", True)):
            fade_in(page)

    # ---------- theme / language ----------
    def apply_theme(self) -> None:
        settings = self.config.get_path("theme", {}) or {}
        theme = effective_theme(settings)
        self._theme = theme
        self._assets = ensure_ui_assets(theme.get("colors") or {})
        self.setStyleSheet(build_qss(theme, settings, rtl=is_rtl(self.lang), assets=self._assets))
        if self.root is not None:
            self.root.set_theme(theme)
        self._refresh_icons()
        self._update_footer_status()
        for page in self.pages.values():
            try:
                page.on_theme(theme)
            except Exception:
                log.exception("page on_theme failed")

    def toggle_language(self) -> None:
        self.change_language("fa" if self.lang == "en" else "en")

    def change_language(self, lang: str) -> None:
        if lang == self.lang:
            return
        self.config.set_path("language", lang)
        self.lang = lang
        for page in self.pages.values():
            try:
                page.shutdown()
            except Exception:
                pass
        old = self.takeCentralWidget()
        if old is not None:
            old.setParent(None)
            old.deleteLater()
        self.pages = {}
        self.nav_buttons = {}
        self.status_card = None
        self.status_card_icon = None
        self.status_card_title = None
        self.status_card_detail = None
        self.status_dot = None
        self.device_label = None
        self.banner = None
        self._build_ui()
        self.apply_theme()

    def closeEvent(self, event) -> None:  # noqa: N802
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        self._restore_resize_cursor()
        for page in self.pages.values():
            try:
                page.shutdown()
            except Exception:
                pass
        try:
            self.agent.stop()
        except Exception:
            pass
        try:
            self.router.stop()
        except Exception:
            pass
        super().closeEvent(event)
