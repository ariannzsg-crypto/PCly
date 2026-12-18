"""Windows power operations, scheduled shutdown and startup app management."""
from __future__ import annotations

import os
import subprocess
import sys
from typing import Any

from shared.protocol import POWER_ACTIONS
from .telemetry import ServiceError

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_KEY_WOW = r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"
DISABLED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run-pcly-disabled"
DISABLED_KEY_WOW = r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run-pcly-disabled"
MACHINE_RUN_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
MACHINE_RUN_KEY_WOW = r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"


class WindowsManager:
    def __init__(self, config, notify=None) -> None:
        self.config = config
        self.notify = notify or (lambda *args: None)
        self._disabled_cache: list[dict[str, Any]] = []

    def _run(self, args: list[str], timeout: float = 15.0) -> subprocess.CompletedProcess:
        return subprocess.run(args, capture_output=True, timeout=timeout, check=False,
                              creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0)

    # ---------- power ----------
    def power(self, action: str, confirm: bool) -> dict[str, Any]:
        if confirm is not True:
            raise ServiceError("confirmation_required")
        if action not in POWER_ACTIONS:
            raise ServiceError("invalid_power_action")
        if os.name != "nt":
            raise ServiceError("windows_only")
        if action in {"shutdown", "restart"}:
            self.notify("system_shutdown", "warning", f"System {action}", f"The computer will {action} now.")
        if action == "shutdown":
            args = ["shutdown", "/s", "/t", "0"]
        elif action == "restart":
            args = ["shutdown", "/r", "/t", "0"]
        elif action == "hibernate":
            args = ["shutdown", "/h"]
        elif action == "sleep":
            args = ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"]
        else:  # lock
            args = ["rundll32.exe", "user32.dll,LockWorkStation"]
        try:
            proc = self._run(args)
        except Exception:
            raise ServiceError("power_command_failed")
        if proc.returncode not in (0,):
            raise ServiceError(f"windows_error_{proc.returncode}")
        return {"action": action, "returncode": proc.returncode}

    def schedule(self, minutes: int | float, action: str = "shutdown") -> dict[str, Any]:
        if os.name != "nt":
            raise ServiceError("windows_only")
        if action not in {"shutdown", "restart"}:
            raise ServiceError("invalid_power_action")
        try:
            minutes = float(minutes)
        except (TypeError, ValueError):
            raise ServiceError("invalid_minutes")
        if not (1 <= minutes <= 60 * 24 * 7):
            raise ServiceError("invalid_minutes")
        seconds = int(minutes * 60)
        args = ["shutdown", "/s" if action == "shutdown" else "/r", "/t", str(seconds)]
        try:
            proc = self._run(args)
        except Exception:
            raise ServiceError("schedule_failed")
        if proc.returncode != 0:
            raise ServiceError(f"windows_error_{proc.returncode}")
        return {"action": action, "scheduled_in_seconds": seconds}

    def cancel_schedule(self) -> dict[str, Any]:
        if os.name != "nt":
            raise ServiceError("windows_only")
        try:
            proc = self._run(["shutdown", "/a"])
        except Exception:
            raise ServiceError("cancel_failed")
        if proc.returncode != 0:
            raise ServiceError("no_scheduled_shutdown")
        return {"cancelled": True}

    # ---------- startup apps ----------
    def _enumerate_run(self, hive, key_path: str, scope: str, controllable: bool, enabled: bool) -> list[dict[str, Any]]:
        import winreg  # type: ignore

        entries: list[dict[str, Any]] = []
        try:
            with winreg.OpenKey(hive, key_path) as key:
                index = 0
                while True:
                    try:
                        name, value, _ = winreg.EnumValue(key, index)
                    except OSError:
                        break
                    index += 1
                    entries.append(
                        {
                            "name": name,
                            "command": str(value),
                            "scope": scope,
                            "enabled": enabled,
                            "controllable": controllable,
                        }
                    )
        except OSError:
            pass
        return entries

    def startup_list(self) -> dict[str, Any]:
        if os.name != "nt":
            return {"items": [], "supported": False}
        import winreg  # type: ignore

        items = []
        items += self._enumerate_run(winreg.HKEY_CURRENT_USER, RUN_KEY, "hkcu", True, True)
        items += self._enumerate_run(winreg.HKEY_CURRENT_USER, RUN_KEY_WOW, "hkcu", True, True)
        items += self._enumerate_run(winreg.HKEY_CURRENT_USER, DISABLED_KEY, "hkcu", True, False)
        items += self._enumerate_run(winreg.HKEY_CURRENT_USER, DISABLED_KEY_WOW, "hkcu", True, False)
        items += self._enumerate_run(winreg.HKEY_LOCAL_MACHINE, MACHINE_RUN_KEY, "hklm", False, True)
        items += self._enumerate_run(winreg.HKEY_LOCAL_MACHINE, MACHINE_RUN_KEY_WOW, "hklm", False, True)
        items.sort(key=lambda item: (item["scope"], item["name"].lower()))
        return {"items": items, "supported": True}

    def startup_set(self, payload: dict[str, Any]) -> dict[str, Any]:
        if os.name != "nt":
            raise ServiceError("windows_only")
        name = str(payload.get("name") or "").strip()
        enabled = payload.get("enabled")
        scope = str(payload.get("scope") or "hkcu")
        if not name or not isinstance(enabled, bool):
            raise ServiceError("invalid_payload")
        if scope != "hkcu":
            raise ServiceError("requires_admin")
        import winreg  # type: ignore

        current = self.startup_list()["items"]
        match = next((item for item in current if item["name"] == name and item["scope"] == "hkcu"), None)
        if match is None:
            raise ServiceError("startup_item_not_found")
        if match["enabled"] == enabled:
            return {"name": name, "enabled": enabled, "changed": False}
        source_key, target_key = (RUN_KEY, DISABLED_KEY)
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, source_key if match["enabled"] else target_key) as key:
                value, value_type = winreg.QueryValueEx(key, name)
        except OSError:
            # Try the WOW64 key family.
            source_key, target_key = (RUN_KEY_WOW, DISABLED_KEY_WOW)
            try:
                hive_path = source_key if match["enabled"] else target_key
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, hive_path) as key:
                    value, value_type = winreg.QueryValueEx(key, name)
            except OSError:
                raise ServiceError("startup_item_not_found")
        try:
            dest = target_key if match["enabled"] else source_key
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, dest) as key:
                winreg.SetValueEx(key, name, 0, value_type, value)
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, source_key if match["enabled"] else target_key, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, name)
        except OSError:
            raise ServiceError("startup_update_failed")
        return {"name": name, "enabled": enabled, "changed": True}
