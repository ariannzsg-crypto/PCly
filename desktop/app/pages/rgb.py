"""RGB Studio page: real lighting control through the OpenRGB CLI."""
from __future__ import annotations

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QComboBox, QSlider

from ...core.i18n import t
from ..widgets import ScrollPage, card, confirm_dialog, hbox, make_button, make_label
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

        self.page_title(t("rgb.title", self.lang), t("rgb.subtitle", self.lang))
        self.backend_badge = make_label("", "Badge")
        self.refresh_btn = make_button(t("common.refresh", self.lang), on_click=self.refresh)
        self.add_layout(hbox(self.backend_badge, None, self.refresh_btn))

        backend_card, backend_layout = card(t("rgb.devices", self.lang), "OpenRGB / ASUS Aura")
        self.backend_label = make_label("", wrap=True)
        backend_layout.addWidget(self.backend_label)
        self.add(backend_card)

        devices_card, devices_layout = card(t("rgb.devices", self.lang))
        self.device_combo = QComboBox()
        devices_layout.addWidget(self.device_combo)
        self.color_btn = make_button(self._color, on_click=self.pick_color)
        self.effect_combo = QComboBox()
        self.effect_combo.addItems(EFFECTS)
        index = self.effect_combo.findText(str(profile.get("effect") or "static"))
        if index >= 0:
            self.effect_combo.setCurrentIndex(index)
        self.speed = QSlider()
        self.speed.setRange(0, 100)
        self.speed.setValue(int(profile.get("speed") or 50))
        self.brightness = QSlider()
        self.brightness.setRange(0, 100)
        self.brightness.setValue(int(profile.get("brightness") or 100))
        devices_layout.addLayout(hbox(make_label(t("rgb.color", self.lang), "Muted"), self.color_btn,
                                      make_label(t("rgb.effect", self.lang), "Muted"), self.effect_combo))
        devices_layout.addLayout(hbox(make_label(t("rgb.speed", self.lang), "Muted"), self.speed,
                                      make_label(t("rgb.brightness", self.lang), "Muted"), self.brightness))
        self.apply_color_btn = make_button(t("common.apply", self.lang), "Primary", self.apply_color)
        self.apply_effect_btn = make_button(t("common.apply", self.lang), on_click=self.apply_effect)
        self.power_on_btn = make_button("⏻ On", on_click=lambda: self.power(True))
        self.power_off_btn = make_button("⏻ Off", "Danger", lambda: self.power(False))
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

    def _paint_color_button(self) -> None:
        self.color_btn.setText(self._color)
        self.color_btn.setStyleSheet(f"background: {self._color}; color: #0b0b0f; font-weight: 800;")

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
        self.result_label.setText(f"✕ {error_text(message)}")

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

        self.backend_badge.setText("OpenRGB ✓" if backend.get("openrgb_available") else "OpenRGB ✕")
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
        self.result_label.setText(text)
        self.refresh()
