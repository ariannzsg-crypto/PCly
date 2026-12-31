"""Fan Control page: read-only unless LibreHardwareMonitor exposes control channels."""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QGridLayout, QLineEdit

from ...core.i18n import t
from ..widgets import ScrollPage, card, hbox, make_badge, make_button, make_label, set_badge_variant, set_tone
from ..workers import run_async
from .common import error_text, fmt_num


class FanPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.lang = main.lang
        self._busy = False
        self._controllable = False

        header = self.page_title(t("fan.title", self.lang), t("fan.subtitle", self.lang))
        self.badge = make_badge("", "muted")
        self.refresh_btn = make_button(t("common.refresh", self.lang), on_click=self.refresh, icon="refresh", icon_color=self._text_color())
        header.add_action(self.badge)
        header.add_action(self.refresh_btn)
        self.notice = make_label("", "Muted", wrap=True)
        self.add(self.notice)

        fans_card, fans_layout = card(t("fan.fans", self.lang))
        self.fans_label = make_label("", wrap=True)
        fans_layout.addWidget(self.fans_label)
        self.add(fans_card)

        modes_card, modes_layout = card(t("fan.mode", self.lang))
        self.mode_buttons = {}
        row = hbox(spacing=8)
        for mode, key in (("silent", "fan.silent"), ("balanced", "fan.balanced"), ("performance", "fan.performance")):
            button = make_button(t(key, self.lang), on_click=lambda checked=False, m=mode: self.set_mode(m))
            self.mode_buttons[mode] = button
            row.addWidget(button)
        row.addStretch(1)
        modes_layout.addLayout(row)
        self.profile_combo = QComboBox()
        self.apply_custom_btn = make_button(t("fan.custom", self.lang), on_click=self.apply_custom)
        custom_row = hbox(make_label(t("fan.custom", self.lang), "KeyLabel"), self.profile_combo, self.apply_custom_btn)
        custom_row.setStretch(1, 1)
        modes_layout.addLayout(custom_row)
        self.status_label = make_label("", "Muted", wrap=True)
        modes_layout.addWidget(self.status_label)
        self.add(modes_card)

        curve_card, curve_layout = card(t("fan.custom", self.lang), "Format: temp:percent, temp:percent")
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        self.profile_name = QLineEdit()
        self.profile_name.setPlaceholderText("Profile name")
        self.curve_edit = QLineEdit("30:30, 50:50, 70:70, 85:90, 95:100")
        self.save_profile_btn = make_button(t("common.save", self.lang), "Primary", self.save_profile)
        grid.addWidget(make_label("Name", "KeyLabel"), 0, 0)
        grid.addWidget(self.profile_name, 0, 1)
        grid.addWidget(make_label("Curve", "KeyLabel"), 1, 0)
        grid.addWidget(self.curve_edit, 1, 1)
        grid.addWidget(self.save_profile_btn, 1, 2)
        curve_layout.addLayout(grid)
        self.curve_result = make_label("", "Muted", wrap=True)
        curve_layout.addWidget(self.curve_result)
        self.add(curve_card)
        self.finish()

    def _text_color(self) -> str:
        colors = ((getattr(self.main, "_theme", None) or {}).get("colors") or {})
        return colors.get("text", "#f6f1e9")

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
        self._controllable = bool(data.get("controllable"))
        self.badge.setText("Control ✓" if self._controllable else "Read-only")
        set_badge_variant(self.badge, "success" if self._controllable else "muted")
        self.notice.setText(
            t("fan.subtitle", lang) if self._controllable
            else t("fan.no_control", lang) + (f" ({data.get('lhm_error')})" if data.get("lhm_error") else "")
        )
        fans = data.get("fans", [])
        if fans:
            self.fans_label.setText("\n".join(
                f"{fan['name']} ({fan['hardware']}): {fmt_num(fan.get('rpm'), 0) or na} RPM · "
                + ("controllable" if fan.get("controllable") else "read-only")
                for fan in fans
            ))
        else:
            self.fans_label.setText(f"Fan speed: {na}")

        profiles = data.get("profiles", {}) or {}
        current = self.profile_combo.currentText()
        self.profile_combo.clear()
        self.profile_combo.addItems(sorted(profiles.keys()))
        if current:
            index = self.profile_combo.findText(current)
            if index >= 0:
                self.profile_combo.setCurrentIndex(index)

        for button in self.mode_buttons.values():
            button.setEnabled(self._controllable)
        self.apply_custom_btn.setEnabled(self._controllable and bool(profiles))
        mode = data.get("mode") or "—"
        applied = fmt_num(data.get("applied_percent"), 0)
        lines = [f"{t('fan.mode', lang)}: {mode}"]
        if applied is not None:
            lines.append(f"Applied fan speed: {applied} %")
        if data.get("last_error"):
            lines.append(f"Last error: {error_text(str(data['last_error']))}")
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
        run_async(self.router.fans.save_profile, self._on_saved, self._on_error, parent=self,
                  payload={"name": name, "curve": curve})

    def _on_saved(self, result: dict) -> None:
        self.save_profile_btn.setEnabled(True)
        set_tone(self.curve_result, f"✓ {result.get('saved')}", "success")
        self.refresh()
