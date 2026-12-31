"""Hardware Monitor page: live telemetry chart, device cards and sensor table."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QSizePolicy, QTableWidgetItem

from ...core.i18n import t
from ..visuals import Sparkline
from ..widgets import (
    MetricCard,
    ScrollPage,
    SegmentedControl,
    card,
    card_with_actions,
    empty_state,
    make_badge,
    make_button,
    make_label,
    make_table,
    set_badge_variant,
    set_tone,
    stat_block,
    theme_colors,
    vbox,
)
from ..workers import run_async
from .common import as_number, fmt_num


def _with_unit(value, unit: str, digits: int, na: str) -> str:
    text = fmt_num(value, digits)
    return f"{text} {unit}" if text is not None else na

FILTERS = [
    ("all", "hardware.filter_all"),
    ("temp", "hardware.filter_temp"),
    ("usage", "hardware.filter_usage"),
    ("power", "hardware.filter_power"),
    ("clock", "hardware.filter_clock"),
    ("fan", "hardware.filter_fan"),
]


class HardwarePage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.lang = main.lang
        self._busy = False
        self._poll_busy = False
        self._sensors: list[dict] = []
        self._sensor_history: dict[str, list[float]] = {}
        self._history: list[float | None] = []
        self._range = 60
        favorites = self.router.config.get_path("hardware.favorites", []) or []
        self._favorites: set[str] = {str(item) for item in favorites if item}
        theme = getattr(main, "_theme", None)
        colors = theme_colors(theme)

        header = self.page_title(t("hardware.title", self.lang), t("hardware.subtitle", self.lang))
        self.source_badge = make_badge("", "muted")
        self.refresh_btn = make_button(t("common.refresh", self.lang), on_click=self.refresh, icon="refresh", icon_color=colors["text"])
        header.add_action(self.source_badge)
        header.add_action(self.refresh_btn)
        self.error_label = make_label("", "Muted", wrap=True)
        self.add(self.error_label)

        stats = QHBoxLayout()
        stats.setSpacing(12)
        self.stat_cpu_temp = MetricCard(t("dash.cpu_temp", self.lang), "°C", "temp", theme=theme)
        self.stat_gpu_temp = MetricCard(t("dash.gpu_temp", self.lang), "°C", "temp", theme=theme)
        self.stat_ram = MetricCard(t("dash.ram_usage", self.lang), "%", "ram", theme=theme, ring=True)
        self.stat_gpu_power = MetricCard(t("hardware.gpu_power", self.lang), "W", "power", theme=theme)
        for widget in (self.stat_cpu_temp, self.stat_gpu_temp, self.stat_ram, self.stat_gpu_power):
            stats.addWidget(widget)
        self.add_layout(stats)

        columns = QHBoxLayout()
        columns.setSpacing(12)

        self.range_tabs = SegmentedControl(
            [(t("hardware.range_1m", self.lang), 60), (t("hardware.range_5m", self.lang), 150)],
            current=60,
        )
        self.range_tabs.changed.connect(self._on_range)
        chart_card, chart_layout = card_with_actions(
            t("hardware.chart_title", self.lang), t("hardware.chart_subtitle", self.lang), [self.range_tabs]
        )
        self.spark = Sparkline(colors["success"], 190)
        chart_layout.addWidget(self.spark)
        chart_layout.addStretch(1)
        stats_row = QHBoxLayout()
        stats_row.setSpacing(22)
        self.chart_now = stat_block(stats_row, t("hardware.stat_current", self.lang))
        self.chart_avg = stat_block(stats_row, t("hardware.stat_average", self.lang))
        self.chart_min = stat_block(stats_row, t("hardware.stat_min", self.lang))
        self.chart_max = stat_block(stats_row, t("hardware.stat_max", self.lang))
        stats_row.addStretch(1)
        chart_layout.addLayout(stats_row)
        chart_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        columns.addLayout(vbox(chart_card, None), 3)

        self.cpu_card, cpu_layout = card("CPU", t("hardware.processor", self.lang))
        self.cpu_label = make_label("", wrap=True)
        cpu_layout.addWidget(self.cpu_label)
        self.gpu_card, gpu_layout = card("GPU", t("hardware.graphics", self.lang))
        self.gpu_label = make_label("", wrap=True)
        gpu_layout.addWidget(self.gpu_label)
        self.mem_card, mem_layout = card("RAM / SSD", t("hardware.memory_storage", self.lang))
        self.mem_label = make_label("", wrap=True)
        mem_layout.addWidget(self.mem_label)
        self.fans_card, fans_layout = card(t("hardware.fans", self.lang), t("hardware.cooling", self.lang))
        self.fans_label = make_label("", wrap=True)
        fans_layout.addWidget(self.fans_label)
        side_col = vbox(self.cpu_card, self.gpu_card, self.mem_card, self.fans_card, spacing=12)
        columns.addLayout(side_col, 2)
        self.add_layout(columns)

        self.sensors_card, sensors_layout = card_with_actions(t("hardware.sensors", self.lang), "")
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("hardware.search_placeholder", self.lang))
        self.search.setFixedWidth(220)
        self.search.textChanged.connect(self._rebuild_sensors)
        self.filter_tabs = SegmentedControl([(t(key, self.lang), value) for value, key in FILTERS], current="all")
        self.filter_tabs.changed.connect(lambda _data: self._rebuild_sensors())
        self.sensors_subtitle = make_label("", "CardSubtitle")
        sensors_layout.insertWidget(1, self.sensors_subtitle)
        filter_row = QHBoxLayout()
        filter_row.setSpacing(10)
        filter_row.addWidget(self.filter_tabs)
        filter_row.addStretch(1)
        filter_row.addWidget(self.search)
        sensors_layout.addLayout(filter_row)
        self.sensors_table = make_table(
            ["★", t("hardware.col_sensor", self.lang), t("hardware.col_current", self.lang),
             t("hardware.col_min", self.lang), t("hardware.col_avg", self.lang),
             t("hardware.col_max", self.lang), t("hardware.col_unit", self.lang),
             t("hardware.col_hardware", self.lang)]
        )
        self.sensors_table.setMinimumHeight(260)
        self.sensors_table.cellClicked.connect(self._on_sensor_clicked)
        sensors_layout.addWidget(self.sensors_table)
        self.sensors_empty = empty_state("hardware", t("hardware.no_sensors", self.lang), theme=theme)
        self.sensors_empty.setVisible(False)
        sensors_layout.addWidget(self.sensors_empty)
        self.add(self.sensors_card)
        self.finish()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        self.timer.start(2000)

    def on_show(self) -> None:
        self.refresh()
        self._poll()

    def on_theme(self, theme: dict) -> None:
        colors = theme_colors(theme)
        self.spark.set_color(colors["success"])
        for widget in (self.stat_cpu_temp, self.stat_gpu_temp, self.stat_ram, self.stat_gpu_power):
            widget.set_theme(theme)

    # ---------- hardware detail ----------
    def refresh(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.refresh_btn.setEnabled(False)
        self.error_label.setText("")
        run_async(self.router.hardware.detailed, self._on_data, self._on_error, parent=self)

    def _on_error(self, message: str) -> None:
        self._busy = False
        self.refresh_btn.setEnabled(True)
        set_tone(self.error_label, f"✕ {message}", "error")

    def _on_data(self, data: dict) -> None:
        self._busy = False
        self.refresh_btn.setEnabled(True)
        lang = self.lang
        na = t("common.unavailable", lang)
        sources = data.get("sources", {})
        lhm = bool(sources.get("librehardwaremonitor"))
        self.source_badge.setText(("LibreHardwareMonitor ✓" if lhm else "LibreHardwareMonitor ✕") + " · psutil ✓")
        set_badge_variant(self.source_badge, "success" if lhm else "muted")
        set_tone(self.error_label, f"{data.get('hostname', '')} · {data.get('os', '')}", "muted")

        cpu = data.get("cpu", {})
        cores = cpu.get("cores")
        threads = cpu.get("threads")
        self.cpu_label.setText("\n".join([
            f"{cpu.get('name') or na}",
            t("dash.cores_threads", lang).format(cores=cores if cores is not None else "—", threads=threads if threads is not None else "—"),
            f"{t('dash.cpu_usage', lang)}: {_with_unit(cpu.get('usage_pct'), '%', 0, na)}",
            f"{t('dash.cpu_temp', lang)}: {_with_unit(cpu.get('temp_c'), '°C', 1, na)}",
            f"{t('dash.cpu_clock', lang)}: {_with_unit(cpu.get('clock_mhz'), 'MHz', 0, na)}",
            f"{t('dash.power', lang)}: {_with_unit(cpu.get('power_w'), 'W', 1, na)}",
        ]))

        gpu = data.get("gpu", {})
        vram = gpu.get("vram_total_mb")
        vram_text = (
            f"{fmt_num(gpu.get('vram_used_mb'), 0) or '—'} / {fmt_num(vram, 0)} MB"
            if vram
            else f"{fmt_num(gpu.get('vram_used_mb'), 0) or '—'} MB"
        )
        self.gpu_label.setText("\n".join([
            f"{gpu.get('name') or na}",
            f"{t('dash.gpu_usage', lang)}: {_with_unit(gpu.get('usage_pct'), '%', 0, na)}",
            f"{t('dash.gpu_temp', lang)}: {_with_unit(gpu.get('temp_c'), '°C', 1, na)}",
            f"{t('dash.gpu_clock', lang)}: {_with_unit(gpu.get('clock_mhz'), 'MHz', 0, na)}",
            f"{t('gpu.vram', lang)}: {vram_text}",
            f"{t('dash.power', lang)}: {_with_unit(gpu.get('power_w'), 'W', 1, na)}",
        ]))

        ram = data.get("ram", {})
        metrics = data.get("metrics", {})
        disk_lines = [f"{t('dash.spec_ram', lang)}: {fmt_num(ram.get('used_gb'), 1) or '—'} / {fmt_num(ram.get('total_gb'), 1) or '—'} GB ({fmt_num(ram.get('usage_pct'), 0) or '—'} %)"]
        disk_lines.append(f"{t('dash.disk_usage', lang)}: {fmt_num(metrics.get('disk_usage'), 0) or na} % "
                          f"({fmt_num(metrics.get('disk_used'), 1) or '—'} / {fmt_num(metrics.get('disk_total'), 1) or '—'} GB)")
        disk_lines.append(f"{t('hardware.ssd_health', lang)}: {_with_unit(metrics.get('disk_health'), '%', 0, na)}")
        for disk in data.get("disks", []):
            disk_lines.append(
                f"{disk.get('device')} ({disk.get('fstype') or '—'}): {fmt_num(disk.get('usage_pct'), 0) or '—'} % · "
                f"{fmt_num(disk.get('used_gb'), 1) or '—'} / {fmt_num(disk.get('total_gb'), 1) or '—'} GB"
            )
        self.mem_label.setText("\n".join(disk_lines))

        fans = data.get("fans", [])
        if fans:
            self.fans_label.setText("\n".join(
                f"{fan['name']} ({fan['hardware']}): {fmt_num(fan.get('rpm'), 0) or na} RPM · "
                + (t("hardware.controllable", lang) if fan.get("controllable") else t("hardware.read_only", lang))
                for fan in fans
            ))
        else:
            self.fans_label.setText(f"{t('hardware.fan_speed', lang)}: {na}")

        self._sensors = [sensor for sensor in data.get("sensors", []) if isinstance(sensor, dict)]
        for sensor in self._sensors:
            name = str(sensor.get("name") or "")
            value = as_number(sensor.get("value"))
            if name and value is not None:
                samples = self._sensor_history.setdefault(name, [])
                samples.append(value)
                del samples[:-150]
        self._rebuild_sensors()

    # ---------- telemetry polling (chart + stat tiles) ----------
    def _poll(self) -> None:
        if not self.isVisible() or self._poll_busy:
            return
        self._poll_busy = True
        run_async(self.router.telemetry, self._on_telemetry, self._on_poll_error, parent=self)

    def _on_poll_error(self, _message: str) -> None:
        self._poll_busy = False

    def _on_telemetry(self, snap: dict) -> None:
        self._poll_busy = False
        lang = self.lang
        na = t("common.unavailable", lang)
        self.stat_cpu_temp.set_value(fmt_num(as_number(snap.get("cpu_temp")), 1), None, unavailable_text=na)
        self.stat_gpu_temp.set_value(fmt_num(as_number(snap.get("gpu_temp")), 1), None, unavailable_text=na)
        ram = as_number(snap.get("ram_usage"))
        self.stat_ram.set_value(fmt_num(ram, 0), progress=ram, unavailable_text=na)
        self.stat_gpu_power.set_value(fmt_num(as_number(snap.get("gpu_power")), 1), None, unavailable_text=na)
        self._history.append(as_number(snap.get("cpu_usage")))
        self._history = self._history[-150:]
        self._update_chart()

    def _on_range(self, data) -> None:
        self._range = int(data or 60)
        self._update_chart()

    def _update_chart(self) -> None:
        window = self._history[-self._range:]
        self.spark.set_values(window)
        valid = [value for value in window if value is not None]
        if valid:
            self.chart_now.setText(f"{fmt_num(valid[-1], 0)} %")
            self.chart_avg.setText(f"{fmt_num(sum(valid) / len(valid), 0)} %")
            self.chart_min.setText(f"{fmt_num(min(valid), 0)} %")
            self.chart_max.setText(f"{fmt_num(max(valid), 0)} %")
        else:
            for label in (self.chart_now, self.chart_avg, self.chart_min, self.chart_max):
                label.setText("—")

    # ---------- sensors table ----------
    @staticmethod
    def _category(sensor: dict) -> str:
        name = str(sensor.get("name") or "").lower()
        category = str(sensor.get("category") or "").lower()
        unit = str(sensor.get("unit") or "").lower()
        if "fan" in name or "fan" in category or unit in {"rpm"}:
            return "fan"
        if unit in {"°c", "c", "℃"} or "temp" in name or "temp" in category:
            return "temp"
        if unit in {"w", "v", "mv"} or "power" in name or "voltage" in name or "power" in category:
            return "power"
        if unit in {"mhz", "ghz"} or "clock" in name or "clock" in category:
            return "clock"
        if unit in {"%", "mb", "gb"} or "usage" in name or "load" in name or "memory" in name or "usage" in category:
            return "usage"
        return "other"

    def _rebuild_sensors(self) -> None:
        lang = self.lang
        colors = theme_colors(getattr(self.main, "_theme", None))
        category = self.filter_tabs.current_data() if hasattr(self, "filter_tabs") else "all"
        query = self.search.text().strip().lower() if hasattr(self, "search") else ""
        self.sensors_subtitle.setText(t("hardware.sensors_count", lang).format(count=len(self._sensors)))
        filtered: list[dict] = []
        for sensor in self._sensors:
            if category != "all" and self._category(sensor) != category:
                continue
            if query:
                haystack = f"{sensor.get('name', '')} {sensor.get('hardware', '')} {sensor.get('category', '')}".lower()
                if query not in haystack:
                    continue
            filtered.append(sensor)
        filtered.sort(key=lambda s: (str(s.get("name") or "") not in self._favorites, str(s.get("name") or "").lower()))
        self._displayed_sensors = filtered

        table = self.sensors_table
        table.setRowCount(len(filtered))
        star_color = QColor(colors["warning"])
        current_color = QColor(colors["success"])
        for row_index, sensor in enumerate(filtered):
            name = str(sensor.get("name") or "—")
            favorite = name in self._favorites
            value = as_number(sensor.get("value"))
            samples = self._sensor_history.get(name, [])
            if value is not None and value not in samples[-1:]:
                samples = samples + [value]
            if samples:
                low, high, avg = min(samples), max(samples), sum(samples) / len(samples)
            else:
                low = high = avg = None
            cells = [
                "★" if favorite else "☆",
                name,
                fmt_num(value, 2) if value is not None else "—",
                fmt_num(low, 2) if low is not None else "—",
                fmt_num(avg, 2) if avg is not None else "—",
                fmt_num(high, 2) if high is not None else "—",
                str(sensor.get("unit") or "—"),
                str(sensor.get("hardware") or "—"),
            ]
            for col, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                if col == 0:
                    item.setForeground(QBrush(star_color))
                    item.setTextAlignment(Qt.AlignCenter)
                if col == 2 and value is not None:
                    item.setForeground(QBrush(current_color))
                table.setItem(row_index, col, item)
        table.resizeColumnsToContents()
        table.setColumnWidth(0, 36)
        has_sensors = bool(self._sensors)
        table.setVisible(has_sensors)
        self.sensors_empty.setVisible(not has_sensors)
        if has_sensors and not filtered:
            table.setRowCount(1)
            item = QTableWidgetItem(t("hardware.no_matching", lang))
            table.setItem(0, 1, item)

    def _on_sensor_clicked(self, row: int, column: int) -> None:
        if column != 0:
            return
        displayed = getattr(self, "_displayed_sensors", [])
        if not (0 <= row < len(displayed)):
            return
        name = str(displayed[row].get("name") or "")
        if not name:
            return
        if name in self._favorites:
            self._favorites.discard(name)
        else:
            self._favorites.add(name)
        try:
            self.router.config.set_path("hardware.favorites", sorted(self._favorites))
        except OSError:
            pass
        self._rebuild_sensors()

    def shutdown(self) -> None:
        self.timer.stop()
