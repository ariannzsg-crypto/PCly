"""Notification Center page: alerts generated on this computer."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer

from ...core.i18n import t
from ..widgets import (
    ScrollPage,
    card_with_actions,
    list_row,
    clear_layout,
    empty_state,
    make_badge,
    make_button,
    make_icon_tile,
    make_label,
    set_badge_variant,
    theme_colors,
    vbox,
)
from .common import fmt_time


class NotificationsPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.lang = main.lang
        self._last_ids: tuple[str, ...] | None = None
        theme = getattr(main, "_theme", None)
        colors = theme_colors(theme)

        header = self.page_title(t("notifications.title", self.lang), t("notifications.subtitle", self.lang))
        self.clear_btn = make_button(
            t("notifications.clear", self.lang), on_click=self.clear_local, icon="close", icon_color=colors["text"]
        )
        header.add_action(self.clear_btn)
        self.note = make_label(t("notifications.note", self.lang), "Muted", wrap=True)
        self.add(self.note)

        self.count_badge = make_badge("0", "muted")
        list_card, list_layout = card_with_actions(t("notifications.local", self.lang), "", [self.count_badge])
        self.list_box = vbox(spacing=7)
        list_layout.addLayout(self.list_box)
        self.empty_label = empty_state("notifications", t("notifications.empty", self.lang), theme=theme)
        list_layout.addWidget(self.empty_label)
        self.add(list_card)
        self.finish()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)
        self.refresh()

    def on_theme(self, theme: dict) -> None:
        if self._last_ids is not None:
            self._last_ids = None
            self.refresh()

    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        notes = list(self.router.notifications)
        ids = tuple(note.get("id", "") for note in notes)
        if ids == self._last_ids:
            return
        self._last_ids = ids
        theme = getattr(self.main, "_theme", None)
        clear_layout(self.list_box)
        self.empty_label.setVisible(not notes)
        self.count_badge.setText(str(len(notes)))
        set_badge_variant(self.count_badge, "default" if notes else "muted")
        for note in notes:
            severity = str(note.get("severity") or "info").lower()
            tone = {"error": "danger", "critical": "danger", "warning": "warning", "success": "success"}.get(severity, "primary")
            badge_variant = {"danger": "danger", "warning": "warning", "success": "success"}.get(tone, "default")
            frame, row_layout = list_row()
            row_layout.addWidget(make_icon_tile("alert" if tone in {"danger", "warning"} else "notifications", theme, tone, 32), 0, alignment=Qt.AlignVCenter)
            text_col = vbox(spacing=1)
            text_col.addWidget(make_label(str(note.get("title") or "—"), "ValueLabel"))
            body = str(note.get("body") or "")
            if body:
                text_col.addWidget(make_label(body, "Muted", wrap=True))
            text_col.addWidget(make_label(fmt_time(note.get("created_at")), "MetricSub"))
            row_layout.addLayout(text_col, 1)
            row_layout.addWidget(make_badge(severity.upper(), badge_variant), 0, alignment=Qt.AlignTop)
            self.list_box.addWidget(frame)
        if notes:
            self.list_box.addStretch(1)

    def clear_local(self) -> None:
        self.router.notifications.clear()
        self._last_ids = None
        self.refresh()

    def shutdown(self) -> None:
        self.timer.stop()
