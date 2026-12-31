"""Fan Control page: read-only unless LibreHardwareMonitor exposes control channels."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QGridLayout, QLineEdit

from ...core.i18n import t
from ..widgets import (
    ScrollPage,
    SelectableTile,
    card,
    clear_layout,
    empty_state,
    hbox,
    list_row,
    make_badge,
    make_button,
    make_icon_tile,
    make_label,
    set_badge_variant,
    set_tone,
    theme_colors,
    vbox,
)
from ..workers import run_async
from .common import error_text, fmt_num

MODES = [
    ("silent", "fan.silent", "volume"),
    ("balanced", "fan.balanced", "sliders"),
    ("performance", "fan.performance", "bolt"),
]


class FanPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.lang = main.lang
        self._busy = False
        self._controllable = False
        theme = getattr(main, "_theme", None)
        colors = theme_colors(theme)

        header = self.page_title(t("fan.title", self.lang), t("fan.subtitle", self.lang))
        self.badge = make_badge("", "muted")
        self.refresh_btn = make_button(
            t("common.refresh", self.lang), on_click=self.refresh, icon="refresh", icon_color=colors["text"]
        )
        header.add_action(self.badge)
        header.add_action(self.refresh_btn)
        self.notice = make_label("", "Muted", wrap=True)
        self.add(self.notice)

        columns = hbox(spacing=12)
        self.fans_card, fans_layout = card(t("fan.fans", self.lang), t("hardware.cooling", self.lang))
        self.fans_box = vbox(spacing=8)
        fans_layout.addLayout(self.fans_box)
        self.fans_empty = empty_state("fan", t("fan.no_fans", self.lang), theme=theme)
        fans_layout.addWidget(self.fans_empty)
        columns.addWidget(self.fans_card, 3)

        modes_card, modes_layout = card(t("fan.mode", self.lang), t("fan.control", self.lang))
        self.mode_tiles = hbox(spacing=8)
        self.mode_buttons: dict[str, SelectableTile] = {}
        for mode, key, icon_name in MODES:
            tile = SelectableTile(icon_name, t(key, self.lang), theme=theme, disabled=True, icon_size=28)
            tile.clicked.connect(lambda m=mode: self.set_mode(m))
            self.mode_buttons[mode] = tile
            self.mode_tiles.addWidget(tile, 1)
        modes_layout.addLayout(self.mode_tiles)
        self.profile_combo = QComboBox()
        self.apply_custom_btn = make_button(t("fan.custom", self.lang), on_click=self.apply_custom, icon="sliders", icon_color=colors["text"])
        custom_row = hbox(make_label(t("fan.custom", self.lang), "KeyLabel"), self.profile_combo, self.apply_custom_btn, spacing=8)
        custom_row.setStretch(1, 1)
        modes_layout.addLayout(custom_row)
        self.status_label = make_label("", "Muted", wrap=True)
        modes_layout.addWidget(self.status_label)
        columns.addWidget(modes_card, 2)
        self.add_layout(columns)

        curve_card, curve_layout = card(t("fan.curve", self.lang), t("fan.curve_format", self.lang))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        self.profile_name = QLineEdit()
        self.profile_name.setPlaceholderText(t("fan.profile_name_placeholder", self.lang))
        self.curve_edit = QLineEdit("30:30, 50:50, 70:70, 85:90, 95:100")
        self.save_profile_btn = make_button(t("common.save", self.lang), "Primary", self.save_profile)
        grid.addWidget(make_label(t("common.name", self.lang), "KeyLabel"), 0, 0)
        grid.addWidget(self.profile_name, 0, 1)
        grid.addWidget(make_label(t("fan.curve", self.lang), "KeyLabel"), 1, 0)
        grid.addWidget(self.curve_edit, 1, 1)
        grid.addWidget(self.save_profile_btn, 1, 2)
        curve_layout.addLayout(grid)
        self.curve_result = make_label("", "Muted", wrap=True)
        curve_layout.addWidget(self.curve_result)
        self.add(curve_card)
        self.finish()

    def on_theme(self, theme: dict) -> None:
        for tile in self.mode_buttons.values():
            tile.set_theme(theme)

    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.refresh_btn.setEnabled(False)
        run_async(self.router.fans.status, self._on_data, self._on_error, parent=self)

    def _on_error(self, message: str) -> None:
        self._busy = False
        self.refresh_btn.setEnabled(True)
        set_tone(self.status_label, f"✕ {error_text(message)}", "error")

    def _on_data(self, data: dict) -> None:
        self._busy = False
        self.refresh_btn.setEnabled(True)
        lang = self.lang
        na = t("common.unavailable", lang)
        theme = getattr(self.main, "_theme", None)
        self._controllable = bool(data.get("controllable"))
        self.badge.setText(t("fan.control", lang) + " ✓" if self._controllable else t("fan.read_only", lang))
        set_badge_variant(self.badge, "success" if self._controllable else "muted")
        self.notice.setText(t("fan.subtitle", lang) if self._controllable else t("fan.no_control", lang))
        fans = data.get("fans", [])
        clear_layout(self.fans_box)
        self.fans_empty.setVisible(not fans)
        for fan in fans:
            frame, row_layout = list_row()
            row_layout.addWidget(make_icon_tile("fan", theme, "primary", 32), 0, alignment=Qt.AlignVCenter)
            text_col = vbox(spacing=1)
            text_col.addWidget(make_label(str(fan.get("name") or "—"), "ValueLabel"))
            text_col.addWidget(make_label(str(fan.get("hardware") or "—"), "MetricSub"))
            row_layout.addLayout(text_col, 1)
            row_layout.addWidget(
                make_label(f"{fmt_num(fan.get('rpm'), 0) or na} RPM", "ValueLabel"), 0, alignment=Qt.AlignVCenter
            )
            controllable = bool(fan.get("controllable"))
            row_layout.addWidget(
                make_badge(
                    t("hardware.controllable", lang) if controllable else t("hardware.read_only", lang),
                    "success" if controllable else "muted",
                ),
                0, alignment=Qt.AlignVCenter,
            )
            self.fans_box.addWidget(frame)
        if fans:
            self.fans_box.addStretch(1)

        profiles = data.get("profiles", {}) or {}
        current = self.profile_combo.currentText()
        self.profile_combo.clear()
        self.profile_combo.addItems(sorted(profiles.keys()))
        if current:
            index = self.profile_combo.findText(current)
            if index >= 0:
                self.profile_combo.setCurrentIndex(index)

        mode = str(data.get("mode") or "")
        for key, tile in self.mode_buttons.items():
            tile.set_disabled(not self._controllable)
            tile.set_selected(key == mode)
        self.apply_custom_btn.setEnabled(self._controllable and bool(profiles))
        applied = fmt_num(data.get("applied_percent"), 0)
        lines = [t("fan.status_mode", lang).format(mode=mode or "—")]
        if applied is not None:
            lines.append(t("fan.status_applied", lang).format(value=applied))
        if data.get("last_error"):
            lines.append(t("fan.status_error", lang).format(error=error_text(str(data["last_error"]))))
        set_tone(self.status_label, " · ".join(lines), "muted")

    def set_mode(self, mode: str) -> None:
        if self._busy or not self._controllable:
            return
        self._busy = True
        payload = {"mode": mode}
        if mode == "custom":
            payload["profile"] = self.profile_combo.currentText() or None
        run_async(self.router.fans.set_mode, self._on_data, self._on_error, parent=self, payload=payload)

    def apply_custom(self) -> None:
        self.set_mode("custom")

    def save_profile(self) -> None:
        name = self.profile_name.text().strip()
        curve = []
        try:
            for part in self.curve_edit.text().split(","):
                if not part.strip():
                    continue
                temp, percent = part.split(":")
                curve.append([float(temp), float(percent)])
        except ValueError:
            set_tone(self.curve_result, f"✕ {error_text('invalid_curve')}", "error")
            return
        self.save_profile_btn.setEnabled(False)
        run_async(
            self.router.fans.save_profile, self._on_saved, self._on_error, parent=self,
            payload={"name": name, "curve": curve},
        )

    def _on_saved(self, result: dict) -> None:
        self.save_profile_btn.setEnabled(True)
        set_tone(self.curve_result, f"✓ {result.get('saved')}", "success")
        self.refresh()
