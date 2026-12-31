"""Persistent desktop configuration (device credentials, theme, recording settings)."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import platform
import threading
import uuid
from pathlib import Path
from typing import Any

APP_NAME = "PCly"
APP_VERSION = "1.0.0"

MACHINE_CODE_FILE = "machine_code.txt"


def config_dir() -> Path:
    override = os.environ.get("PCLY_CONFIG_DIR")
    base = Path(override) if override else None
    if base is None:
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) / "PCly" if appdata else Path.home() / ".pcly"
    base.mkdir(parents=True, exist_ok=True)
    return base


def machine_code() -> str:
    """Stable, non-secret identifier for this Windows installation."""
    path = config_dir() / MACHINE_CODE_FILE
    if path.exists():
        value = path.read_text(encoding="utf-8").strip()
        if value:
            return value
    seed = f"{uuid.getnode()}-{platform.node()}-{platform.machine()}-{uuid.uuid4()}"
    value = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:20]
    path.write_text(value, encoding="utf-8")
    return value


def default_recording_dir() -> str:
    videos = Path.home() / "Videos"
    base = videos if videos.exists() else Path.home()
    return str(base / "PCly")


def default_config() -> dict[str, Any]:
    return {
        "server_url": os.environ.get("PCLY_SERVER_URL", "http://127.0.0.1:8000"),
        "relay_url": os.environ.get("PCLY_RELAY_URL", "ws://127.0.0.1:8000"),
        "device_id": None,
        "device_token": None,
        "device_name": platform.node() or "Windows PC",
        "linked_at": None,
        "language": "en",
        "theme": {
            "theme_id": "midnight-glass",
            "primary": None,
            "accent": None,
            "opacity": 0.85,
            "blur": 18,
            "animations": True,
            "mode": "auto",
            "custom_themes": [],
        },
        "recording": {
            "resolution": "1080p",
            "fps": 60,
            "bitrate_kbps": 12000,
            "encoder": "auto",
            "record_system_audio": True,
            "record_microphone": False,
            "system_audio_device": "",
            "microphone_device": "",
            "output_dir": default_recording_dir(),
            "replay_seconds": 60,
        },
        "notifications": {
            "cpu_temp_threshold": 90,
            "gpu_temp_threshold": 85,
            "cooldown_seconds": 300,
            "daily_report": True,
        },
        "fan": {"mode": "balanced", "profiles": {}},
        "rgb": {
            "backend": "auto",
            "openrgb_path": "",
            "profile": {"color": "#7c5cff", "effect": "static", "speed": 50, "brightness": 100},
        },
        "game_profiles": {},
        "updates": {
            "auto_check": True,
            "dismissed_version": None,
            "last_checked": None,
        },
    }


def _deep_merge(base: dict, override: dict) -> dict:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


class Config:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (config_dir() / "config.json")
        self._lock = threading.RLock()
        self._data: dict[str, Any] = default_config()
        self.load()

    def load(self) -> None:
        with self._lock:
            if self.path.exists():
                try:
                    stored = json.loads(self.path.read_text(encoding="utf-8"))
                    if isinstance(stored, dict):
                        self._data = _deep_merge(default_config(), stored)
                except (OSError, ValueError):
                    self._data = default_config()

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)

    def get_path(self, dotted: str, default: Any = None) -> Any:
        with self._lock:
            node: Any = self._data
            for part in dotted.split("."):
                if not isinstance(node, dict) or part not in node:
                    return default
                node = node[part]
            return copy.deepcopy(node)

    def set_path(self, dotted: str, value: Any) -> None:
        with self._lock:
            parts = dotted.split(".")
            node = self._data
            for part in parts[:-1]:
                if not isinstance(node.get(part), dict):
                    node[part] = {}
                node = node[part]
            node[parts[-1]] = value
            self.save()

    def update(self, values: dict[str, Any]) -> None:
        with self._lock:
            self._data = _deep_merge(self._data, values)
            self.save()

    def as_dict(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._data)
