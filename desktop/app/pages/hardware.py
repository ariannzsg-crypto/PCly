"""Hardware Monitor page: real sensor details from psutil and LibreHardwareMonitor."""
from __future__ import annotations

from ...core.i18n import t
from ..widgets import ScrollPage, card, fill_table, hbox, make_button, make_label, make_table
from ..workers import run_async
from .common import as_number, fmt_num


class HardwarePage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.lang = main.lang
        self._busy = False

        self.page_title(t("hardware.title", self.lang), t("hardware.subtitle", self.lang))
        self.source_badge = make_label("", "Badge")
        self.refresh_btn = make_button(t("common.refresh", self.lang), on_click=self.refresh)
        self.add_layout(hbox(self.source_badge, None, self.refresh_btn))
        self.error_label = make_label("", "Muted")
        self.add(self.error_label)

        self.cpu_card, cpu_layout = card(t("hardware.devices", self.lang), "CPU")
        self.cpu_label = make_label("", wrap=True)
        cpu_layout.addWidget(self.cpu_label)
        self.add(self.cpu_card)

        self.gpu_card, gpu_layout = card("", "GPU")
        self.gpu_label = make_label("", wrap=True)
        gpu_layout.addWidget(self.gpu_label)
        self.add(self.gpu_card)

        self.mem_card, mem_layout = card("", "RAM / SSD")
        self.mem_label = make_label("", wrap=True)
        mem_layout.addWidget(self.mem_label)
        self.add(self.mem_card)

        self.fans_card, fans_layout = card(t("hardware.sensors", self.lang), t("hardware.sensors", self.lang))
        self.fans_label = make_label("", wrap=True)
        fans_layout.addWidget(self.fans_label)
        self.add(self.fans_card)

        sensors_card, sensors_layout = card(t("hardware.sensors", self.lang))
        self.sensors_table = make_table(["Sensor", "Type", "Value", "Unit", "Hardware"])
        self.sensors_table.setMinimumHeight(260)
        sensors_layout.addWidget(self.sensors_table)
        self.add(sensors_card)
        self.finish()

    def on_show(self) -> None:
        self.refresh()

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
        self.error_label.setText(message)

    def _on_data(self, data: dict) -> None:
        self._busy = False
        self.refresh_btn.setEnabled(True)
        lang = self.lang
        na = t("common.unavailable", lang)
        sources = data.get("sources", {})
        lhm = bool(sources.get("librehardwaremonitor"))
        self.source_badge.setText(("LibreHardwareMonitor ✓" if lhm else "LibreHardwareMonitor ✕") + " · psutil ✓")
        if lhm:
            self.error_label.setText(data.get("hostname", "") + " · " + data.get("os", ""))
        else:
            self.error_label.setText(f"{data.get('hostname', '')} · {sources.get('lhm_error') or 'lhm_not_installed'} — {t('hardware.subtitle', lang)}")

        cpu = data.get("cpu", {})
        cores = cpu.get("cores")
        threads = cpu.get("threads")
        self.cpu_label.setText("\n".join([
            f"{cpu.get('name') or na}",
            f"Cores / Threads: {cores if cores is not None else '—'} / {threads if threads is not None else '—'}",
            f"{t('dash.cpu_usage', lang)}: {fmt_num(cpu.get('usage_pct'), 0) or na} %",
            f"{t('dash.cpu_temp', lang)}: {fmt_num(cpu.get('temp_c'), 1) or na} °C",
            f"{t('dash.cpu_clock', lang)}: {fmt_num(cpu.get('clock_mhz'), 0) or na} MHz",
            f"{t('dash.power', lang)}: {fmt_num(cpu.get('power_w'), 1) or na} W",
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
            f"{t('dash.gpu_usage', lang)}: {fmt_num(gpu.get('usage_pct'), 0) or na} %",
            f"{t('dash.gpu_temp', lang)}: {fmt_num(gpu.get('temp_c'), 1) or na} °C",
            f"{t('dash.gpu_clock', lang)}: {fmt_num(gpu.get('clock_mhz'), 0) or na} MHz",
            f"VRAM: {vram_text}",
            f"{t('dash.power', lang)}: {fmt_num(gpu.get('power_w'), 1) or na} W",
        ]))

        ram = data.get("ram", {})
        metrics = data.get("metrics", {})
        disk_lines = [f"RAM: {fmt_num(ram.get('used_gb'), 1) or '—'} / {fmt_num(ram.get('total_gb'), 1) or '—'} GB ({fmt_num(ram.get('usage_pct'), 0) or '—'} %)"]
        disk_lines.append(f"{t('dash.disk_usage', lang)}: {fmt_num(metrics.get('disk_usage'), 0) or na} % "
                          f"({fmt_num(metrics.get('disk_used'), 1) or '—'} / {fmt_num(metrics.get('disk_total'), 1) or '—'} GB)")
        disk_lines.append(f"SSD health: {fmt_num(metrics.get('disk_health'), 0) or na} %")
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
                + ("controllable" if fan.get("controllable") else "read-only")
                for fan in fans
            ))
        else:
            self.fans_label.setText(f"Fan speed: {na}")

        rows = [
            [sensor.get("name"), sensor.get("category"), fmt_num(sensor.get("value"), 2), sensor.get("unit"), sensor.get("hardware")]
            for sensor in data.get("sensors", [])
        ]
        fill_table(self.sensors_table, rows)
        if not rows:
            self.sensors_table.setRowCount(1)
