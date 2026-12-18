"""RGB Studio service.

Backend: OpenRGB CLI (real device control when OpenRGB is installed and its SDK server runs).
ASUS Aura hardware is reported as detected when Aura software is installed; its lighting is
controlled through OpenRGB, which exposes Aura devices on supported boards.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .telemetry import ServiceError

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")


def _parse_color(value: str) -> str:
    match = HEX_RE.match(str(value or "").strip())
    if not match:
        raise ServiceError("invalid_color")
    return match.group(1).upper()


class RgbService:
    def __init__(self, config) -> None:
        self.config = config

    # ---------- backend discovery ----------
    def openrgb_path(self) -> str | None:
        candidates = []
        env = os.environ.get("OPENRGB_PATH")
        if env:
            candidates.append(env)
        configured = self.config.get_path("rgb.openrgb_path")
        if configured:
            candidates.append(configured)
        for item in candidates:
            if Path(item).is_file():
                return item
        return shutil.which("openrgb") or shutil.which("OpenRGB.exe")

    @staticmethod
    def asus_aura_detected() -> bool:
        if os.name != "nt":
            return False
        roots = [
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "ASUS" / "AuraService",
            Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "ASUS" / "Aura",
            Path(r"C:\Program Files\ASUS\Aura Creator"),
        ]
        if any(p.exists() for p in roots):
            return True
        try:
            proc = subprocess.run(
                ["sc.exe", "query", "LightingService"],
                capture_output=True,
                timeout=5,
                check=False,
                creationflags=CREATE_NO_WINDOW,
            )
            return proc.returncode == 0
        except Exception:
            return False

    def _run(self, args: list[str], timeout: float = 12.0) -> subprocess.CompletedProcess:
        path = self.openrgb_path()
        if not path:
            raise ServiceError("openrgb_not_found")
        try:
            return subprocess.run(
                [path] + args,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        except subprocess.TimeoutExpired:
            raise ServiceError("openrgb_timeout")
        except OSError:
            raise ServiceError("openrgb_start_failed")

    def _list(self) -> list[dict[str, Any]]:
        proc = self._run(["--list-devices"])
        if proc.returncode != 0:
            raise ServiceError("openrgb_sdk_unreachable")
        devices = []
        for line in (proc.stdout or "").splitlines():
            match = re.match(r"^\s{0,2}(\d+):\s+(.+?)\s*$", line)
            if not match:
                continue
            name = match.group(2).strip()
            if not name or name.endswith(":"):
                continue
            devices.append({"id": f"openrgb:{match.group(1)}", "index": int(match.group(1)), "name": name, "backend": "openrgb"})
        return devices

    def devices(self) -> dict[str, Any]:
        profile = self.config.get_path("rgb.profile", {}) or {}
        aura = self.asus_aura_detected()
        path = self.openrgb_path()
        base = {
            "backend": {"openrgb_path": path, "asar_aura_detected": aura, "openrgb_available": bool(path)},
            "profile": profile,
            "effects": ["static", "breathing", "rainbow", "color_cycle", "flashing"],
        }
        if not path:
            base.update({"available": False, "reason": "openrgb_not_found", "devices": []})
            return base
        try:
            base.update({"available": True, "devices": self._list()})
        except ServiceError as exc:
            base.update({"available": False, "reason": exc.code, "devices": []})
        return base

    def _device_index(self, payload: dict[str, Any]) -> str:
        device_id = str(payload.get("device_id") or "")
        if device_id.startswith("openrgb:"):
            index = device_id.split(":", 1)[1]
            if index.isdigit():
                return index
        if payload.get("device_index") is not None:
            try:
                return str(int(payload["device_index"]))
            except (TypeError, ValueError):
                pass
        raise ServiceError("device_required")

    def set_color(self, payload: dict[str, Any]) -> dict[str, Any]:
        index = self._device_index(payload)
        color = _parse_color(payload.get("color", ""))
        proc = self._run(["--device", index, "--color", color])
        if proc.returncode != 0:
            raise ServiceError("openrgb_apply_failed")
        profile = dict(self.config.get_path("rgb.profile", {}) or {})
        profile["color"] = f"#{color}"
        self.config.set_path("rgb.profile", profile)
        return {"device": f"openrgb:{index}", "color": f"#{color}", "applied": True}

    def set_effect(self, payload: dict[str, Any]) -> dict[str, Any]:
        index = self._device_index(payload)
        effect = str(payload.get("effect") or "").strip()
        if not re.match(r"^[A-Za-z0-9 _\-]{1,40}$", effect):
            raise ServiceError("invalid_effect")
        proc = self._run(["--device", index, "--mode", effect])
        if proc.returncode != 0:
            raise ServiceError("openrgb_effect_failed")
        profile = dict(self.config.get_path("rgb.profile", {}) or {})
        profile["effect"] = effect
        for key in ("speed", "brightness"):
            if payload.get(key) is not None:
                try:
                    profile[key] = max(0, min(100, int(payload[key])))
                except (TypeError, ValueError):
                    raise ServiceError("invalid_value")
        profile["power"] = True
        self.config.set_path("rgb.profile", profile)
        return {
            "device": f"openrgb:{index}",
            "effect": effect,
            "applied": True,
            "note": "speed_and_brightness_stored_for_the_openrgb_profile",
        }

    def power(self, payload: dict[str, Any]) -> dict[str, Any]:
        on = payload.get("on")
        if not isinstance(on, bool):
            raise ServiceError("invalid_payload")
        profile = dict(self.config.get_path("rgb.profile", {}) or {})
        if on:
            devices = self._list() if not payload.get("device_id") else [{"index": int(self._device_index(payload))}]
            color = _parse_color(profile.get("color") or "#ff7a1a")
            for device in devices:
                proc = self._run(["--device", str(device["index"]), "--color", color])
                if proc.returncode != 0:
                    raise ServiceError("openrgb_apply_failed")
            profile["power"] = True
            self.config.set_path("rgb.profile", profile)
            return {"power": True, "devices": len(devices)}
        if payload.get("device_id"):
            index = self._device_index(payload)
            proc = self._run(["--device", index, "--color", "000000"])
            if proc.returncode != 0:
                raise ServiceError("openrgb_apply_failed")
            return {"power": False, "device": f"openrgb:{index}"}
        devices = self._list()
        for device in devices:
            self._run(["--device", str(device["index"]), "--color", "000000"])
        profile["power"] = False
        self.config.set_path("rgb.profile", profile)
        return {"power": False, "devices": len(devices)}
