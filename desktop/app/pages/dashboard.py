"""Desktop dashboard: live real telemetry of this computer."""
from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QGridLayout

from ...core.i18n import t
from ..widgets import MetricCard, ScrollPage, Sparkline, card, hbox, make_label
from ..workers import run_async
from .common import as_number, fmt_num, fmt_uptime

METRICS = [
    ("cpu_usage", "dash.cpu_usage", "%", "◈", 0, True),
    ("gpu_usage", "dash.gpu_usage", "%", "◆", 0, True),
    ("ram_usage", "dash.ram_usage", "%", "▤", 0, True),
    ("disk_usage", "dash.disk_usage", "%", "▥", 0, True),
    ("cpu_temp", "dash.cpu_temp", "°C", "🌡", 1, False),
    ("gpu_temp", "dash.gpu_temp", "°C", "🌡", 1, False),
    ("cpu_clock", "dash.cpu_clock", "MHz", "⚡", 0, False),
    ("gpu_clock", "dash.gpu_clock", "MHz", "⚡", 0, False),
    ("fan_rpm", "dash.fan", "RPM", "✻", 0, False),
    ("power", "dash.power", "W", "ϟ", 1, False),
    ("network", "dash.network", "Kbit/s", "◎", 0, False),
    ("ping_ms", "dash.ping", "ms", "◎", 1, False),
    ("fps", "dash.fps", "FPS", "▶", 0, False),
    ("uptime_s", "dash.uptime", "", "◷", 0, False),
    ("recording", "dash.recording", "", "●", 0, False),
    ("connection", "dash.connection", "", "⇄", 0, False),
]


class DashboardPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.lang = main.lang
        self._busy = False
        self._cpu_history: list[float | None] = []
        self._ram_history: list[float | None] = []

        self.page_title(t("dash.title", self.lang), t("dash.subtitle", self.lang))

        self.conn_badge = make_label("", "Badge")
        self.rec_badge = make_label("", "BadgeSoon")
        self.device_label = make_label("", "Muted")
        self.add_layout(hbox(self.device_label, None, self.conn_badge, self.rec_badge))

        grid = QGridLayout()
        grid.setSpacing(12)
        self.cards: dict[str, MetricCard] = {}
        for index, (key, title_key, unit, icon, _digits, _progress) in enumerate(METRICS):
            metric = MetricCard(t(title_key, self.lang), unit, icon)
            grid.addWidget(metric, index // 4, index % 4)
            self.cards[key] = metric
        self.add_layout(grid)

        chart_card, chart_layout = card(t("dash.title", self.lang), "CPU / RAM %")
        self.cpu_spark = Sparkline("#ff7a1a", 80)
        self.ram_spark = Sparkline("#ffb347", 80)
        chart_layout.addWidget(make_label("CPU %", "Muted"))
        chart_layout.addWidget(self.cpu_spark)
        chart_layout.addWidget(make_label("RAM %", "Muted"))
        chart_layout.addWidget(self.ram_spark)
        self.add(chart_card)
        self.finish()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)
        self.refresh()

    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        if self._busy or not self.isVisible():
            return
        self._busy = True
        run_async(self.router.telemetry, self._on_data, self._on_error, parent=self)

    def _on_error(self, message: str) -> None:
        self._busy = False
        self.conn_badge.setText(f"{t('common.offline', self.lang)} · {message[:60]}")

    def _on_data(self, snap: dict) -> None:
        self._busy = False
        lang = self.lang
        na = t("common.unavailable", lang)
        cards = self.cards

        linked = bool(self.router.config.get_path("device_token"))
        connected = bool(getattr(self.main.agent, "connected", False))
        self.device_label.setText(str(self.router.config.get_path("device_name") or "PCly"))
        if not linked:
            self.conn_badge.setText(t("common.not_linked", lang))
        else:
            self.conn_badge.setText(f"{t('common.linked', lang)} · {t('common.online' if connected else 'common.offline', lang)}")
        self.rec_badge.setText(f"{t('dash.recording_on' if snap.get('recording') else 'dash.recording_off', lang)}")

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
        cards["recording"].set_value(t("dash.recording_on" if snap.get("recording") else "dash.recording_off", lang))
        cards["connection"].set_value(t("common.online" if connected else "common.offline", lang))

        self._cpu_history.append(as_number(snap.get("cpu_usage")))
        self._ram_history.append(as_number(snap.get("ram_usage")))
        self._cpu_history = self._cpu_history[-90:]
        self._ram_history = self._ram_history[-90:]
        self.cpu_spark.set_values(self._cpu_history)
        self.ram_spark.set_values(self._ram_history)

    def shutdown(self) -> None:
        self.timer.stop()
