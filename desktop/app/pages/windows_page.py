"""Windows Manager page: power operations with confirmation, scheduling, startup apps."""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QSpinBox

from ...core.i18n import t
from ..widgets import (
    IconActionTile,
    ScrollPage,
    card,
    confirm_dialog,
    fill_table,
    hbox,
    make_button,
    make_label,
    make_table,
    set_tone,
    theme_colors,
)
from ..workers import run_async
from .common import error_text


class WindowsPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.lang = main.lang
        self._busy = False
        self._items: list[dict] = []
        theme = getattr(main, "_theme", None)
        colors = theme_colors(theme)

        self.page_title(t("windows.title", self.lang), t("windows.subtitle", self.lang))
        self.result_label = make_label("", wrap=True)
        self.add(self.result_label)

        power_card, power_layout = card(t("windows.power_actions", self.lang))
        row = hbox(spacing=10)
        self.power_tiles: list[IconActionTile] = []
        for action, key, icon_name, danger in (
            ("shutdown", "windows.shutdown", "power", True),
            ("restart", "windows.restart", "refresh", True),
            ("sleep", "windows.sleep", "clock", False),
            ("hibernate", "windows.hibernate", "download", False),
            ("lock", "windows.lock", "shield", False),
        ):
            tile = IconActionTile(icon_name, t(key, self.lang), theme=theme, tone="danger" if danger else "primary", danger=danger)
            tile.clicked.connect(lambda a=action: self.power(a))
            self.power_tiles.append(tile)
            row.addWidget(tile, 1)
        power_layout.addLayout(row)
        self.add(power_card)

        schedule_card, schedule_layout = card(t("windows.schedule", self.lang))
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 10080)
        self.minutes.setValue(60)
        self.minutes.setMinimumWidth(110)
        self.schedule_action = QComboBox()
        self.schedule_action.addItem(t("windows.shutdown", self.lang), "shutdown")
        self.schedule_action.addItem(t("windows.restart", self.lang), "restart")
        self.schedule_btn = make_button(t("common.apply", self.lang), "Primary", self.schedule)
        self.cancel_btn = make_button(t("windows.cancel_schedule", self.lang), on_click=self.cancel_schedule)
        schedule_layout.addLayout(hbox(
            make_label(t("windows.schedule_minutes", self.lang), "KeyLabel"),
            self.minutes,
            make_label(t("windows.schedule_action", self.lang), "KeyLabel"),
            self.schedule_action,
            self.schedule_btn,
            None,
            self.cancel_btn,
            spacing=9,
        ))
        self.add(schedule_card)

        startup_card, startup_layout = card(t("windows.startup", self.lang))
        self.startup_table = make_table(["Name", "Scope", "Enabled", "Controllable", "Command"])
        self.startup_table.setMinimumHeight(240)
        self.startup_table.itemSelectionChanged.connect(self._update_buttons)
        startup_layout.addWidget(self.startup_table)
        self.toggle_btn = make_button(t("windows.startup_enable", self.lang), on_click=self.toggle_startup)
        self.refresh_btn = make_button(
            t("common.refresh", self.lang), on_click=self.load_startup, icon="refresh", icon_color=colors["text"]
        )
        startup_layout.addLayout(hbox(None, self.refresh_btn, self.toggle_btn))
        self.add(startup_card)
        self.finish()
        self._update_buttons()

    def on_theme(self, theme: dict) -> None:
        for tile in self.power_tiles:
            tile.set_theme(theme)

    def on_show(self) -> None:
        self.load_startup()

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        for widget in (self.schedule_btn, self.cancel_btn, self.toggle_btn, self.refresh_btn):
            widget.setEnabled(not busy)

    def power(self, action: str) -> None:
        if self._busy:
            return
        label = t(f"windows.{action}", self.lang)
        if not confirm_dialog(self, label, f"{label}? This affects the whole computer."):
            return
        self._set_busy(True)
        run_async(self.router.windows.power, self._on_result, self._on_error, parent=self, action=action, confirm=True)

    def schedule(self) -> None:
        if self._busy:
            return
        action = self.schedule_action.currentData()
        minutes = int(self.minutes.value())
        if not confirm_dialog(self, t("windows.schedule", self.lang), f"{action} in {minutes} minutes?"):
            return
        self._set_busy(True)
        run_async(self.router.windows.schedule, self._on_result, self._on_error, parent=self, minutes=minutes, action=action)

    def cancel_schedule(self) -> None:
        if self._busy:
            return
        self._set_busy(True)
        run_async(self.router.windows.cancel_schedule, self._on_result, self._on_error, parent=self)

    def _on_error(self, message: str) -> None:
        self._set_busy(False)
        set_tone(self.result_label, f"✕ {error_text(message)}", "error")

    def _on_result(self, result: dict) -> None:
        self._set_busy(False)
        if "scheduled_in_seconds" in result:
            text = f"✓ {result.get('action')} scheduled in {result['scheduled_in_seconds']} s"
        elif "cancelled" in result:
            text = "✓ Scheduled shutdown cancelled"
        elif "action" in result:
            text = f"✓ {result['action']} command sent"
        else:
            text = f"✓ {result}"
        set_tone(self.result_label, text, "success")

    def load_startup(self) -> None:
        if self._busy:
            return
        self._set_busy(True)
        run_async(self.router.windows.startup_list, self._on_startup, self._on_error, parent=self)

    def _on_startup(self, data: dict) -> None:
        self._set_busy(False)
        self._items = data.get("items", [])
        rows = [
            [item.get("name"), item.get("scope"), "✓" if item.get("enabled") else "✕",
             "✓" if item.get("controllable") else "✕ (admin)", item.get("command")]
            for item in self._items
        ]
        fill_table(self.startup_table, rows)
        if not data.get("supported", True):
            set_tone(self.result_label, t("windows.startup_supported_only", self.lang), "warning")
        self._update_buttons()

    def _selected(self) -> dict | None:
        row = self.startup_table.currentRow()
        if 0 <= row < len(self._items):
            return self._items[row]
        return None

    def _update_buttons(self) -> None:
        item = self._selected()
        self.toggle_btn.setEnabled(bool(item and item.get("controllable") and not self._busy))

    def toggle_startup(self) -> None:
        item = self._selected()
        if self._busy or not item or not item.get("controllable"):
            return
        new_state = not bool(item.get("enabled"))
        self._set_busy(True)
        run_async(self.router.windows.startup_set, self._on_startup_set, self._on_error, parent=self,
                  payload={"name": item["name"], "scope": item["scope"], "enabled": new_state})

    def _on_startup_set(self, result: dict) -> None:
        self._set_busy(False)
        set_tone(self.result_label, f"✓ {result.get('name')}: {'enabled' if result.get('enabled') else 'disabled'}", "success")
        self.load_startup()
