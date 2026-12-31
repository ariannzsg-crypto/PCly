"""Desktop dashboard: live real telemetry of this computer."""
from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout

from ...core.i18n import t
from ..widgets import (
    MetricCard,
    ScrollPage,
    Sparkline,
    card,
    make_badge,
    make_label,
    set_badge_variant,
)
from ..workers import run_async
from .common import as_number, fmt_num, fmt_uptime

USAGE_METRICS = [
    ("cpu_usage", "dash.cpu_usage", "%", "hardware", 0, True),
    ("gpu_usage", "dash.gpu_usage", "%", "gpu", 0, True),
    ("ram_usage", "dash.ram_usage", "%", "ram", 0, True),
    ("disk_usage", "dash.disk_usage", "%", "disk", 0, True),
]

SENSOR_METRICS = [
    ("cpu_temp", "dash.cpu_temp", "°C", "temp", 1, False),
    ("gpu_temp", "dash.gpu_temp", "°C", "temp", 1, False),
    ("cpu_clock", "dash.cpu_clock", "MHz", "clock", 0, False),
    ("gpu_clock", "dash.gpu_clock", "MHz", "clock", 0, False),
    ("fan_rpm", "dash.fan", "RPM", "fan", 0, False),
    ("power", "dash.power", "W", "power", 1, False),
]

SYSTEM_METRICS = [
    ("network", "dash.network", "Kbit/s", "network", 0, False),
    ("ping_ms", "dash.ping", "ms", "ping", 1, False),
    ("fps", "dash.fps", "FPS", "fps", 0, False),
    ("uptime_s", "dash.uptime", "", "clock", 0, False),
    ("recording", "dash.recording", "", "recording", 0, False),
    ("connection", "dash.connection", "", "connection", 0, False),
]

METRICS = USAGE_METRICS + SENSOR_METRICS + SYSTEM_METRICS


class DashboardPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.lang = main.lang
        self._busy = False
        self._cpu_history: list[float | None] = []
        self._ram_history: list[float | None] = []

        header = self.page_title(t("dash.title", self.lang), t("dash.subtitle", self.lang))
        self.device_badge = make_badge("", "muted")
        self.conn_badge = make_badge("", "muted")
        self.rec_badge = make_badge("", "muted")
        for badge in (self.device_badge, self.conn_badge, self.rec_badge):
            header.add_action(badge)

        theme = getattr(main, "_theme", None)
        self.cards: dict[str, MetricCard] = {}

        self.body.addWidget(make_label(t("dash.section_usage", self.lang).upper(), "SectionLabel"))
        usage_grid = QGridLayout()
        usage_grid.setHorizontalSpacing(12)
        usage_grid.setVerticalSpacing(12)
        for index, (key, title_key, unit, icon, _digits, _progress) in enumerate(USAGE_METRICS):
            metric = MetricCard(t(title_key, self.lang), unit, icon, theme=theme)
            usage_grid.addWidget(metric, index // 4, index % 4)
            self.cards[key] = metric
        for column in range(4):
            usage_grid.setColumnStretch(column, 1)
        self.add_layout(usage_grid)

        self.body.addWidget(make_label(t("dash.section_sensors", self.lang).upper(), "SectionLabel"))
        sensor_grid = QGridLayout()
        sensor_grid.setHorizontalSpacing(12)
        sensor_grid.setVerticalSpacing(12)
        for index, (key, title_key, unit, icon, _digits, _progress) in enumerate(SENSOR_METRICS):
            metric = MetricCard(t(title_key, self.lang), unit, icon, theme=theme)
            sensor_grid.addWidget(metric, index // 3, index % 3)
            self.cards[key] = metric
        for column in range(3):
            sensor_grid.setColumnStretch(column, 1)
        self.add_layout(sensor_grid)

        self.body.addWidget(make_label(t("dash.section_system", self.lang).upper(), "SectionLabel"))
        system_grid = QGridLayout()
        system_grid.setHorizontalSpacing(12)
        system_grid.setVerticalSpacing(12)
        for index, (key, title_key, unit, icon, _digits, _progress) in enumerate(SYSTEM_METRICS):
            metric = MetricCard(t(title_key, self.lang), unit, icon, theme=theme)
            system_grid.addWidget(metric, index // 3, index % 3)
            self.cards[key] = metric
        for column in range(3):
            system_grid.setColumnStretch(column, 1)
        self.add_layout(system_grid)

        colors = ((theme or {}).get("colors") or {})
        primary = colors.get("primary", "#ff7a1a")
        accent = colors.get("accent", "#ffb347")
        self.chart_card, chart_layout = card(t("dash.activity", self.lang), t("dash.activity_subtitle", self.lang))
        charts = QHBoxLayout()
        charts.setSpacing(18)
        self.cpu_spark = Sparkline(primary, 78)
        self.ram_spark = Sparkline(accent, 78)
        self.cpu_dot = self._legend_dot(primary)
        self.ram_dot = self._legend_dot(accent)
        for label_text, dot, spark in (("CPU %", self.cpu_dot, self.cpu_spark), ("RAM %", self.ram_dot, self.ram_spark)):
            column = QVBoxLayout()
            column.setSpacing(4)
            legend = QHBoxLayout()
            legend.setSpacing(6)
            legend.addWidget(dot)
            legend.addWidget(make_label(label_text, "MetricTitle"))
            legend.addStretch(1)
            column.addLayout(legend)
            column.addWidget(spark)
            charts.addLayout(column, 1)
        chart_layout.addLayout(charts)
        self.add(self.chart_card)
        self.finish()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)
        self.refresh()

    @staticmethod
    def _legend_dot(color: str) -> QLabel:
        dot = QLabel()
        dot.setFixedSize(9, 9)
        dot.setStyleSheet(f"background: {color}; border-radius: 4px;")
        return dot

    def on_show(self) -> None:
        self.refresh()

    def on_theme(self, theme: dict) -> None:
        colors = (theme or {}).get("colors") or {}
        primary = colors.get("primary", "#ff7a1a")
        accent = colors.get("accent", "#ffb347")
        self.cpu_spark.set_color(primary)
        self.ram_spark.set_color(accent)
        self.cpu_dot.setStyleSheet(f"background: {primary}; border-radius: 4px;")
        self.ram_dot.setStyleSheet(f"background: {accent}; border-radius: 4px;")
        for metric in self.cards.values():
            metric.set_theme(theme)

    def refresh(self) -> None:
        if self._busy or not self.isVisible():
            return
        self._busy = True
        run_async(self.router.telemetry, self._on_data, self._on_error, parent=self)

    def _on_error(self, message: str) -> None:
        self._busy = False
        set_badge_variant(self.conn_badge, "danger")
        self.conn_badge.setText(f"{t('common.offline', self.lang)} · {message[:40]}")

    def _on_data(self, snap: dict) -> None:
        self._busy = False
        lang = self.lang
        na = t("common.unavailable", lang)
        cards = self.cards

        linked = bool(self.router.config.get_path("device_token"))
        connected = bool(getattr(self.main.agent, "connected", False))
        device_name = str(self.router.config.get_path("device_name") or "PCly")
        self.device_badge.setText(device_name)
        if not linked:
            self.conn_badge.setText(t("common.not_linked", lang))
            set_badge_variant(self.conn_badge, "muted")
        elif connected:
            self.conn_badge.setText(f"{t('common.linked', lang)} · {t('common.online', lang)}")
            set_badge_variant(self.conn_badge, "success")
        else:
            self.conn_badge.setText(f"{t('common.linked', lang)} · {t('common.offline', lang)}")
            set_badge_variant(self.conn_badge, "warning")
        recording = bool(snap.get("recording"))
        self.rec_badge.setText(t("dash.recording_on" if recording else "dash.recording_off", lang))
        set_badge_variant(self.rec_badge, "danger" if recording else "muted")

        for key, _title_key, _unit, _icon, digits, show_progress in METRICS:
            if key in {"power", "network", "uptime_s", "recording", "connection"}:
                continue
            number = as_number(snap.get(key))
            cards[key].set_value(
                fmt_num(number, digits),
                progress=number if show_progress else None,
                unavailable_text=na,
            )

        cpu_power = as_number(snap.get("cpu_power"))
        gpu_power = as_number(snap.get("gpu_power"))
        if cpu_power is not None or gpu_power is not None:
            total = (cpu_power or 0.0) + (gpu_power or 0.0)
            sub = f"CPU {fmt_num(cpu_power, 1) or '—'} W · GPU {fmt_num(gpu_power, 1) or '—'} W"
            cards["power"].set_value(fmt_num(total, 1), None, sub, unavailable_text=na)
        else:
            cards["power"].set_value(None, unavailable_text=na)

        down = as_number(snap.get("net_down"))
        up = as_number(snap.get("net_up"))
        cards["network"].set_value(
            fmt_num(down, 0),
            None,
            f"↑ {fmt_num(up, 0)} Kbit/s" if up is not None else "",
            unavailable_text=na,
        )
        ping = as_number(snap.get("ping_ms"))
        cards["ping_ms"].set_value(fmt_num(ping, 1), None, unavailable_text=na)
        cards["fps"].set_value(fmt_num(as_number(snap.get("fps")), 0), None, unavailable_text=na)
        cards["uptime_s"].set_value(fmt_uptime(snap.get("uptime_s")), None, unavailable_text=na)
        cards["recording"].set_value(t("dash.recording_on" if recording else "dash.recording_off", lang))
        if not linked:
            cards["connection"].set_value(t("common.not_linked", lang))
        else:
            cards["connection"].set_value(t("common.online" if connected else "common.offline", lang))

        self._cpu_history.append(as_number(snap.get("cpu_usage")))
        self._ram_history.append(as_number(snap.get("ram_usage")))
        self._cpu_history = self._cpu_history[-90:]
        self._ram_history = self._ram_history[-90:]
        self.cpu_spark.set_values(self._cpu_history)
        self.ram_spark.set_values(self._ram_history)

    def shutdown(self) -> None:
        self.timer.stop()
