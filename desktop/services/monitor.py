"""Background monitor: threshold alerts, internet state and daily report."""
from __future__ import annotations

import threading
from datetime import date
from typing import Any

from .telemetry import ServiceError  # noqa: F401  (kept for type checking parity)


class MonitorService:
    def __init__(self, config, router, gaming=None) -> None:
        self.config = config
        self.router = router
        self.gaming = gaming
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_emit: dict[str, float] = {}
        self._net_fail_count = 0
        self._net_down = False
        self._last_report_date: str | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="pcly-monitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:
                pass
            self._stop.wait(2.0)

    def tick(self) -> None:
        router = self.router
        snap = router.telemetry()
        if self.gaming is not None:
            try:
                self.gaming.sample(snap)
            except Exception:
                pass
        cfg = self.config.get_path("notifications", {}) or {}
        cooldown = float(cfg.get("cooldown_seconds", 300) or 300)
        now = router.now()

        def emit_once(kind: str, severity: str, title: str, body: str) -> None:
            last = self._last_emit.get(kind, 0.0)
            if now - last >= cooldown:
                self._last_emit[kind] = now
                router.emit(kind, severity, title, body)

        cpu_threshold = float(cfg.get("cpu_temp_threshold", 90))
        gpu_threshold = float(cfg.get("gpu_temp_threshold", 85))
        cpu_temp = snap.get("cpu_temp")
        gpu_temp = snap.get("gpu_temp")
        if cpu_temp is not None and cpu_temp >= cpu_threshold:
            emit_once(
                "cpu_temp_high",
                "warning",
                "CPU temperature high",
                f"CPU temperature is {cpu_temp}°C (limit {cpu_threshold:.0f}°C).",
            )
        if gpu_temp is not None and gpu_temp >= gpu_threshold:
            emit_once(
                "gpu_temp_high",
                "warning",
                "GPU temperature high",
                f"GPU temperature is {gpu_temp}°C (limit {gpu_threshold:.0f}°C).",
            )

        # Internet state: 3 missing ping samples in a row count as an outage.
        if snap.get("ping_ms") is None:
            self._net_fail_count += 1
            if self._net_fail_count >= 3 and not self._net_down:
                self._net_down = True
                router.emit("internet_down", "critical", "Internet connection lost", "Ping checks are failing on this computer.")
        else:
            self._net_fail_count = 0
            if self._net_down:
                self._net_down = False
                router.emit("internet_up", "info", "Internet connection restored", "Ping checks are succeeding again.")

        today = date.today().isoformat()
        if self._last_report_date is None:
            self._last_report_date = today
        elif today != self._last_report_date:
            self._last_report_date = today
            if cfg.get("daily_report", True):
                router.emit("daily_report", "info", "Daily performance report", self._summary(snap))

    @staticmethod
    def _summary(snap: dict[str, Any]) -> str:
        parts = []
        uptime = snap.get("uptime_s")
        if uptime is not None:
            parts.append(f"Uptime: {float(uptime) / 3600:.1f} h")
        if snap.get("cpu_usage") is not None:
            parts.append(f"CPU: {snap['cpu_usage']}%")
        if snap.get("ram_usage") is not None:
            parts.append(f"RAM: {snap['ram_usage']}%")
        if snap.get("disk_usage") is not None:
            parts.append(f"SSD: {snap['disk_usage']}%")
        if snap.get("cpu_temp") is not None:
            parts.append(f"CPU temp: {snap['cpu_temp']}°C")
        if snap.get("gpu_temp") is not None:
            parts.append(f"GPU temp: {snap['gpu_temp']}°C")
        return " · ".join(parts) if parts else "No sensor data available on this computer."
