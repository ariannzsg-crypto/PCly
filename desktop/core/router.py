"""Command router: maps relay actions to real desktop services."""
from __future__ import annotations

import platform
import time
import uuid
from collections import deque
from typing import Any, Callable

from shared.protocol import SENSITIVE_COMMANDS

from ..drivers.hardware import HardwareMonitor
from ..services.fans import FanService
from ..services.files import FileService
from ..services.gaming import GamingService
from ..services.monitor import MonitorService
from ..services.network import NetworkService
from ..services.recording import RecordingService
from ..services.rgb import RgbService
from ..services.telemetry import ServiceError
from ..services.windows_manager import WindowsManager
from .config import APP_VERSION, Config, machine_code


class CommandRouter:
    def __init__(self, config: Config) -> None:
        self.config = config
        self._notifier: Callable[[str, str, str, str], None] = lambda kind, severity, title, body: None
        self.notifications: deque[dict[str, Any]] = deque(maxlen=100)
        self.hardware = HardwareMonitor(config)
        self.recorder = RecordingService(config, notify=self.emit)
        self.gaming = GamingService(config)
        self.network = NetworkService(config, self.hardware)
        self.rgb = RgbService(config)
        self.fans = FanService(config, self.hardware)
        self.windows = WindowsManager(config, notify=self.emit)
        self.files = FileService(config, self.recorder, self.hardware)
        self.monitor = MonitorService(config, self, gaming=self.gaming)
        self._started = False

    # ---------- lifecycle ----------
    def start_monitoring(self) -> None:
        self._started = True
        self.monitor.start()

    def stop(self) -> None:
        self.monitor.stop()
        self.fans.stop()

    def now(self) -> float:
        return time.time()

    def set_notifier(self, fn: Callable[[str, str, str, str], None]) -> None:
        self._notifier = fn

    def emit(self, kind: str, severity: str, title: str, body: str) -> None:
        note = {
            "id": uuid.uuid4().hex,
            "kind": kind,
            "severity": severity,
            "title": title,
            "body": body,
            "created_at": time.time(),
            "read": False,
        }
        self.notifications.appendleft(note)
        try:
            self._notifier(kind, severity, title, body)
        except Exception:
            pass

    # ---------- telemetry ----------
    def telemetry(self) -> dict[str, Any]:
        snap = self.hardware.snapshot()
        snap["recording"] = self.recorder.is_recording
        fps, frame_time = self.gaming.current_fps()
        snap["fps"] = fps
        snap["frame_time_ms"] = frame_time
        return snap

    # ---------- dispatch ----------
    def handle(self, action: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        try:
            data = self._dispatch(action, payload)
        except ServiceError as exc:
            return {"ok": False, "error": exc.code}
        except Exception as exc:
            return {"ok": False, "error": f"internal_error: {type(exc).__name__}: {exc}"}
        return {"ok": True, "data": data}

    def _dispatch(self, action: str, payload: dict[str, Any]) -> Any:
        # --- core ---
        if action == "agent.ping":
            return {"pong": True, "time": time.time()}
        if action == "device.info":
            return {
                "name": self.config.get_path("device_name"),
                "machine_code": machine_code(),
                "version": APP_VERSION,
                "platform": platform.platform(),
                "linked": bool(self.config.get_path("device_token")),
                "device_id": self.config.get_path("device_id"),
            }
        if action == "system.metrics":
            return self.telemetry()
        if action == "hardware.snapshot":
            return self.hardware.detailed()
        if action == "notifications.list":
            return {"notifications": list(self.notifications)}

        # --- gaming ---
        if action == "gaming.list":
            return self.gaming.list_games()
        if action == "gaming.profile.save":
            return self.gaming.save_profile(payload)
        if action == "gaming.history":
            return self.gaming.history()

        # --- gpu tuning (UI only for now) ---
        if action == "gpu.status":
            detailed = self.hardware.detailed()
            return {
                "gpu": detailed["gpu"],
                "tuning": {
                    "enabled": False,
                    "status": "coming_soon",
                    "features": [
                        "GPU Overclock",
                        "Memory Clock",
                        "Voltage Control",
                        "Power Limit",
                        "Undervolt",
                        "Stability Test",
                        "Restore Default Settings",
                    ],
                    "notice": "No hardware setting changes without compatibility checks and explicit confirmation.",
                },
            }

        # --- fans ---
        if action == "fan.status":
            return self.fans.status()
        if action == "fan.set_mode":
            if payload.get("mode") not in {"silent", "balanced", "performance", "custom"}:
                raise ServiceError("invalid_mode")
            return self.fans.set_mode(payload)
        if action == "fan.set_profile":
            return self.fans.save_profile(payload)

        # --- rgb ---
        if action == "rgb.devices":
            return self.rgb.devices()
        if action == "rgb.set_color":
            return self.rgb.set_color(payload)
        if action == "rgb.set_effect":
            return self.rgb.set_effect(payload)
        if action == "rgb.power":
            return self.rgb.power(payload)

        # --- recording ---
        if action == "recording.capabilities":
            return self.recorder.capability()
        if action == "recording.start":
            return self.recorder.start(payload)
        if action == "recording.stop":
            return self.recorder.stop()
        if action == "recording.pause":
            return self.recorder.pause()
        if action == "recording.resume":
            return self.recorder.resume()
        if action == "recording.screenshot":
            return self.recorder.screenshot()
        if action == "recording.replay":
            return self.recorder.instant_replay()
        if action == "recording.list":
            return self.recorder.list_recordings()

        # --- network ---
        if action == "network.status":
            return self.network.status()
        if action == "network.diagnose":
            return self.network.diagnose()

        # --- windows ---
        if action == "windows.power":
            if payload.get("confirm") is not True:
                raise ServiceError("confirmation_required")
            return self.windows.power(str(payload.get("action") or ""), True)
        if action == "windows.schedule":
            return self.windows.schedule(payload.get("minutes"), str(payload.get("action") or "shutdown"))
        if action == "windows.cancel_schedule":
            return self.windows.cancel_schedule()
        if action == "windows.startup.list":
            return self.windows.startup_list()
        if action == "windows.startup.set":
            return self.windows.startup_set(payload)

        # --- files ---
        if action == "files.list":
            return self.files.list_files(payload)
        if action == "files.preview":
            return self.files.preview(payload)
        if action == "files.delete":
            return self.files.delete(payload)
        if action == "files.move":
            return self.files.move(payload)
        if action == "files.send_telegram":
            return self.files.send_telegram(payload)

        raise ServiceError("unknown_action")

    def is_sensitive(self, action: str) -> bool:
        return action in SENSITIVE_COMMANDS
