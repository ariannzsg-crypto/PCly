"""Persistent desktop configuration (device credentials, theme, recording settings)."""
from __future__ import annotations

import copy
import hashlib
import json
import logging
import os
import platform
import threading
import uuid
from pathlib import Path
from typing import Any

APP_NAME = "PCly"
APP_VERSION = "1.2.0"

MACHINE_CODE_FILE = "machine_code.txt"

CONFIG_VERSION = 2
DEFAULT_SERVER_URL = "https://pcly-core.vercel.app"
DEFAULT_RELAY_URL = "wss://pcly-core.vercel.app"
LEGACY_DEFAULT_SERVER_URL = "http://127.0.0.1:8000"
LEGACY_DEFAULT_RELAY_URL = "ws://127.0.0.1:8000"

log = logging.getLogger("pcly.config")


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


def _base_config() -> dict[str, Any]:
    return {
        "config_version": CONFIG_VERSION,
        "server_url": DEFAULT_SERVER_URL,
        "relay_url": DEFAULT_RELAY_URL,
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


def _apply_env_overrides(data: dict[str, Any]) -> None:
    server_url = os.environ.get("PCLY_SERVER_URL", "").strip()
    if server_url:
        data["server_url"] = server_url
    relay_url = os.environ.get("PCLY_RELAY_URL", "").strip()
    if relay_url:
        data["relay_url"] = relay_url


def default_config() -> dict[str, Any]:
    data = _base_config()
    _apply_env_overrides(data)
    return data


def migrate_config(stored: dict[str, Any]) -> bool:
    """Migrate pre-1.2 configs that still store the old localhost defaults.

    Only values equal to the old defaults are replaced, so custom server and
    relay URLs survive the upgrade. Returns True when the stored mapping was
    changed and should be written back to disk.
    """
    try:
        version = int(stored.get("config_version", 0))
    except (TypeError, ValueError):
        version = 0
    if version >= CONFIG_VERSION:
        return False
    if stored.get("server_url") == LEGACY_DEFAULT_SERVER_URL:
        stored["server_url"] = DEFAULT_SERVER_URL
    if stored.get("relay_url") == LEGACY_DEFAULT_RELAY_URL:
        stored["relay_url"] = DEFAULT_RELAY_URL
    stored["config_version"] = CONFIG_VERSION
    return True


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
            self._data = _base_config()
            if self.path.exists():
                try:
                    stored = json.loads(self.path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    stored = None
                if isinstance(stored, dict):
                    migrated = migrate_config(stored)
                    self._data = _deep_merge(_base_config(), stored)
                    if migrated:
                        try:
                            self.save()
                        except OSError:
                            log.warning("failed to persist migrated config at %s", self.path)
            _apply_env_overrides(self._data)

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
