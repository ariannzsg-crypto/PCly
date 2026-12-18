"""Themes & Settings page: live theme engine, custom themes, import/export, language."""
from __future__ import annotations

import re
import uuid
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QColorDialog, QComboBox, QFileDialog, QLineEdit, QSlider

from ...core.i18n import t
from ...core.themes import (
    all_themes,
    effective_theme,
    export_theme,
    import_theme,
    make_custom_theme,
    theme_by_id,
)
from ..widgets import ScrollPage, card, hbox, make_button, make_label
from .common import error_text


class SettingsPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.config = main.config
        self.lang = main.lang
        self._settings = self.config.get_path("theme", {}) or {}

        self.page_title(t("settings.title", self.lang), t("app.tagline", self.lang))

        theme_card, theme_layout = card(t("settings.theme", self.lang))
        self.theme_combo = QComboBox()
        self._fill_themes()
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        self.mode_combo = QComboBox()
        for code, label in (("auto", "Auto"), ("dark", "Dark"), ("light", "Light")):
            self.mode_combo.addItem(label, code)
        index = self.mode_combo.findData(self._settings.get("mode", "auto"))
        self.mode_combo.setCurrentIndex(max(0, index))
        self.mode_combo.currentIndexChanged.connect(lambda: self._update_theme(mode=self.mode_combo.currentData()))
        theme_layout.addLayout(hbox(make_label(t("settings.theme", self.lang), "Muted"), self.theme_combo,
                                    make_label("Mode", "Muted"), self.mode_combo))

        self.primary_btn = make_button("", on_click=self.pick_primary)
        self.accent_btn = make_button("", on_click=self.pick_accent)
        self.reset_btn = make_button(t("settings.reset_colors", self.lang), on_click=self.reset_colors)
        theme_layout.addLayout(hbox(make_label(t("settings.primary", self.lang), "Muted"), self.primary_btn,
                                    make_label(t("settings.accent", self.lang), "Muted"), self.accent_btn, None, self.reset_btn))

        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_slider.setRange(25, 100)
        self.opacity_slider.setValue(int(float(self._settings.get("opacity", 0.58) or 0.58) * 100))
        self.opacity_slider.valueChanged.connect(lambda value: self._update_theme(opacity=round(value / 100.0, 2)))
        self.blur_slider = QSlider(Qt.Horizontal)
        self.blur_slider.setRange(0, 40)
        self.blur_slider.setValue(int(self._settings.get("blur", 18) or 18))
        self.blur_slider.valueChanged.connect(lambda value: self._update_theme(blur=int(value)))
        theme_layout.addLayout(hbox(make_label(t("settings.opacity", self.lang), "Muted"), self.opacity_slider,
                                    make_label(t("settings.blur", self.lang), "Muted"), self.blur_slider))
        self.anim_check = QCheckBox(t("settings.animations", self.lang))
        self.anim_check.setChecked(bool(self._settings.get("animations", True)))
        self.anim_check.toggled.connect(lambda checked: self._update_theme(animations=bool(checked)))
        theme_layout.addWidget(self.anim_check)
        self.add(theme_card)

        custom_card, custom_layout = card(t("settings.custom_theme", self.lang))
        self.custom_name = QLineEdit()
        self.custom_name.setPlaceholderText(t("settings.custom_theme_name", self.lang))
        self.create_btn = make_button(t("settings.custom_theme", self.lang), "Primary", self.create_custom)
        custom_layout.addLayout(hbox(self.custom_name, self.create_btn))
        self.custom_result = make_label("", "Muted", wrap=True)
        custom_layout.addWidget(self.custom_result)
        self.add(custom_card)

        io_card, io_layout = card(t("settings.import", self.lang) + " / " + t("settings.export", self.lang))
        self.export_btn = make_button(t("settings.export", self.lang), on_click=self.export_file)
        self.import_btn = make_button(t("settings.import", self.lang), on_click=self.import_file)
        io_layout.addLayout(hbox(self.export_btn, self.import_btn, None))
        self.io_result = make_label("", "Muted", wrap=True)
        io_layout.addWidget(self.io_result)
        self.add(io_card)

        lang_card, lang_layout = card(t("settings.language", self.lang))
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("English", "en")
        self.lang_combo.addItem("فارسی", "fa")
        self.lang_combo.setCurrentIndex(max(0, self.lang_combo.findData(self.lang)))
        self.lang_combo.currentIndexChanged.connect(self._on_language)
        lang_layout.addLayout(hbox(self.lang_combo, None))
        self.add(lang_card)
        self.finish()
        self._paint_color_buttons()

    # ---------- theme helpers ----------
    def _fill_themes(self) -> None:
        self.theme_combo.blockSignals(True)
        self.theme_combo.clear()
        custom = self._settings.get("custom_themes") or []
        for theme in all_themes() + list(custom):
            names = theme.get("name") or {}
            label = names.get(self.lang) or names.get("en") or theme["id"]
            self.theme_combo.addItem(label, theme["id"])
        index = self.theme_combo.findData(self._settings.get("theme_id", "midnight-glass"))
        self.theme_combo.setCurrentIndex(max(0, index))
        self.theme_combo.blockSignals(False)

    def _paint_color_buttons(self) -> None:
        colors = effective_theme(self._settings)["colors"]
        for button, color in ((self.primary_btn, colors["primary"]), (self.accent_btn, colors["accent"])):
            button.setText(str(color))
            button.setStyleSheet(f"background: {color}; color: #0b0b0f; font-weight: 800;")

    def _update_theme(self, **changes) -> None:
        settings = self.config.get_path("theme", {}) or {}
        settings.update(changes)
        self.config.set_path("theme", settings)
        self._settings = settings
        self.main.apply_theme()
        self._paint_color_buttons()

    def _on_theme_changed(self) -> None:
        theme_id = self.theme_combo.currentData()
        if theme_id:
            self._update_theme(theme_id=theme_id)

    def pick_primary(self) -> None:
        current = effective_theme(self._settings)["colors"]["primary"]
        color = QColorDialog.getColor(QColor(current), self, t("settings.primary", self.lang))
        if color.isValid():
            self._update_theme(primary=color.name())

    def pick_accent(self) -> None:
        current = effective_theme(self._settings)["colors"]["accent"]
        color = QColorDialog.getColor(QColor(current), self, t("settings.accent", self.lang))
        if color.isValid():
            self._update_theme(accent=color.name())

    def reset_colors(self) -> None:
        self._update_theme(primary=None, accent=None)

    def create_custom(self) -> None:
        name = self.custom_name.text().strip()
        if not name:
            self.custom_result.setText("Enter a name for the custom theme.")
            return
        settings = self.config.get_path("theme", {}) or {}
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or uuid.uuid4().hex[:6]
        theme_id = f"custom-{slug}"
        base = theme_by_id(settings.get("theme_id", "midnight-glass"), settings.get("custom_themes"))
        theme = make_custom_theme(theme_id, base, settings)
        theme["name"] = {"en": name, "fa": name}
        custom = [item for item in (settings.get("custom_themes") or []) if item.get("id") != theme_id] + [theme]
        self._update_theme(theme_id=theme_id, custom_themes=custom)
        self._fill_themes()
        self.custom_name.clear()
        self.custom_result.setText(f"✓ {name}")

    def export_file(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, t("settings.export", self.lang), "pcly-theme.json", "JSON (*.json)")
        if not path:
            return
        try:
            theme = effective_theme(self.config.get_path("theme", {}) or {})
            Path(path).write_text(export_theme(theme), encoding="utf-8")
        except OSError as exc:
            self.io_result.setText(f"✕ {exc}")
            return
        self.io_result.setText(f"✓ {path}")

    def import_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, t("settings.import", self.lang), "", "JSON (*.json)")
        if not path:
            return
        try:
            theme = import_theme(Path(path).read_text(encoding="utf-8"))
        except Exception as exc:
            self.io_result.setText(f"✕ {error_text(str(exc))}")
            return
        settings = self.config.get_path("theme", {}) or {}
        custom = [item for item in (settings.get("custom_themes") or []) if item.get("id") != theme["id"]] + [theme]
        self._update_theme(theme_id=theme["id"], custom_themes=custom)
        self._fill_themes()
        self.io_result.setText(f"✓ {(theme.get('name') or {}).get('en', theme['id'])}")

    def _on_language(self) -> None:
        lang = self.lang_combo.currentData()
        if lang and lang != self.lang:
            self.main.change_language(str(lang))
