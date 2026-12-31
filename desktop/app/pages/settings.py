"""Themes & Settings page: live theme engine, custom themes, import/export, language, updates."""
from __future__ import annotations

import re
import uuid
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QColorDialog, QComboBox, QFileDialog, QGridLayout, QLineEdit, QSlider

from ...core.i18n import t
from ...core.themes import (
    all_themes,
    effective_theme,
    export_theme,
    import_theme,
    make_custom_theme,
    theme_by_id,
)
from ..updates_ui import UpdatesPanel
from ..widgets import ScrollPage, card, hbox, make_button, make_label, set_tone, theme_colors
from .common import error_text


class SettingsPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.config = main.config
        self.lang = main.lang
        self._settings = self.config.get_path("theme", {}) or {}
        theme = getattr(main, "_theme", None)
        colors = theme_colors(theme)

        self.page_title(t("settings.title", self.lang), t("settings.subtitle", self.lang))

        # ---------- Appearance ----------
        self.body.addWidget(make_label(t("settings.appearance", self.lang).upper(), "SectionLabel"))
        theme_card, theme_layout = card(t("settings.theme", self.lang), t("settings.appearance_subtitle", self.lang))

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)

        self.theme_combo = QComboBox()
        self._fill_themes()
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        self.mode_combo = QComboBox()
        for code, key in (("auto", "settings.mode_auto"), ("dark", "settings.mode_dark"), ("light", "settings.mode_light")):
            self.mode_combo.addItem(t(key, self.lang), code)
        index = self.mode_combo.findData(self._settings.get("mode", "auto"))
        self.mode_combo.setCurrentIndex(max(0, index))
        self.mode_combo.currentIndexChanged.connect(lambda: self._update_theme(mode=self.mode_combo.currentData()))
        grid.addWidget(make_label(t("settings.theme", self.lang), "KeyLabel"), 0, 0)
        grid.addWidget(self.theme_combo, 0, 1)
        grid.addWidget(make_label(t("settings.mode", self.lang), "KeyLabel"), 0, 2)
        grid.addWidget(self.mode_combo, 0, 3)

        self.primary_btn = make_button("", on_click=self.pick_primary)
        self.accent_btn = make_button("", on_click=self.pick_accent)
        self.primary_btn.setMinimumWidth(112)
        self.accent_btn.setMinimumWidth(112)
        self.reset_btn = make_button(t("settings.reset_colors", self.lang), on_click=self.reset_colors)
        grid.addWidget(make_label(t("settings.primary", self.lang), "KeyLabel"), 1, 0)
        grid.addWidget(self.primary_btn, 1, 1, alignment=Qt.AlignLeft)
        grid.addWidget(make_label(t("settings.accent", self.lang), "KeyLabel"), 1, 2)
        colors_row = hbox(self.accent_btn, None, self.reset_btn, spacing=8)
        grid.addLayout(colors_row, 1, 3)

        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_slider.setRange(25, 100)
        self.opacity_slider.setValue(int(float(self._settings.get("opacity", 0.85) or 0.85) * 100))
        self.opacity_value = make_label("", "Muted")
        self.opacity_value.setMinimumWidth(42)
        self.opacity_value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.opacity_slider.valueChanged.connect(self._on_opacity)
        self.blur_slider = QSlider(Qt.Horizontal)
        self.blur_slider.setRange(0, 40)
        self.blur_slider.setValue(int(self._settings.get("blur", 18) or 18))
        self.blur_value = make_label("", "Muted")
        self.blur_value.setMinimumWidth(42)
        self.blur_value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.blur_slider.valueChanged.connect(self._on_blur)
        grid.addWidget(make_label(t("settings.opacity", self.lang), "KeyLabel"), 2, 0)
        grid.addLayout(hbox(self.opacity_slider, self.opacity_value, spacing=8), 2, 1)
        grid.addWidget(make_label(t("settings.blur", self.lang), "KeyLabel"), 2, 2)
        grid.addLayout(hbox(self.blur_slider, self.blur_value, spacing=8), 2, 3)

        self.anim_check = QCheckBox(t("settings.animations", self.lang))
        self.anim_check.setChecked(bool(self._settings.get("animations", True)))
        self.anim_check.toggled.connect(lambda checked: self._update_theme(animations=bool(checked)))
        grid.addWidget(self.anim_check, 3, 0, 1, 2)

        theme_layout.addLayout(grid)
        self.theme_result = make_label("", "Muted", wrap=True)
        self.theme_result.setVisible(False)
        theme_layout.addWidget(self.theme_result)
        self.add(theme_card)
        self._update_slider_labels()

        # ---------- Themes (custom + import/export) ----------
        self.body.addWidget(make_label(t("settings.themes_section", self.lang).upper(), "SectionLabel"))
        custom_card, custom_layout = card(t("settings.custom_themes", self.lang), t("settings.themes_subtitle", self.lang))
        self.custom_name = QLineEdit()
        self.custom_name.setPlaceholderText(t("settings.custom_theme_name", self.lang))
        self.create_btn = make_button(t("settings.custom_theme", self.lang), "Primary", self.create_custom)
        custom_layout.addLayout(hbox(self.custom_name, self.create_btn))
        self.custom_result = make_label("", "Muted", wrap=True)
        custom_layout.addWidget(self.custom_result)

        self.export_btn = make_button(t("settings.export", self.lang), on_click=self.export_file, icon="external", icon_color=colors["text"])
        self.import_btn = make_button(t("settings.import", self.lang), on_click=self.import_file, icon="download", icon_color=colors["text"])
        custom_layout.addLayout(hbox(self.export_btn, self.import_btn, None))
        self.io_result = make_label("", "Muted", wrap=True)
        custom_layout.addWidget(self.io_result)
        self.add(custom_card)

        # ---------- Updates ----------
        self.body.addWidget(make_label(t("update.section", self.lang).upper(), "SectionLabel"))
        self.updates_panel = UpdatesPanel(main)
        self.add(self.updates_panel)

        # ---------- Language ----------
        self.body.addWidget(make_label(t("settings.language", self.lang).upper(), "SectionLabel"))
        lang_card, lang_layout = card(t("settings.language", self.lang), t("settings.language_subtitle", self.lang))
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("English", "en")
        self.lang_combo.addItem("فارسی", "fa")
        self.lang_combo.setCurrentIndex(max(0, self.lang_combo.findData(self.lang)))
        self.lang_combo.currentIndexChanged.connect(self._on_language)
        lang_layout.addLayout(hbox(self.lang_combo, None))
        self.add(lang_card)
        self.finish()
        self._paint_color_buttons()

    def _text_color(self) -> str:
        return theme_colors(getattr(self.main, "_theme", None))["text"]

    def focus_updates(self) -> None:
        self.scroll.ensureWidgetVisible(self.updates_panel, 0, 48)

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
            button.setText(f"\u200e{color}\u200e")
            button.setStyleSheet(
                f"background: {color}; color: #0b0b0f; font-weight: 800; border: 1px solid rgba(255,255,255,0.25);"
            )

    def _update_slider_labels(self) -> None:
        self.opacity_value.setText(f"{self.opacity_slider.value()}%")
        self.blur_value.setText(f"{self.blur_slider.value()} px")

    def _on_opacity(self, value: int) -> None:
        self._update_slider_labels()
        self._update_theme(opacity=round(value / 100.0, 2))

    def _on_blur(self, value: int) -> None:
        self._update_slider_labels()
        self._update_theme(blur=int(value))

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
        set_tone(self.theme_result, f"✓ {t('settings.reset_done', self.lang)}", "success")
        self.theme_result.setVisible(True)

    def create_custom(self) -> None:
        name = self.custom_name.text().strip()
        if not name:
            set_tone(self.custom_result, f"✕ {t('settings.name_required', self.lang)}", "error")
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
        set_tone(self.custom_result, f"✓ {name}", "success")

    def export_file(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, t("settings.export", self.lang), "pcly-theme.json", "JSON (*.json)")
        if not path:
            return
        try:
            theme = effective_theme(self.config.get_path("theme", {}) or {})
            Path(path).write_text(export_theme(theme), encoding="utf-8")
        except OSError as exc:
            set_tone(self.io_result, f"✕ {exc}", "error")
            return
        set_tone(self.io_result, f"✓ {t('settings.exported', self.lang)} · {path}", "success")

    def import_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, t("settings.import", self.lang), "", "JSON (*.json)")
        if not path:
            return
        try:
            theme = import_theme(Path(path).read_text(encoding="utf-8"))
        except Exception as exc:
            set_tone(self.io_result, f"✕ {error_text(str(exc))}", "error")
            return
        settings = self.config.get_path("theme", {}) or {}
        custom = [item for item in (settings.get("custom_themes") or []) if item.get("id") != theme["id"]] + [theme]
        self._update_theme(theme_id=theme["id"], custom_themes=custom)
        self._fill_themes()
        set_tone(self.io_result, f"✓ {t('settings.imported', self.lang)} · {(theme.get('name') or {}).get('en', theme['id'])}", "success")

    def _on_language(self) -> None:
        lang = self.lang_combo.currentData()
        if lang and lang != self.lang:
            self.main.change_language(str(lang))
