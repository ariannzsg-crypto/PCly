"""Desktop dashboard: live real telemetry, activity chart, connection state and specs."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout

from ...core.i18n import t
from ..visuals import ConnectionDiagram, Sparkline
from ..widgets import (
    MetricCard,
    ScrollPage,
    card,
    make_badge,
    make_button,
    make_label,
    set_badge_variant,
    set_tone,
    theme_colors,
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
        self._specs_busy = False
        self._specs_loaded = False
        self._cpu_history: list[float | None] = []
        self._ram_history: list[float | None] = []

        header = self.page_title(t("dash.title", self.lang), t("dash.subtitle", self.lang))
        self.device_badge = make_badge("", "muted")
        self.conn_badge = make_badge("", "muted")
        self.rec_badge = make_badge("", "muted")
        for badge in (self.device_badge, self.conn_badge, self.rec_badge):
            header.add_action(badge)

        theme = getattr(main, "_theme", None)
        colors = theme_colors(theme)
        self.cards: dict[str, MetricCard] = {}

        self.body.addWidget(make_label(t("dash.section_usage", self.lang).upper(), "SectionLabel"))
        usage_grid = QGridLayout()
        usage_grid.setHorizontalSpacing(12)
        usage_grid.setVerticalSpacing(12)
        for index, (key, title_key, unit, icon, _digits, _progress) in enumerate(USAGE_METRICS):
            metric = MetricCard(t(title_key, self.lang), unit, icon, theme=theme, ring=True)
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

        columns = QHBoxLayout()
        columns.setSpacing(12)

        chart_card, chart_layout = card(t("dash.activity", self.lang), t("dash.activity_subtitle", self.lang))
        legend = QHBoxLayout()
        legend.setSpacing(6)
        self.cpu_dot = self._legend_dot(colors["primary"])
        self.ram_dot = self._legend_dot(colors["success"])
        legend.addWidget(self.cpu_dot)
        legend.addWidget(make_label("CPU %", "MetricTitle"))
        legend.addSpacing(12)
        legend.addWidget(self.ram_dot)
        legend.addWidget(make_label("RAM %", "MetricTitle"))
        legend.addStretch(1)
        chart_layout.addLayout(legend)
        self.cpu_spark = Sparkline(colors["primary"], 74)
        self.ram_spark = Sparkline(colors["success"], 74)
        chart_layout.addWidget(self.cpu_spark)
        chart_layout.addWidget(self.ram_spark)
        stats_row = QHBoxLayout()
        stats_row.setSpacing(18)
        self.stat_now = self._stat_block(stats_row, t("dash.activity_now", self.lang))
        self.stat_avg = self._stat_block(stats_row, t("dash.activity_avg", self.lang))
        self.stat_peak = self._stat_block(stats_row, t("dash.activity_peak", self.lang))
        stats_row.addStretch(1)
        chart_layout.addLayout(stats_row)
        columns.addWidget(chart_card, 3)

        conn_card, conn_layout = card(t("dash.connection_title", self.lang), t("dash.connection_subtitle", self.lang))
        self.diagram = ConnectionDiagram(160)
        self.diagram.set_theme(theme)
        self.diagram.set_labels(
            t("dash.server", self.lang),
            t("dash.telegram", self.lang),
            t("dash.connected", self.lang),
            t("dash.disconnected", self.lang),
        )
        conn_layout.addWidget(self.diagram)
        self.conn_device_label = make_label("—", "ValueLabel")
        self.conn_state_label = make_label("", "Muted")
        conn_layout.addWidget(self.conn_device_label)
        conn_layout.addWidget(self.conn_state_label)
        self.manage_btn = make_button(
            t("dash.manage_connection", self.lang), small=True,
            on_click=lambda: self.main.show_page("connection"),
            icon="connection", icon_color=colors["text"],
        )
        conn_layout.addLayout(self._row(self.manage_btn))
        columns.addWidget(conn_card, 2)
        self.add_layout(columns)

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

        self.body.addWidget(make_label(t("dash.specs", self.lang).upper(), "SectionLabel"))
        specs_card, specs_layout = card(t("dash.specs", self.lang), t("dash.specs_subtitle", self.lang))
        specs_grid = QGridLayout()
        specs_grid.setHorizontalSpacing(20)
        specs_grid.setVerticalSpacing(12)
        specs_grid.setColumnStretch(1, 1)
        specs_grid.setColumnStretch(3, 1)
        self.spec_labels: dict[str, tuple[QLabel, QLabel]] = {}
        spec_rows = [
            ("cpu", "dash.spec_cpu", "hardware"),
            ("gpu", "dash.spec_gpu", "gpu"),
            ("ram", "dash.spec_ram", "ram"),
            ("os", "dash.spec_os", "windows"),
        ]
        for index, (key, title_key, icon_name) in enumerate(spec_rows):
            row = index // 2
            col = (index % 2) * 2
            specs_grid.addWidget(make_label(t(title_key, self.lang), "KeyLabel"), row, col, alignment=Qt.AlignTop)
            value_col = QVBoxLayout()
            value_col.setSpacing(1)
            value = make_label("…", "ValueLabel", wrap=True)
            sub = make_label("", "MetricSub", wrap=True)
            value_col.addWidget(value)
            value_col.addWidget(sub)
            specs_grid.addLayout(value_col, row, col + 1)
            self.spec_labels[key] = (value, sub)
        specs_layout.addLayout(specs_grid)
        self.add(specs_card)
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

    @staticmethod
    def _stat_block(parent_layout: QHBoxLayout, title: str) -> QLabel:
        col = QVBoxLayout()
        col.setSpacing(1)
        col.addWidget(make_label(title, "MetricSub"))
        value = make_label("—", "ValueLabel")
        col.addWidget(value)
        parent_layout.addLayout(col)
        return value

    @staticmethod
    def _row(widget) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(widget)
        row.addStretch(1)
        return row

    def on_show(self) -> None:
        self.refresh()
        self._load_specs()

    def on_theme(self, theme: dict) -> None:
        colors = theme_colors(theme)
        self.cpu_spark.set_color(colors["primary"])
        self.ram_spark.set_color(colors["success"])
        self.cpu_dot.setStyleSheet(f"background: {colors['primary']}; border-radius: 4px;")
        self.ram_dot.setStyleSheet(f"background: {colors['success']}; border-radius: 4px;")
        self.diagram.set_theme(theme)
        for metric in self.cards.values():
            metric.set_theme(theme)

    def refresh(self) -> None:
        if self._busy or not self.isVisible():
            return
        self._busy = True
        run_async(self.router.telemetry, self._on_data, self._on_error, parent=self)

    def _load_specs(self) -> None:
        if self._specs_loaded or self._specs_busy:
            return
        self._specs_busy = True
        run_async(self.router.hardware.detailed, self._on_specs, self._on_specs_error, parent=self)

    def _on_specs_error(self, _message: str) -> None:
        self._specs_busy = False
        self._specs_loaded = True
        for value, sub in self.spec_labels.values():
            value.setText(t("common.unavailable", self.lang))
            sub.setText("")

    def _on_specs(self, data: dict) -> None:
        self._specs_busy = False
        self._specs_loaded = True
        lang = self.lang
        na = t("common.unavailable", lang)
        cpu = data.get("cpu", {}) or {}
        gpu = data.get("gpu", {}) or {}
        ram = data.get("ram", {}) or {}
        cores, threads = cpu.get("cores"), cpu.get("threads")
        cpu_name = cpu.get("name") or na
        cpu_sub = t("dash.cores_threads", lang).format(cores=cores if cores is not None else "—", threads=threads if threads is not None else "—")
        self.spec_labels["cpu"][0].setText(str(cpu_name))
        self.spec_labels["cpu"][1].setText(cpu_sub)
        gpu_name = gpu.get("name") or na
        vram = gpu.get("vram_total_mb")
        gpu_sub = f"{fmt_num(gpu.get('vram_used_mb'), 0) or '—'} / {fmt_num(vram, 0)} MB" if vram else ""
        self.spec_labels["gpu"][0].setText(str(gpu_name))
        self.spec_labels["gpu"][1].setText(gpu_sub)
        total_gb = as_number(ram.get("total_gb"))
        self.spec_labels["ram"][0].setText(f"{fmt_num(total_gb, 1) or '—'} GB" if total_gb is not None else na)
        self.spec_labels["ram"][1].setText(f"{fmt_num(ram.get('used_gb'), 1) or '—'} GB used")
        os_text = str(data.get("os") or na)
        self.spec_labels["os"][0].setText(os_text)
        self.spec_labels["os"][1].setText(str(data.get("hostname") or ""))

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

        self.diagram.set_state(linked, connected and linked)
        self.conn_device_label.setText(device_name)
        if not linked:
            set_tone(self.conn_state_label, t("common.not_linked", lang), "muted")
        elif connected:
            set_tone(self.conn_state_label, f"{t('common.linked', lang)} · {t('common.online', lang)}", "success")
        else:
            set_tone(self.conn_state_label, f"{t('common.linked', lang)} · {t('common.offline', lang)}", "warning")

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
        valid = [v for v in self._cpu_history if v is not None]
        if valid:
            self.stat_now.setText(f"{fmt_num(valid[-1], 0)} %")
            self.stat_avg.setText(f"{fmt_num(sum(valid) / len(valid), 0)} %")
            self.stat_peak.setText(f"{fmt_num(max(valid), 0)} %")
        else:
            for label in (self.stat_now, self.stat_avg, self.stat_peak):
                label.setText("—")

    def shutdown(self) -> None:
        self.timer.stop()
