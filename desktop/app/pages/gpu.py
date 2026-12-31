"""GPU Tuning page: real GPU status, tuning controls are Coming Soon."""
from __future__ import annotations

from PySide6.QtCore import Qt

from ...core.i18n import t
from ..widgets import (
    MetricCard,
    ScrollPage,
    card,
    card_with_actions,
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
from .common import fmt_num


def _with_unit(value, unit: str, digits: int, na: str) -> str:
    text = fmt_num(value, digits)
    return f"{text} {unit}" if text is not None else na

FEATURE_KEYS = [
    ("gpu.overclock", "Overclock", "bolt"),
    ("gpu.mem_clock", "Memory Clock", "clock"),
    ("gpu.voltage", "Voltage Control", "bolt"),
    ("gpu.power_limit", "Power Limit", "power"),
    ("gpu.undervolt", "Undervolt", "sliders"),
    ("gpu.stability", "Stability Test", "shield"),
    ("gpu.restore", "Restore Default Settings", "refresh"),
]


class GpuPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.lang = main.lang
        self._busy = False
        theme = getattr(main, "_theme", None)
        colors = theme_colors(theme)

        header = self.page_title(t("gpu.title", self.lang), t("gpu.subtitle", self.lang))
        self.refresh_btn = make_button(
            t("common.refresh", self.lang), on_click=self.refresh, icon="refresh", icon_color=colors["text"]
        )
        header.add_action(self.refresh_btn)
        self.notice = make_label(t("gpu.notice", self.lang), "Muted", wrap=True)
        self.add(self.notice)

        metrics = hbox(spacing=12)
        self.usage_card = MetricCard(t("dash.gpu_usage", self.lang), "%", "gpu", theme=theme, ring=True)
        self.temp_card = MetricCard(t("dash.gpu_temp", self.lang), "°C", "temp", theme=theme)
        self.clock_card = MetricCard(t("dash.gpu_clock", self.lang), "MHz", "clock", theme=theme)
        self.power_card = MetricCard(t("dash.power", self.lang), "W", "power", theme=theme)
        for widget in (self.usage_card, self.temp_card, self.clock_card, self.power_card):
            metrics.addWidget(widget)
        self.add_layout(metrics)

        columns = hbox(spacing=12)
        info_card, info_layout = card(t("gpu.model", self.lang), t("gpu.live_status", self.lang))
        self.info_label = make_label("", wrap=True)
        self.info_label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        info_layout.addWidget(self.info_label)
        info_layout.addStretch(1)
        columns.addWidget(info_card, 2)

        self.features_count = make_badge(t("common.coming_soon", self.lang), "warning")
        features_card, features_layout = card_with_actions(
            t("gpu.features", self.lang), "", [self.features_count]
        )
        self.feature_labels: dict[str, object] = {}
        self.feature_box = vbox(spacing=7)
        for key, _fallback, icon_name in FEATURE_KEYS:
            frame, row_layout = list_row()
            row_layout.addWidget(make_icon_tile(icon_name, theme, "primary", 30), 0, alignment=Qt.AlignVCenter)
            row_layout.addWidget(make_label(t(key, self.lang), "ValueLabel"), 1, alignment=Qt.AlignVCenter)
            value = make_badge(t("common.coming_soon", self.lang), "warning")
            self.feature_labels[key] = value
            row_layout.addWidget(value, 0, alignment=Qt.AlignVCenter)
            self.feature_box.addWidget(frame)
        self.feature_box.addStretch(1)
        features_layout.addLayout(self.feature_box)
        columns.addWidget(features_card, 3)
        self.add_layout(columns)
        self.finish()

    def on_theme(self, theme: dict) -> None:
        for widget in (self.usage_card, self.temp_card, self.clock_card, self.power_card):
            widget.set_theme(theme)

    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.refresh_btn.setEnabled(False)
        run_async(self.router.handle, self._on_result, self._on_error, parent=self, action="gpu.status", payload={})

    def _on_error(self, message: str) -> None:
        self._busy = False
        self.refresh_btn.setEnabled(True)
        set_tone(self.info_label, f"✕ {message}", "error")

    def _on_result(self, result: dict) -> None:
        self._busy = False
        self.refresh_btn.setEnabled(True)
        if not result.get("ok"):
            set_tone(self.info_label, f"✕ {result.get('error')}", "error")
            return
        data = result.get("data", {})
        gpu = data.get("gpu", {})
        lang = self.lang
        na = t("common.unavailable", lang)
        usage = gpu.get("usage_pct")
        self.usage_card.set_value(fmt_num(usage, 0), progress=usage, unavailable_text=na)
        self.temp_card.set_value(fmt_num(gpu.get("temp_c"), 1), unavailable_text=na)
        self.clock_card.set_value(fmt_num(gpu.get("clock_mhz"), 0), unavailable_text=na)
        self.power_card.set_value(fmt_num(gpu.get("power_w"), 1), unavailable_text=na)
        vram = gpu.get("vram_total_mb")
        vram_text = (
            f"{fmt_num(gpu.get('vram_used_mb'), 0) or '—'} / {fmt_num(vram, 0)} MB"
            if vram
            else f"{fmt_num(gpu.get('vram_used_mb'), 0) or '—'} MB"
        )
        self.info_label.setText("\n".join([
            f"{gpu.get('name') or na}",
            f"{t('dash.gpu_usage', lang)}: {_with_unit(gpu.get('usage_pct'), '%', 0, na)}",
            f"{t('dash.gpu_temp', lang)}: {_with_unit(gpu.get('temp_c'), '°C', 1, na)}",
            f"{t('dash.gpu_clock', lang)}: {_with_unit(gpu.get('clock_mhz'), 'MHz', 0, na)}",
            f"{t('gpu.vram', lang)}: {vram_text}",
            f"{t('dash.power', lang)}: {_with_unit(gpu.get('power_w'), 'W', 1, na)}",
        ]))
        tuning = data.get("tuning", {})
        enabled = bool(tuning.get("enabled"))
        for key, _fallback, _icon in FEATURE_KEYS:
            badge = self.feature_labels[key]
            if enabled:
                badge.setText("—")
                set_badge_variant(badge, "muted")
            else:
                badge.setText(t("common.coming_soon", lang))
                set_badge_variant(badge, "warning")
