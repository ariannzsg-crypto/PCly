"""PCly Desktop main window: glass sidebar, page stack, live theme and language switching."""
from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon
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
from ..core.config import APP_VERSION, Config
from ..core.i18n import is_rtl, t
from ..core.router import CommandRouter
from ..core.themes import build_qss, effective_theme
from . import icons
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
from .updates_ui import UpdateBanner, UpdateController
from .widgets import RootWidget, make_button, make_label

log = logging.getLogger("pcly.desktop")

NAV = [
    ("dashboard", "dashboard", "nav.dashboard", DashboardPage),
    ("hardware", "hardware", "nav.hardware", HardwarePage),
    ("gaming", "gaming", "nav.gaming", GamingPage),
    ("recording", "recording", "nav.recording", RecordingPage),
    ("rgb", "rgb", "nav.rgb", RgbPage),
    ("fan", "fan", "nav.fan", FanPage),
    ("gpu", "gpu", "nav.gpu", GpuPage),
    ("network", "network", "nav.network", NetworkPage),
    ("windows", "windows", "nav.windows", WindowsPage),
    ("files", "files", "nav.files", FilesPage),
    ("notifications", "notifications", "nav.notifications", NotificationsPage),
    ("settings", "settings", "nav.settings", SettingsPage),
    ("connection", "connection", "nav.connection", ConnectionPage),
]


class AgentBridge(QObject):
    state_changed = Signal(bool, str)


