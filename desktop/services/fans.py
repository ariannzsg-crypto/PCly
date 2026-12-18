"""Fan Control service. Control is offered only for channels LibreHardwareMonitor can drive."""
from __future__ import annotations

import threading
import time
from typing import Any

from .telemetry import ServiceError

MODES = ["silent", "balanced", "performance", "custom"]
CURVES: dict[str, list[list[float]]] = {
    "silent": [[30, 25], [50, 35], [70, 55], [85, 80], [95, 100]],
    "balanced": [[30, 35], [50, 55], [70, 75], [85, 95], [95, 100]],
    "performance": [[30, 60], [50, 80], [70, 95], [85, 100], [95, 100]],
}


def interpolate(curve: list[list[float]], temperature: float) -> float:
    points = sorted((float(p[0]), float(p[1])) for p in curve)
    if not points:
        return 50.0
    if temperature <= points[0][0]:
        return max(0.0, min(100.0, points[0][1]))
    if temperature >= points[-1][0]:
        return max(0.0, min(100.0, points[-1][1]))
    for (t1, p1), (t2, p2) in zip(points, points[1:]):
        if t1 <= temperature <= t2:
            if t2 == t1:
                return p2
            ratio = (temperature - t1) / (t2 - t1)
            return max(0.0, min(100.0, p1 + ratio * (p2 - p1)))
    return 50.0


class FanService:
    def __init__(self, config, hardware) -> None:
        self.config = config
        self.hardware = hardware
        self._mode: str | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_percent: float | None = None
        self._last_error: str | None = None

    # ---------- status ----------
    def status(self) -> dict[str, Any]:
        fans = self.hardware.fans()
        controls = self.hardware.lhm.control_info()
        return {
            "fans": fans,
            "controllable": bool(controls),
            "control_channels": controls,
            "mode": self._mode,
            "modes": MODES,
            "profiles": self.config.get_path("fan.profiles", {}) or {},
            "curves": CURVES,
            "applied_percent": round(self._last_percent, 1) if self._last_percent is not None else None,
            "last_error": self._last_error,
            "lhm_available": self.hardware.lhm.available,
            "lhm_error": self.hardware.lhm.error,
        }

    # ---------- profiles ----------
    def save_profile(self, payload: dict[str, Any]) -> dict[str, Any]:
        name = str(payload.get("name") or "").strip()
        if not name or len(name) > 40:
            raise ServiceError("invalid_profile_name")
        curve = payload.get("curve")
        if not isinstance(curve, list) or not (2 <= len(curve) <= 12):
            raise ServiceError("invalid_curve")
        clean: list[list[float]] = []
        for point in curve:
            if not isinstance(point, (list, tuple)) or len(point) != 2:
                raise ServiceError("invalid_curve")
            try:
                temp, percent = float(point[0]), float(point[1])
            except (TypeError, ValueError):
                raise ServiceError("invalid_curve")
            if not (0 <= temp <= 115) or not (0 <= percent <= 100):
                raise ServiceError("invalid_curve")
            clean.append([round(temp, 1), round(percent, 1)])
        clean.sort(key=lambda p: p[0])
        profiles = dict(self.config.get_path("fan.profiles", {}) or {})
        profiles[name] = clean
        self.config.set_path("fan.profiles", profiles)
        return {"profiles": profiles, "saved": name}

    # ---------- control ----------
    def _curve_for(self, mode: str, profile_name: str | None) -> list[list[float]]:
        if mode == "custom":
            profiles = self.config.get_path("fan.profiles", {}) or {}
            name = profile_name or next(iter(profiles), None)
            if not name or name not in profiles:
                raise ServiceError("custom_profile_not_found")
            return profiles[name]
        return CURVES[mode]

    def _cpu_temp(self) -> float | None:
        return self.hardware.snapshot().get("cpu_temp")

    def _apply_loop(self, curve: list[list[float]]) -> None:
        while not self._stop.is_set():
            try:
                temp = self._cpu_temp()
                if temp is None:
                    self._last_error = "cpu_temp_unavailable"
                else:
                    percent = interpolate(curve, float(temp))
                    controls = self.hardware.lhm.control_info()
                    if not controls:
                        self._last_error = "fan_control_unavailable"
                        break
                    for control in controls:
                        for index in range(int(control["channels"])):
                            self.hardware.lhm.set_fan_percent(control["hardware"], index, percent)
                    self._last_percent = percent
                    self._last_error = None
            except Exception as exc:
                self._last_error = f"apply_failed: {type(exc).__name__}"
            self._stop.wait(3.0)

    def _restart_loop(self, curve: list[list[float]]) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=4)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._apply_loop, args=(curve,), name="pcly-fan", daemon=True)
        self._thread.start()

    def set_mode(self, payload: dict[str, Any]) -> dict[str, Any]:
        mode = str(payload.get("mode") or "")
        if mode not in MODES:
            raise ServiceError("invalid_mode")
        if not self.hardware.lhm.control_info():
            raise ServiceError("fan_control_unavailable")
        curve = self._curve_for(mode, payload.get("profile"))
        self._mode = mode
        self.config.set_path("fan.mode", mode)
        self._restart_loop(curve)
        result = self.status()
        result["applied_mode"] = mode
        return result

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=4)
        self._thread = None
        if self.hardware.lhm.control_info():
            self.hardware.lhm.reset_fans()
        self._mode = None
