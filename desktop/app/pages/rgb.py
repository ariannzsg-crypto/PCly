"""RGB Studio page: real lighting control through the OpenRGB CLI."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import QColorDialog, QComboBox, QGridLayout, QSlider

from ...core.i18n import t
from .. import icons
from ..visuals import ColorSwatch, RgbPreview
from ..widgets import (
    ScrollPage,
    SelectableTile,
    card,
    card_with_actions,
    confirm_dialog,
    hbox,
    make_badge,
    make_button,
    make_label,
    set_badge_variant,
    set_tone,
    theme_colors,
    vbox,
)
from ..workers import run_async
from .common import error_text

EFFECTS = ["static", "breathing", "rainbow", "color_cycle", "flashing"]
EFFECT_ICONS = {
    "static": "palette",
    "breathing": "volume",
    "rainbow": "rgb",
    "color_cycle": "refresh",
    "flashing": "bolt",
}
SWATCHES = ["#7c5cff", "#a78bfa", "#38bdf8", "#2dd4a8", "#f5b84a", "#ff7a1a", "#ff5d6c", "#f472b6", "#ffffff"]


class RgbPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.lang = main.lang
        self._busy = False
        self._devices: list[dict] = []
        self._power = True
        profile = self.router.config.get_path("rgb.profile", {}) or {}
        self._color = str(profile.get("color") or "#7c5cff")
        self._effect = str(profile.get("effect") or "static")
        if self._effect not in EFFECTS:
            self._effect = "static"
        theme = getattr(main, "_theme", None)
        colors = theme_colors(theme)

        header = self.page_title(t("rgb.title", self.lang), t("rgb.subtitle", self.lang))
        self.backend_badge = make_badge("", "muted")
        self.refresh_btn = make_button(
            t("common.refresh", self.lang), on_click=self.refresh, icon="refresh", icon_color=colors["text"]
        )
        header.add_action(self.backend_badge)
        header.add_action(self.refresh_btn)

        main_row = hbox(spacing=12)

        preview_card, preview_layout = card_with_actions(
            t("rgb.preview", self.lang), "",
            [
                make_button("On", on_click=lambda: self.power(True), icon="power", icon_color=colors["success"], small=True),
                make_button("Off", "Danger", lambda: self.power(False), icon="power", icon_color="#ffffff", small=True),
            ],
        )
        self.preview = RgbPreview()
        self.preview.setMinimumHeight(300)
        preview_layout.addWidget(self.preview, 1)
        self.preview_caption = make_label("", "Muted", wrap=True)
        preview_layout.addWidget(self.preview_caption)
        main_row.addWidget(preview_card, 2)

        right_col = vbox(spacing=12)

        effects_card, effects_layout = card(t("rgb.controls", self.lang), "OpenRGB / ASUS Aura")
        self.device_combo = QComboBox()
        device_row = hbox(make_label(t("rgb.device", self.lang), "KeyLabel"), self.device_combo, spacing=10)
        device_row.setStretch(1, 1)
        effects_layout.addLayout(device_row)
        effects_layout.addWidget(make_label(t("rgb.effects", self.lang), "SectionLabel"))
        effects_grid = QGridLayout()
        effects_grid.setHorizontalSpacing(8)
        effects_grid.setVerticalSpacing(8)
        self.effect_tiles: dict[str, SelectableTile] = {}
        for index, name in enumerate(EFFECTS):
            tile = SelectableTile(
                EFFECT_ICONS.get(name, "palette"),
                t(f"rgb.effect.{name}", self.lang),
                theme=theme,
                selected=name == self._effect,
                icon_size=26,
            )
            tile.clicked.connect(lambda n=name: self._select_effect(n))
            self.effect_tiles[name] = tile
            effects_grid.addWidget(tile, index // 3, index % 3)
        effects_layout.addLayout(effects_grid)

        color_row = hbox(spacing=8)
        self.swatches: list[ColorSwatch] = []
        for hex_color in SWATCHES:
            swatch = ColorSwatch(hex_color, selected=hex_color.lower() == self._color.lower())
            swatch.clicked.connect(self._set_color)
            self.swatches.append(swatch)
            color_row.addWidget(swatch)
        color_row.addStretch(1)
        self.color_btn = make_button(self._color, on_click=self.pick_color, small=True)
        self.color_btn.setMinimumWidth(104)
        color_row.addWidget(self.color_btn)
        effects_layout.addLayout(color_row)

        self.speed = QSlider(Qt.Horizontal)
        self.speed.setRange(0, 100)
        self.speed.setValue(int(profile.get("speed") or 50))
        self.speed_value = make_label("", "Muted")
        self.speed_value.setMinimumWidth(42)
        self.speed_value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.speed.valueChanged.connect(lambda value: self.speed_value.setText(f"{value}%"))
        self.brightness = QSlider(Qt.Horizontal)
        self.brightness.setRange(0, 100)
        self.brightness.setValue(int(profile.get("brightness") or 100))
        self.brightness_value = make_label("", "Muted")
        self.brightness_value.setMinimumWidth(42)
        self.brightness_value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.brightness.valueChanged.connect(lambda value: self.brightness_value.setText(f"{value}%"))
        self.speed_value.setText(f"{self.speed.value()}%")
        self.brightness_value.setText(f"{self.brightness.value()}%")
        sliders_grid = QGridLayout()
        sliders_grid.setHorizontalSpacing(12)
        sliders_grid.setVerticalSpacing(8)
        sliders_grid.setColumnStretch(1, 1)
        sliders_grid.setColumnStretch(3, 1)
        sliders_grid.addWidget(make_label(t("rgb.speed", self.lang), "KeyLabel"), 0, 0)
        sliders_grid.addLayout(hbox(self.speed, self.speed_value, spacing=8), 0, 1)
        sliders_grid.addWidget(make_label(t("rgb.brightness", self.lang), "KeyLabel"), 0, 2)
        sliders_grid.addLayout(hbox(self.brightness, self.brightness_value, spacing=8), 0, 3)
        effects_layout.addLayout(sliders_grid)

        self.apply_color_btn = make_button(t("rgb.apply_color", self.lang), "Primary", self.apply_color, icon="palette", icon_color="#ffffff")
        self.apply_effect_btn = make_button(t("rgb.apply_effect", self.lang), on_click=self.apply_effect, icon="bolt", icon_color=colors["text"])
        self.result_label = make_label("", wrap=True)
        effects_layout.addLayout(hbox(self.apply_color_btn, self.apply_effect_btn, None, spacing=8))
        effects_layout.addWidget(self.result_label)
        right_col.addWidget(effects_card)
        main_row.addLayout(right_col, 3)
        self.add_layout(main_row)

        bottom_row = hbox(spacing=12)
        backend_card, backend_layout = card(t("rgb.backend", self.lang), "OpenRGB / ASUS Aura")
        self.backend_label = make_label("", wrap=True)
        backend_layout.addWidget(self.backend_label)
        bottom_row.addWidget(backend_card, 3)
        profile_card, profile_layout = card(t("rgb.profile", self.lang))
        self.profile_label = make_label("", "Muted", wrap=True)
        profile_layout.addWidget(self.profile_label)
        bottom_row.addWidget(profile_card, 2)
        self.add_layout(bottom_row)
        self.finish()
        self._paint_color_button()
        self._paint_preview()

    def on_theme(self, theme: dict) -> None:
        self.preview.set_theme(theme)
        colors = theme_colors(theme)
        self.apply_color_btn.setIcon(QIcon(icons.icon_pixmap("palette", "#ffffff", 16)))
        self.apply_effect_btn.setIcon(QIcon(icons.icon_pixmap("bolt", colors["text"], 16)))
        self.refresh_btn.setIcon(QIcon(icons.icon_pixmap("refresh", colors["text"], 16)))
        for tile in self.effect_tiles.values():
            tile.set_theme(theme)

    def _paint_color_button(self) -> None:
        self.color_btn.setText(f"\u200e{self._color}\u200e")
        self.color_btn.setStyleSheet(
            f"background: {self._color}; color: #0b0b0f; font-weight: 800; border: 1px solid rgba(255,255,255,0.25);"
        )

    def _paint_preview(self) -> None:
        self.preview.set_state(self._color, self._effect, self._power)
        self.preview_caption.setText(
            f"{t(f'rgb.effect.{self._effect}', self.lang)} · {self._color} · "
            + (t("rgb.power_on", self.lang) if self._power else t("rgb.power_off", self.lang))
        )

    def _sync_swatches(self) -> None:
        for swatch in self.swatches:
            swatch.set_selected(swatch.color_hex().lower() == self._color.lower())

    def _set_color(self, color: str) -> None:
        self._color = str(color)
        self._paint_color_button()
        self._sync_swatches()
        self._paint_preview()

    def _select_effect(self, name: str) -> None:
        self._effect = name
        for key, tile in self.effect_tiles.items():
            tile.set_selected(key == name)
        self._paint_preview()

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
        if not self._devices:
            self.device_combo.addItem(t("rgb.device_none", lang), "")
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
            lines.append(t("rgb.device_none", lang))
        self.backend_label.setText("\n".join(lines))

        profile = data.get("profile", {})
        self._power = bool(profile.get("power", True))
        self._paint_preview()
        self.profile_label.setText(
            f"Color: {profile.get('color', '—')} · Effect: {profile.get('effect', '—')} · "
            f"Speed: {profile.get('speed', '—')} · Brightness: {profile.get('brightness', '—')} · "
            f"Power: {t('rgb.power_on', lang) if profile.get('power', True) else t('rgb.power_off', lang)}"
        )
        has_devices = bool(self._devices)
        for widget in (self.apply_color_btn, self.apply_effect_btn):
            widget.setEnabled(has_devices)

    def pick_color(self) -> None:
        color = QColorDialog.getColor(QColor(self._color), self, t("rgb.color", self.lang))
        if color.isValid():
            self._set_color(color.name())

    def _device_id(self) -> str:
        return str(self.device_combo.currentData() or "")

    def apply_color(self) -> None:
        if self._busy or not self._device_id():
            return
        self._busy = True
        run_async(
            self.router.rgb.set_color, self._on_result, self._on_error, parent=self,
            payload={"device_id": self._device_id(), "color": self._color},
        )

    def apply_effect(self) -> None:
        if self._busy or not self._device_id():
            return
        self._busy = True
        run_async(
            self.router.rgb.set_effect, self._on_result, self._on_error, parent=self,
            payload={
                "device_id": self._device_id(), "effect": self._effect,
                "speed": int(self.speed.value()), "brightness": int(self.brightness.value()),
            },
        )

    def power(self, on: bool) -> None:
        if self._busy:
            return
        if not on and not confirm_dialog(self, t("rgb.power", self.lang), "Turn the lighting off?"):
            return
        self._busy = True
        run_async(
            self.router.rgb.power, self._on_result, self._on_error, parent=self,
            payload={"on": on, "device_id": self._device_id() or None},
        )

    def _on_result(self, result: dict) -> None:
        self._busy = False
        if "color" in result:
            text = f"✓ {result.get('device')} → {result['color']}"
        elif "effect" in result:
            text = f"✓ {result.get('device')} → {result['effect']}"
        else:
            self._power = bool(result.get("power"))
            text = f"✓ Power {'on' if self._power else 'off'} · {result.get('devices', 1)} device(s)"
            self._paint_preview()
        set_tone(self.result_label, text, "success")
        self.refresh()
