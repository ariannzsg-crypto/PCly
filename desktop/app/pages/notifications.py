"""Notification Center page: alerts generated on this computer."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QListWidget

from ...core.i18n import t
from ..widgets import ScrollPage, card, make_button, make_label
from .common import fmt_time


class NotificationsPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.lang = main.lang
        self._last_ids: tuple[str, ...] | None = None

        header = self.page_title(t("notifications.title", self.lang), t("notifications.subtitle", self.lang))
        self.clear_btn = make_button("Clear local list", on_click=self.clear_local)
        header.add_action(self.clear_btn)
        self.note = make_label(
            "Alerts are also sent to the web panel, the Telegram bot and (if enabled) your email when this PC is linked.",
            "Muted", wrap=True,
        )
        self.add(self.note)

        list_card, list_layout = card(t("notifications.local", self.lang))
        self.empty_label = make_label(t("notifications.empty", self.lang), "Muted")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setMinimumHeight(240)
        self.list_widget = QListWidget()
        self.list_widget.setMinimumHeight(360)
        self.list_widget.setVisible(False)
        list_layout.addWidget(self.empty_label)
        list_layout.addWidget(self.list_widget)
        self.add(list_card)
        self.finish()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)
        self.refresh()

    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        notes = list(self.router.notifications)
        ids = tuple(note.get("id", "") for note in notes)
        if ids == self._last_ids:
            return
        self._last_ids = ids
        self.list_widget.clear()
        for note in notes:
            severity = str(note.get("severity") or "info").upper()
            self.list_widget.addItem(
                f"[{severity}] {note.get('title', '')} — {note.get('body', '')}  ·  {fmt_time(note.get('created_at'))}"
            )
        self.empty_label.setVisible(not notes)
        self.list_widget.setVisible(bool(notes))

    def clear_local(self) -> None:
        self.router.notifications.clear()
        self._last_ids = None
        self.refresh()

    def shutdown(self) -> None:
        self.timer.stop()