class MainWindow(QMainWindow):
    def __init__(self, config: Config | None = None) -> None:
        super().__init__()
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

        self.pages: dict = {}
        self.nav_buttons: dict[str, QPushButton] = {}
        self.root: RootWidget | None = None
        self.stack: QStackedWidget | None = None
        self.banner: UpdateBanner | None = None
        self.status_label = None
        self.status_title = None
        self.status_dot = None
        self.brand_logo = None
        self._current_key = "dashboard"
        self._auto_checked = False
        self._quitting_for_update = False

        self.setWindowTitle("PCly — Control Everything. From Anywhere.")
        self.resize(1380, 880)
        self.setMinimumSize(1100, 720)
        self._build_ui()
        self.apply_theme()
        self.router.start_monitoring()
        self.agent.start()
        if bool(self.config.get_path("updates.auto_check", True)):
            QTimer.singleShot(1200, self._auto_check)

    # ---------- agent state (called from the agent thread) ----------
    def _agent_state_from_thread(self, connected: bool, error: str | None) -> None:
        self.bridge.state_changed.emit(bool(connected), str(error or ""))

    def _on_agent_state(self, connected: bool, _error: str) -> None:
        self._update_status(connected)

    def _update_status(self, connected: bool | None = None) -> None:
        if self.status_label is None:
            return
        if connected is None:
            connected = bool(self.agent.connected)
        linked = bool(self.config.get_path("device_token"))
        if not linked:
            state = "unlinked"
            detail = t("common.not_linked", self.lang)
        elif connected:
            state = "online"
            detail = f"{t('common.linked', self.lang)} · {t('common.online', self.lang)}"
        else:
            state = "offline"
            detail = f"{t('common.linked', self.lang)} · {t('common.offline', self.lang)}"
        self.status_label.setText(detail)
        if self.status_title is not None:
            self.status_title.setText(str(self.config.get_path("device_name") or "PCly Desktop"))
        if self.status_dot is not None:
            self.status_dot.setProperty("state", state)
            style = self.status_dot.style()
            if style is not None:
                style.unpolish(self.status_dot)
                style.polish(self.status_dot)
            self.status_dot.update()

    # ---------- UI construction ----------
    def _apply_direction(self) -> None:
        direction = Qt.RightToLeft if is_rtl(self.lang) else Qt.LeftToRight
        self.setLayoutDirection(direction)
        app = QApplication.instance()
        if app is not None:
            app.setLayoutDirection(direction)

    def _build_ui(self) -> None:
        self._apply_direction()
        self.root = RootWidget(self._theme)
        self.setCentralWidget(self.root)
        layout = QHBoxLayout(self.root)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(244)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(14, 16, 14, 14)
        side.setSpacing(8)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        self.brand_logo = QLabel()
        self.brand_logo.setFixedSize(38, 38)
        brand_row.addWidget(self.brand_logo, 0, alignment=Qt.AlignTop)
        brand_col = QVBoxLayout()
        brand_col.setSpacing(1)
        brand_col.addWidget(make_label("PCly", "Brand"))
        brand_col.addWidget(make_label(t("app.tagline", self.lang), "Tagline", wrap=True))
        brand_row.addLayout(brand_col, 1)
        side.addLayout(brand_row)
        side.addSpacing(4)
        side.addWidget(make_label(t("nav.section", self.lang), "SidebarSection"))

        nav_scroll = QScrollArea()
        nav_scroll.setObjectName("NavScroll")
        nav_scroll.setWidgetResizable(True)
        nav_scroll.setFrameShape(QFrame.NoFrame)
        nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        nav_inner = QWidget()
        nav_inner.setObjectName("NavInner")
        nav_layout = QVBoxLayout(nav_inner)
        nav_layout.setContentsMargins(0, 0, 2, 0)
        nav_layout.setSpacing(3)
        nav_scroll.setWidget(nav_inner)
        side.addWidget(nav_scroll, 1)

        self.stack = QStackedWidget()
        self.pages = {}
        self.nav_buttons = {}
        for key, icon_name, title_key, page_cls in NAV:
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

        footer = QFrame()
        footer.setObjectName("SidebarFooter")
        foot = QVBoxLayout(footer)
        foot.setContentsMargins(10, 10, 10, 10)
        foot.setSpacing(8)
        status_row = QHBoxLayout()
        status_row.setSpacing(9)
        self.status_dot = QLabel()
        self.status_dot.setObjectName("StatusDot")
        self.status_dot.setFixedSize(10, 10)
        status_row.addWidget(self.status_dot, 0, alignment=Qt.AlignTop)
        status_col = QVBoxLayout()
        status_col.setSpacing(1)
        self.status_title = make_label("PCly Desktop", "StatusTitle")
        self.status_label = make_label("", "StatusDetail", wrap=True)
        status_col.addWidget(self.status_title)
        status_col.addWidget(self.status_label)
        status_row.addLayout(status_col, 1)
        foot.addLayout(status_row)
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(6)
        bottom_row.addWidget(make_label(f"v{APP_VERSION}", "StatusDetail"))
        bottom_row.addStretch(1)
        lang_button = make_button("فارسی" if self.lang == "en" else "English", "Small", on_click=self.toggle_language)
        lang_button.setProperty("variant", "small")
        bottom_row.addWidget(lang_button)
        foot.addLayout(bottom_row)
        side.addWidget(footer)

        content = QVBoxLayout()
        content.setSpacing(12)
        content.setContentsMargins(0, 0, 0, 0)
        self.banner = UpdateBanner(self)
        content.addWidget(self.banner)
        content.addWidget(self.stack, 1)

        layout.addWidget(sidebar)
        layout.addLayout(content, 1)
        self._refresh_icons()
        self._update_status()
        self.show_page(self._current_key, animate=False)

    def _refresh_icons(self) -> None:
        colors = (self._theme or {}).get("colors") or {}
        primary = colors.get("primary", "#ff7a1a")
        accent = colors.get("accent", "#ffb347")
        text = colors.get("text", "#f6f1e9")
        muted = colors.get("muted", "#a8a29a")
        bg = colors.get("bg", "#060608")
        if self.brand_logo is not None:
            self.brand_logo.setPixmap(icons.logo_pixmap(38, primary, accent, bg))
        self.setWindowIcon(QIcon(icons.logo_pixmap(64, primary, accent, bg)))
        for key, button in self.nav_buttons.items():
            icon_name = button.property("icon_name") or icons.NAV_ICONS.get(key, "dashboard")
            button.setIcon(icons.make_icon(str(icon_name), muted, 18, checked_color=text))
        if self.banner is not None and getattr(self.banner, "icon_label", None) is not None:
            self.banner.icon_label.setPixmap(icons.icon_pixmap("download", accent, 20))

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
        self._build_ui()
        self.apply_theme()

    def closeEvent(self, event) -> None:  # noqa: N802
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
