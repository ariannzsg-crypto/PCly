"""RGB Studio page: real lighting control through the OpenRGB CLI."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QComboBox, QGridLayout, QSlider

from ...core.i18n import t
from ..widgets import ScrollPage, card, confirm_dialog, hbox, make_badge, make_button, make_label, set_badge_variant, set_tone
from ..workers import run_async
from .common import error_text

EFFECTS = ["static", "breathing", "rainbow", "color_cycle", "flashing"]


class RgbPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.lang = main.lang
        self._busy = False
        self._devices: list[dict] = []
        profile = self.router.config.get_path("rgb.profile", {}) or {}
        self._color = str(profile.get("color") or "#ff7a1a")

        header = self.page_title(t("rgb.title", self.lang), t("rgb.subtitle", self.lang))
        self.backend_badge = make_badge("", "muted")
        self.refresh_btn = make_button(t("common.refresh", self.lang), on_click=self.refresh, icon="refresh", icon_color=self._text_color())
        header.add_action(self.backend_badge)
        header.add_action(self.refresh_btn)

        backend_card, backend_layout = card(t("rgb.backend", self.lang), "OpenRGB / ASUS Aura")
        self.backend_label = make_label("", wrap=True)
        backend_layout.addWidget(self.backend_label)
        self.add(backend_card)

        devices_card, devices_layout = card(t("rgb.controls", self.lang))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        self.device_combo = QComboBox()
        grid.addWidget(make_label("Device", "KeyLabel"), 0, 0)
        grid.addWidget(self.device_combo, 0, 1, 1, 3)

        self.color_btn = make_button(self._color, on_click=self.pick_color)
        self.color_btn.setMinimumWidth(112)
        self.effect_combo = QComboBox()
        self.effect_combo.addItems(EFFECTS)
        index = self.effect_combo.findText(str(profile.get("effect") or "static"))
        if index >= 0:
            self.effect_combo.setCurrentIndex(index)
        grid.addWidget(make_label(t("rgb.color", self.lang), "KeyLabel"), 1, 0)
        grid.addWidget(self.color_btn, 1, 1, alignment=Qt.AlignLeft)
        grid.addWidget(make_label(t("rgb.effect", self.lang), "KeyLabel"), 1, 2)
        grid.addWidget(self.effect_combo, 1, 3)

        self.speed = QSlider(Qt.Horizontal)
        self.speed.setRange(0, 100)
        self.speed.setValue(int(profile.get("speed") or 50))
        self.speed_value = make_label("", "Muted")
        self.speed_value.setMinimumWidth(38)
        self.speed_value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.speed.valueChanged.connect(lambda value: self.speed_value.setText(f"{value}%"))
        self.brightness = QSlider(Qt.Horizontal)
        self.brightness.setRange(0, 100)
        self.brightness.setValue(int(profile.get("brightness") or 100))
        self.brightness_value = make_label("", "Muted")
        self.brightness_value.setMinimumWidth(38)
        self.brightness_value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.brightness.valueChanged.connect(lambda value: self.brightness_value.setText(f"{value}%"))
        self.speed_value.setText(f"{self.speed.value()}%")
        self.brightness_value.setText(f"{self.brightness.value()}%")
        grid.addWidget(make_label(t("rgb.speed", self.lang), "KeyLabel"), 2, 0)
        grid.addLayout(hbox(self.speed, self.speed_value, spacing=8), 2, 1)
        grid.addWidget(make_label(t("rgb.brightness", self.lang), "KeyLabel"), 2, 2)
        grid.addLayout(hbox(self.brightness, self.brightness_value, spacing=8), 2, 3)
        devices_layout.addLayout(grid)

        self.apply_color_btn = make_button(t("common.apply", self.lang), "Primary", self.apply_color)
        self.apply_effect_btn = make_button(t("common.apply", self.lang), on_click=self.apply_effect)
        self.power_on_btn = make_button("On", on_click=lambda: self.power(True), icon="power", icon_color=self._text_color())
        self.power_off_btn = make_button("Off", "Danger", lambda: self.power(False), icon="power", icon_color="#ff4d5a")
        devices_layout.addLayout(hbox(self.apply_color_btn, self.apply_effect_btn, None, self.power_on_btn, self.power_off_btn))
        self.result_label = make_label("", wrap=True)
        devices_layout.addWidget(self.result_label)
        self.add(devices_card)

        profile_card, profile_layout = card("Profile")
        self.profile_label = make_label("", "Muted", wrap=True)
        profile_layout.addWidget(self.profile_label)
        self.add(profile_card)
        self.finish()
        self._paint_color_button()

    def _text_color(self) -> str:
        colors = ((getattr(self.main, "_theme", None) or {}).get("colors") or {})
        return colors.get("text", "#f6f1e9")

    def _paint_color_button(self) -> None:
        self.color_btn.setText(f"\u200e{self._color}\u200e")
        self.color_btn.setStyleSheet(
            f"background: {self._color}; color: #0b0b0f; font-weight: 800; border: 1px solid rgba(255,255,255,0.25);"
        )

    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.refresh_btn.setEnabled(False)
        run_async(self.router.rgb.devices, self._on_data, self._on_error, parent=self)

    def _on_error(self, message: str) -> None:
        self._busy = False
        self.refresh_btn.setEnabled(True)
        set_tone(self.result_label, f"✕ {error_text(message)}", "error")

    def _on_data(self, data: dict) -> None:
        self._busy = False
        self.refresh_btn.setEnabled(True)
        lang = self.lang
        backend = data.get("backend", {})
        available = bool(data.get("available"))
        self._devices = data.get("devices", [])
        current = self.device_combo.currentData()
        self.device_combo.clear()
        for device in self._devices:
            self.device_combo.addItem(device["name"], device["id"])
        if current:
            index = self.device_combo.findData(current)
            if index >= 0:
                self.device_combo.setCurrentIndex(index)

        openrgb_ok = bool(backend.get("openrgb_available"))
        self.backend_badge.setText("OpenRGB ✓" if openrgb_ok else "OpenRGB ✕")
        set_badge_variant(self.backend_badge, "success" if openrgb_ok else "muted")
        lines = [
            f"OpenRGB: {backend.get('openrgb_path') or t('common.unavailable', lang)}",
            f"ASUS Aura software detected: {'✓' if backend.get('asar_aura_detected') else '✕'}",
        ]
        if not available:
            reason = data.get("reason") or "openrgb_not_found"
            lines.append(t("rgb.backend_missing", lang) if reason == "openrgb_not_found" else error_text(reason))
        elif not self._devices:
            lines.append("OpenRGB is installed but reported no devices. Start the OpenRGB SDK server and refresh.")
        self.backend_label.setText("\n".join(lines))

        profile = data.get("profile", {})
        self.profile_label.setText(
            f"Color: {profile.get('color', '—')} · Effect: {profile.get('effect', '—')} · "
            f"Speed: {profile.get('speed', '—')} · Brightness: {profile.get('brightness', '—')} · "
            f"Power: {'on' if profile.get('power', True) else 'off'}"
        )
        has_devices = bool(self._devices)
        for widget in (self.apply_color_btn, self.apply_effect_btn, self.power_on_btn, self.power_off_btn):
            widget.setEnabled(has_devices)

    def pick_color(self) -> None:
        color = QColorDialog.getColor(QColor(self._color), self, t("rgb.color", self.lang))
        if color.isValid():
            self._color = color.name()
            self._paint_color_button()

    def _device_id(self) -> str:
        return str(self.device_combo.currentData() or "")

    def apply_color(self) -> None:
        if self._busy or not self._device_id():
            return
        self._busy = True
        run_async(self.router.rgb.set_color, self._on_result, self._on_error, parent=self,
                  payload={"device_id": self._device_id(), "color": self._color})

    def apply_effect(self) -> None:
        if self._busy or not self._device_id():
            return
        self._busy = True
        run_async(self.router.rgb.set_effect, self._on_result, self._on_error, parent=self,
                  payload={"device_id": self._device_id(), "effect": self.effect_combo.currentText(),
                           "speed": int(self.speed.value()), "brightness": int(self.brightness.value())})

    def power(self, on: bool) -> None:
        if self._busy:
            return
        if not on and not confirm_dialog(self, t("rgb.power", self.lang), "Turn the lighting off?"):
            return
        self._busy = True
        run_async(self.router.rgb.power, self._on_result, self._on_error, parent=self,
                  payload={"on": on, "device_id": self._device_id() or None})

    def _on_result(self, result: dict) -> None:
        self._busy = False
        if "color" in result:
            text = f"✓ {result.get('device')} → {result['color']}"
        elif "effect" in result:
            text = f"✓ {result.get('device')} → {result['effect']} (speed and brightness are stored in the PCly profile)"
        else:
            text = f"✓ Power {'on' if result.get('power') else 'off'} · {result.get('devices', 1)} device(s)"
        set_tone(self.result_label, text, "success")
        self.refresh()
