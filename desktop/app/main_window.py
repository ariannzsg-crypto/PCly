"""PCly Desktop main window: glass sidebar, page stack, live theme and language switching."""
from __future__ import annotations

import logging

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
)

from ..animations.animations import fade_in
from ..core.agent import AgentClient
from ..core.config import APP_VERSION, Config
from ..core.i18n import is_rtl, t
from ..core.router import CommandRouter
from ..core.themes import build_qss, effective_theme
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
from .widgets import RootWidget, make_button, make_label

log = logging.getLogger("pcly.desktop")

NAV = [
    ("dashboard", "◈", "nav.dashboard", DashboardPage),
    ("hardware", "▤", "nav.hardware", HardwarePage),
    ("gaming", "🎮", "nav.gaming", GamingPage),
    ("recording", "⏺", "nav.recording", RecordingPage),
    ("rgb", "✦", "nav.rgb", RgbPage),
    ("fan", "✻", "nav.fan", FanPage),
    ("gpu", "◆", "nav.gpu", GpuPage),
    ("network", "◎", "nav.network", NetworkPage),
    ("windows", "⊞", "nav.windows", WindowsPage),
    ("files", "🗀", "nav.files", FilesPage),
    ("notifications", "🔔", "nav.notifications", NotificationsPage),
    ("settings", "⚙", "nav.settings", SettingsPage),
    ("connection", "⇄", "nav.connection", ConnectionPage),
]


class AgentBridge(QObject):
    state_changed = Signal(bool, str)


class MainWindow(QMainWindow):
    def __init__(self, config: Config | None = None) -> None:
        super().__init__()
        self.config = config or Config()
        self.lang = str(self.config.get_path("language", "en") or "en")
        self._theme = effective_theme(self.config.get_path("theme", {}) or {})
        self.router = CommandRouter(self.config)
        self.bridge = AgentBridge(self)
        self.bridge.state_changed.connect(self._on_agent_state)
        self.agent = AgentClient(self.config, self.router, on_state=self._agent_state_from_thread)
        self.router.set_notifier(self.agent.notify)

        self.pages: dict = {}
        self.nav_buttons: dict[str, QPushButton] = {}
        self.root: RootWidget | None = None
        self.stack: QStackedWidget | None = None
        self.status_label = None
        self._current_key = "dashboard"

        self.setWindowTitle("PCly — Control Everything. From Anywhere.")
        self.resize(1380, 880)
        self.setMinimumSize(1100, 720)
        self._build_ui()
        self.apply_theme()
        self.router.start_monitoring()
        self.agent.start()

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
            text = f"○ {t('common.not_linked', self.lang)}"
        else:
            text = f"● {t('common.online' if connected else 'common.offline', self.lang)}"
        self.status_label.setText(text)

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
        sidebar.setFixedWidth(236)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(14, 18, 14, 16)
        side.setSpacing(5)
        side.addWidget(make_label("PCly", "Brand"))
        side.addWidget(make_label(t("app.tagline", self.lang), "Tagline", wrap=True))
        side.addSpacing(10)

        self.stack = QStackedWidget()
        self.pages = {}
        self.nav_buttons = {}
        for key, icon, title_key, page_cls in NAV:
            page = page_cls(self)
            self.pages[key] = page
            self.stack.addWidget(page)
            button = QPushButton(f"{icon}   {t(title_key, self.lang)}")
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda checked=False, k=key: self.show_page(k))
            side.addWidget(button)
            self.nav_buttons[key] = button

        side.addStretch(1)
        self.status_label = make_label("", "Muted")
        side.addWidget(self.status_label)
        lang_button = make_button("فارسی" if self.lang == "en" else "English", on_click=self.toggle_language)
        side.addWidget(lang_button)
        side.addWidget(make_label(f"v{APP_VERSION}", "Muted"))

        layout.addWidget(sidebar)
        layout.addWidget(self.stack, 1)
        self._update_status()
        self.show_page(self._current_key, animate=False)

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
        self.setStyleSheet(build_qss(theme, settings))
        if self.root is not None:
            self.root.set_theme(theme)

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
