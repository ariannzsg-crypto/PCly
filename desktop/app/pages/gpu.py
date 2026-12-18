"""GPU Tuning page: real GPU status, tuning controls are Coming Soon."""
from __future__ import annotations

from ...core.i18n import t
from ..widgets import ScrollPage, card, hbox, make_button, make_label
from ..workers import run_async
from .common import as_number, fmt_num

FEATURE_KEYS = [
    ("gpu.overclock", "Overclock"),
    ("gpu.mem_clock", "Memory Clock"),
    ("gpu.voltage", "Voltage Control"),
    ("gpu.power_limit", "Power Limit"),
    ("gpu.undervolt", "Undervolt"),
    ("gpu.stability", "Stability Test"),
    ("gpu.restore", "Restore Default Settings"),
]


class GpuPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.lang = main.lang
        self._busy = False

        self.page_title(t("gpu.title", self.lang), t("gpu.subtitle", self.lang))
        self.refresh_btn = make_button(t("common.refresh", self.lang), on_click=self.refresh)
        self.add_layout(hbox(make_label(t("gpu.notice", self.lang), "Muted", wrap=True), None, self.refresh_btn))

        info_card, info_layout = card("GPU", "Live status")
        self.info_label = make_label("", wrap=True)
        info_layout.addWidget(self.info_label)
        self.add(info_card)

        features_card, features_layout = card(t("gpu.title", self.lang))
        self.feature_labels = {}
        for key, _fallback in FEATURE_KEYS:
            value = make_label(t("common.unavailable", self.lang), "Muted")
            self.feature_labels[key] = value
            features_layout.addLayout(hbox(make_label(t(key, self.lang)), None, make_label(t("common.coming_soon", self.lang), "BadgeSoon")))
        self.add(features_card)
        self.finish()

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
        self.info_label.setText(f"✕ {message}")

    def _on_result(self, result: dict) -> None:
        self._busy = False
        self.refresh_btn.setEnabled(True)
        if not result.get("ok"):
            self.info_label.setText(f"✕ {result.get('error')}")
            return
        data = result.get("data", {})
        gpu = data.get("gpu", {})
        lang = self.lang
        na = t("common.unavailable", lang)
        vram = gpu.get("vram_total_mb")
        vram_text = (
            f"{fmt_num(gpu.get('vram_used_mb'), 0) or '—'} / {fmt_num(vram, 0)} MB"
            if vram
            else f"{fmt_num(gpu.get('vram_used_mb'), 0) or '—'} MB"
        )
        self.info_label.setText("\n".join([
            f"{gpu.get('name') or na}",
            f"{t('dash.gpu_usage', lang)}: {fmt_num(gpu.get('usage_pct'), 0) or na} %",
            f"{t('dash.gpu_temp', lang)}: {fmt_num(gpu.get('temp_c'), 1) or na} °C",
            f"{t('dash.gpu_clock', lang)}: {fmt_num(gpu.get('clock_mhz'), 0) or na} MHz",
            f"VRAM: {vram_text}",
            f"{t('dash.power', lang)}: {fmt_num(gpu.get('power_w'), 1) or na} W",
        ]))
        tuning = data.get("tuning", {})
        enabled = bool(tuning.get("enabled"))
        for key, _fallback in FEATURE_KEYS:
            self.feature_labels[key].setText(t("common.coming_soon", lang) if not enabled else "—")
