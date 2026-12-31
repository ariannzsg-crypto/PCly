"""Network Manager page: live throughput, interfaces, diagnostics."""
from __future__ import annotations

from PySide6.QtCore import QTimer

from ...core.i18n import t
from ..visuals import Sparkline
from ..widgets import (
    MetricCard,
    ScrollPage,
    card,
    fill_table,
    hbox,
    make_button,
    make_label,
    make_table,
    set_tone,
    stat_block,
    theme_colors,
)
from ..workers import run_async
from .common import as_number, error_text, fmt_bytes, fmt_num


class NetworkPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.lang = main.lang
        self._busy = False
        self._diag_busy = False
        self._history: list[float | None] = []
        theme = getattr(main, "_theme", None)
        colors = theme_colors(theme)

        header = self.page_title(t("network.title", self.lang), t("network.subtitle", self.lang))
        self.refresh_btn = make_button(
            t("common.refresh", self.lang), on_click=self.refresh, icon="refresh", icon_color=colors["text"]
        )
        self.diag_btn = make_button(
            t("network.diagnose", self.lang), "Primary", self.diagnose, icon="ping", icon_color="#ffffff"
        )
        header.add_action(self.refresh_btn)
        header.add_action(self.diag_btn)

        row = hbox(spacing=12)
        self.down_card = MetricCard(t("network.download", self.lang), "Kbit/s", "download", theme=theme)
        self.up_card = MetricCard(t("network.upload", self.lang), "Kbit/s", "upload", theme=theme)
        self.ping_card = MetricCard(t("network.ping", self.lang), "ms", "ping", theme=theme)
        row.addWidget(self.down_card)
        row.addWidget(self.up_card)
        row.addWidget(self.ping_card)
        self.add_layout(row)

        chart_card, chart_layout = card(t("network.throughput", self.lang), t("network.range_3m", self.lang))
        self.spark = Sparkline(colors["success"], 130)
        chart_layout.addWidget(self.spark)
        stats_row = hbox(spacing=22)
        self.chart_now = stat_block(stats_row, t("hardware.stat_current", self.lang))
        self.chart_avg = stat_block(stats_row, t("network.average", self.lang))
        self.chart_peak = stat_block(stats_row, t("network.peak", self.lang))
        stats_row.addStretch(1)
        chart_layout.addLayout(stats_row)
        self.add(chart_card)

        iface_card, iface_layout = card(t("network.interfaces", self.lang))
        self.iface_table = make_table([
            t("network.if_name", self.lang), t("network.if_up", self.lang), t("network.if_speed", self.lang),
            t("network.if_addresses", self.lang), t("network.if_sent", self.lang), t("network.if_received", self.lang),
        ])
        self.iface_table.setMinimumHeight(180)
        iface_layout.addWidget(self.iface_table)
        self.add(iface_card)

        columns = hbox(spacing=12)
        per_app_card, per_app_layout = card(t("network.per_app", self.lang))
        self.per_app_label = make_label("", "Muted", wrap=True)
        per_app_layout.addWidget(self.per_app_label)
        columns.addWidget(per_app_card, 2)

        diag_card, diag_layout = card(t("network.diagnose", self.lang))
        self.diag_label = make_label("", wrap=True)
        diag_layout.addWidget(self.diag_label)
        columns.addWidget(diag_card, 3)
        self.add_layout(columns)
        self.finish()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(2000)

    def on_theme(self, theme: dict) -> None:
        colors = theme_colors(theme)
        self.spark.set_color(colors["success"])
        for card_widget in (self.down_card, self.up_card, self.ping_card):
            card_widget.set_theme(theme)

    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        if self._busy or not self.isVisible():
            return
        self._busy = True
        run_async(self.router.network.status, self._on_data, self._on_error, parent=self)

    def _on_error(self, message: str) -> None:
        self._busy = False
        set_tone(self.diag_label, f"✕ {error_text(message)}", "error")

    def _on_data(self, data: dict) -> None:
        self._busy = False
        lang = self.lang
        na = t("common.unavailable", lang)
        down = as_number(data.get("net_down"))
        up = as_number(data.get("net_up"))
        ping = as_number(data.get("ping_ms"))
        self.down_card.set_value(fmt_num(down, 0), unavailable_text=na)
        self.up_card.set_value(fmt_num(up, 0), unavailable_text=na)
        self.ping_card.set_value(fmt_num(ping, 1), unavailable_text=na)
        self._history.append(down)
        self._history = self._history[-90:]
        valid = [value for value in self._history if value is not None]
        peak = max(valid) if valid else 0.0
        self.spark.set_values([
            None if value is None else (value / peak * 100.0 if peak > 0 else 0.0)
            for value in self._history
        ])
        if valid:
            self.chart_now.setText(f"{fmt_num(valid[-1], 0)} Kbit/s")
            self.chart_avg.setText(f"{fmt_num(sum(valid) / len(valid), 0)} Kbit/s")
            self.chart_peak.setText(f"{fmt_num(max(valid), 0)} Kbit/s")
        else:
            for label in (self.chart_now, self.chart_avg, self.chart_peak):
                label.setText("—")

        rows = [
            [
                item.get("name"),
                "✓" if item.get("up") else "✕",
                item.get("speed_mbps") or "—",
                ", ".join(item.get("addresses") or []) or "—",
                fmt_bytes(item.get("bytes_sent")),
                fmt_bytes(item.get("bytes_recv")),
            ]
            for item in data.get("interfaces", [])
        ]
        fill_table(self.iface_table, rows)

        per_app = data.get("per_app", {})
        if per_app.get("supported"):
            self.per_app_label.setText("\n".join(f"{i.get('name')}: {i.get('down')}" for i in per_app.get("items", [])) or "—")
        else:
            self.per_app_label.setText(f"{na} — {t('network.per_app_unavailable', lang)}")

    def diagnose(self) -> None:
        if self._diag_busy:
            return
        self._diag_busy = True
        self.diag_btn.setEnabled(False)
        set_tone(self.diag_label, "…", "muted")
        run_async(self.router.network.diagnose, self._on_diag, self._on_diag_error, parent=self)

    def _on_diag_error(self, message: str) -> None:
        self._diag_busy = False
        self.diag_btn.setEnabled(True)
        set_tone(self.diag_label, f"✕ {error_text(message)}", "error")

    def _on_diag(self, data: dict) -> None:
        self._diag_busy = False
        self.diag_btn.setEnabled(True)
        lines = [f"{'✓' if check.get('ok') else '✕'} {check.get('name')}: {check.get('detail')}" for check in data.get("checks", [])]
        set_tone(self.diag_label, "\n".join(lines) or "—", "muted")

    def shutdown(self) -> None:
        self.timer.stop()
