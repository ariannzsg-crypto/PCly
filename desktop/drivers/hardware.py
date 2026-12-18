"""Hardware monitoring driver.

Real sources only: psutil and, when installed, LibreHardwareMonitor on Windows.
Every unsupported sensor is returned as None and must be shown as "Unavailable".
"""
from __future__ import annotations

import os
import platform
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any

import psutil

CATEGORY_UNITS = {
    "Temperature": "°C",
    "Fan": "RPM",
    "Load": "%",
    "Clock": "MHz",
    "Frequency": "MHz",
    "Power": "W",
    "Voltage": "V",
    "Current": "A",
    "Level": "%",
    "Control": "%",
    "Factor": "",
    "Data": "",
    "SmallData": "",
    "Throughput": "B/s",
    "TimeSpan": "s",
    "Energy": "mWh",
    "Noise": "dBA",
    "Flow": "L/h",
}

GB = 1024 ** 3


def _reg_value(root, path: str, name: str) -> str | None:
    try:
        import winreg  # type: ignore

        with winreg.OpenKey(root, path) as key:
            value, _ = winreg.QueryValueEx(key, name)
            return str(value)
    except Exception:
        return None


def registry_cpu_name() -> str | None:
    if os.name != "nt":
        return None
    value = _reg_value(
        __import__("winreg").HKEY_LOCAL_MACHINE,
        r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
        "ProcessorNameString",
    )
    return value.strip() if value else None


def registry_gpu_names() -> list[str]:
    if os.name != "nt":
        return []
    try:
        import winreg  # type: ignore

        base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        names: list[str] = []
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as key:
            index = 0
            while True:
                try:
                    sub = winreg.EnumKey(key, index)
                except OSError:
                    break
                index += 1
                if not sub.isdigit():
                    continue
                desc = _reg_value(winreg.HKEY_LOCAL_MACHINE, base + "\\" + sub, "DriverDesc")
                if desc and desc not in names:
                    names.append(desc)
        return names
    except Exception:
        return []


class LhmBridge:
    """Optional LibreHardwareMonitor bridge using pythonnet."""

    def __init__(self, config=None) -> None:
        self._computer = None
        self.available = False
        self.error: str | None = None
        self._controls: dict[str, tuple[Any, int]] = {}
        self._dll = self._find_dll(config)
        self._load()

    @staticmethod
    def _find_dll(config) -> str | None:
        candidates = []
        env = os.environ.get("PCLY_LHM_DLL")
        if env:
            candidates.append(env)
        if config is not None:
            configured = config.get_path("lhm_dll")
            if configured:
                candidates.append(configured)
        candidates.append(str(Path(__file__).with_name("LibreHardwareMonitorLib.dll")))
        for item in candidates:
            path = Path(item).expanduser()
            if path.is_file():
                return str(path)
        return None

    def _load(self) -> None:
        if os.name != "nt":
            self.error = "windows_only"
            return
        if not self._dll:
            self.error = "librehardwaremonitor_not_installed"
            return
        try:
            import clr  # type: ignore  # noqa: F401  (provided by pythonnet)

            dll = Path(self._dll)
            if str(dll.parent) not in sys.path:
                sys.path.append(str(dll.parent))
            clr.AddReference(str(dll))
            from LibreHardwareMonitor.Hardware import Computer  # type: ignore

            computer = Computer()
            computer.IsCpuEnabled = True
            computer.IsGpuEnabled = True
            computer.IsMotherboardEnabled = True
            computer.IsControllerEnabled = True
            computer.IsMemoryEnabled = True
            computer.IsStorageEnabled = True
            computer.IsNetworkEnabled = False
            computer.Open()
            self._computer = computer
            self.available = True
            self.error = None
        except Exception as exc:
            self.error = f"lhm_load_failed: {type(exc).__name__}: {exc}"
            self._computer = None
            self.available = False

    def read(self) -> list[dict[str, Any]]:
        if not self.available or self._computer is None:
            return []
        sensors: list[dict[str, Any]] = []
        controls: dict[str, tuple[Any, int]] = {}
        try:
            self._visit(self._computer.Hardware, sensors, controls)
            self._controls = controls
        except Exception as exc:
            self.error = f"lhm_read_failed: {type(exc).__name__}: {exc}"
            return []
        return sensors

    def _visit(self, hardware_list, out: list[dict[str, Any]], controls: dict[str, tuple[Any, int]]) -> None:
        for hw in hardware_list:
            try:
                hw.Update()
            except Exception:
                pass
            try:
                hw_name = str(hw.Name)
                hw_type = str(hw.HardwareType)
            except Exception:
                continue
            fan_count = 0
            try:
                for sensor in hw.Sensors:
                    try:
                        category = str(sensor.SensorType)
                        name = str(sensor.Name)
                        value = sensor.Value
                        if category == "Fan":
                            fan_count += 1
                        pct = float(value) if value is not None else None
                        if pct is not None:
                            out.append(
                                {
                                    "hardware": hw_name,
                                    "hardware_type": hw_type,
                                    "category": category,
                                    "name": name,
                                    "value": round(pct, 3),
                                    "unit": CATEGORY_UNITS.get(category, ""),
                                }
                            )
                    except Exception:
                        continue
            except Exception:
                pass
            try:
                control = getattr(hw, "Control", None)
                if control is not None and fan_count > 0:
                    controls[hw_name] = (hw, fan_count)
            except Exception:
                pass
            try:
                sub = hw.SubHardware
                if sub is not None and len(sub) > 0:
                    self._visit(sub, out, controls)
            except Exception:
                pass

    def control_info(self) -> list[dict[str, Any]]:
        return [{"hardware": name, "channels": info[1]} for name, info in self._controls.items()]

    def set_fan_percent(self, hardware_name: str, index: int, percent: float) -> bool:
        entry = self._controls.get(hardware_name)
        if entry is None:
            return False
        hw, count = entry
        if index < 0 or index >= count:
            return False
        hw.Control.SetSoftware(index, float(max(0.0, min(100.0, percent))))
        return True

    def reset_fans(self) -> None:
        for hw, _count in list(self._controls.values()):
            try:
                hw.Control.SetDefault()
            except Exception:
                pass


def _matching(
    sensors: list[dict[str, Any]], hw_prefixes: tuple[str, ...], category: str, keywords: tuple[str, ...] = ()
) -> list[dict[str, Any]]:
    result = []
    for s in sensors:
        if not any(str(s["hardware_type"]).startswith(p) for p in hw_prefixes):
            continue
        if s["category"] != category:
            continue
        if keywords and not any(k in str(s["name"]).lower() for k in keywords):
            continue
        if s["value"] is None:
            continue
        result.append(s)
    return result


def _first_value(sensors, prefixes, category, keywords=()):
    rows = _matching(sensors, prefixes, category, keywords)
    return rows[0]["value"] if rows else None


class HardwareMonitor:
    def __init__(self, config=None) -> None:
        self.config = config
        self.lhm = LhmBridge(config)
        self._lock = threading.RLock()
        self._cache: dict[str, Any] | None = None
        self._cache_at = 0.0
        self._net_last: tuple[float, int, int] | None = None
        self._ping_value: float | None = None
        self._ping_at = 0.0
        self._ping_running = False
        self._cpu_name = registry_cpu_name() or platform.processor() or "CPU"
        self._gpu_names = registry_gpu_names()
        try:
            psutil.cpu_percent(interval=None)  # prime the counter
        except Exception:
            pass
        self._refresh_ping()

    # ---------- network helpers ----------
    def _net_rate(self) -> tuple[float | None, float | None]:
        try:
            counters = psutil.net_io_counters()
        except Exception:
            return None, None
        now = time.monotonic()
        last = self._net_last
        self._net_last = (now, counters.bytes_recv, counters.bytes_sent)
        if last is None:
            return None, None
        elapsed = now - last[0]
        if elapsed < 0.2:
            return None, None
        down = max(0, counters.bytes_recv - last[1]) * 8 / 1000 / elapsed
        up = max(0, counters.bytes_sent - last[2]) * 8 / 1000 / elapsed
        return round(down, 2), round(up, 2)

    def _probe_ping(self) -> None:
        value = None
        for host in ("1.1.1.1", "8.8.8.8"):
            started = time.perf_counter()
            try:
                with socket.create_connection((host, 53), timeout=1.5):
                    value = round((time.perf_counter() - started) * 1000, 2)
                    break
            except OSError:
                continue
        self._ping_value = value
        self._ping_at = time.monotonic()
        self._ping_running = False

    def _refresh_ping(self) -> float | None:
        now = time.monotonic()
        if not self._ping_running and now - self._ping_at > 5.0:
            self._ping_running = True
            threading.Thread(target=self._probe_ping, name="pcly-ping", daemon=True).start()
        if self._ping_at == 0.0 or now - self._ping_at > 30.0:
            return None
        return self._ping_value

    # ---------- parsing ----------
    @staticmethod
    def _parse(sensors: list[dict[str, Any]]) -> dict[str, Any]:
        cpu_temps = _matching(sensors, ("Cpu",), "Temperature")
        cpu_temp = None
        if cpu_temps:
            preferred = [t for t in cpu_temps if any(k in t["name"].lower() for k in ("package", "tctl", "tdie"))]
            cpu_temp = preferred[0]["value"] if preferred else max(t["value"] for t in cpu_temps)
        cpu_temp = cpu_temp if cpu_temp is not None else _first_value(sensors, ("Cpu",), "Temperature")

        cpu_clock = _first_value(sensors, ("Cpu",), "Clock") or _first_value(sensors, ("Cpu",), "Frequency")
        cpu_power = _first_value(sensors, ("Cpu",), "Power", ("package",)) or _first_value(sensors, ("Cpu",), "Power")

        gpu_loads = _matching(sensors, ("Gpu",), "Load")
        gpu_usage = None
        if gpu_loads:
            core = [g for g in gpu_loads if "core" in g["name"].lower() or g["name"].lower() == "gpu"]
            gpu_usage = (core or gpu_loads)[0]["value"]
        gpu_temps = _matching(sensors, ("Gpu",), "Temperature")
        gpu_temp = None
        if gpu_temps:
            core = [g for g in gpu_temps if any(k in g["name"].lower() for k in ("core", "edge"))]
            gpu_temp = (core or gpu_temps)[0]["value"]
        gpu_clock = _first_value(sensors, ("Gpu",), "Clock", ("core",)) or _first_value(sensors, ("Gpu",), "Clock")
        gpu_mem_clock = _first_value(sensors, ("Gpu",), "Clock", ("memory", "mem"))
        gpu_power = _first_value(sensors, ("Gpu",), "Power")
        vram_used = (
            _first_value(sensors, ("Gpu",), "SmallData", ("memory used",))
            or _first_value(sensors, ("Gpu",), "Data", ("memory used",))
            or _first_value(sensors, ("Gpu",), "SmallData", ("dedicated memory used",))
        )
        vram_total = (
            _first_value(sensors, ("Gpu",), "SmallData", ("memory total",))
            or _first_value(sensors, ("Gpu",), "Data", ("memory total",))
            or _first_value(sensors, ("Gpu",), "SmallData", ("dedicated memory total",))
        )
        gpu_hw = next((s["hardware"] for s in sensors if str(s["hardware_type"]).startswith("Gpu")), None)

        fans = _matching(sensors, ("",), "Fan")
        fan_rpm = max((f["value"] for f in fans), default=None)

        disk_health = None
        health_rows = _matching(sensors, ("Storage",), "Level")
        for row in health_rows:
            name = row["name"].lower()
            if "life" in name or "health" in name or "wear" in name or "remaining" in name:
                value = row["value"]
                disk_health = round(100.0 - value, 2) if "wear" in name and "remaining" not in name else value
                break

        power = None
        if cpu_power is not None or gpu_power is not None:
            power = (cpu_power or 0.0) + (gpu_power or 0.0)
        return {
            "cpu_temp": cpu_temp,
            "cpu_clock": cpu_clock,
            "cpu_power": cpu_power,
            "gpu_usage": gpu_usage,
            "gpu_temp": gpu_temp,
            "gpu_clock": gpu_clock,
            "gpu_mem_clock": gpu_mem_clock,
            "gpu_power": gpu_power,
            "gpu_vram_used": vram_used,
            "gpu_vram_total": vram_total,
            "gpu_hw": gpu_hw,
            "fan_rpm": fan_rpm,
            "disk_health": disk_health,
            "fans": fans,
        }

    @staticmethod
    def _round(value, digits=2):
        if value is None:
            return None
        try:
            return round(float(value), digits)
        except (TypeError, ValueError):
            return None

    def snapshot(self) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            if self._cache is not None and now - self._cache_at < 0.4:
                return dict(self._cache)

        cpu_usage = self._round(psutil.cpu_percent(interval=None))
        freq = None
        try:
            f = psutil.cpu_freq()
            if f is not None and f.current:
                freq = f.current
        except Exception:
            freq = None
        vm = psutil.virtual_memory()
        disk_usage = disk_used = disk_total = None
        try:
            root = (os.environ.get("SystemDrive", "C:") + os.sep) if os.name == "nt" else "/"
            du = psutil.disk_usage(root)
            disk_usage, disk_used, disk_total = du.percent, du.used / GB, du.total / GB
        except Exception:
            pass
        down, up = self._net_rate()
        sensors = self.lhm.read()
        p = self._parse(sensors)
        try:
            uptime = max(0.0, time.time() - psutil.boot_time())
        except Exception:
            uptime = None

        snap = {
            "cpu_usage": cpu_usage,
            "cpu_temp": self._round(p["cpu_temp"]),
            "cpu_clock": self._round(p["cpu_clock"] or freq),
            "cpu_power": self._round(p["cpu_power"]),
            "gpu_usage": self._round(p["gpu_usage"]),
            "gpu_temp": self._round(p["gpu_temp"]),
            "gpu_clock": self._round(p["gpu_clock"]),
            "gpu_mem_clock": self._round(p["gpu_mem_clock"]),
            "gpu_power": self._round(p["gpu_power"]),
            "gpu_vram_used": self._round(p["gpu_vram_used"]),
            "gpu_vram_total": self._round(p["gpu_vram_total"]),
            "ram_usage": self._round(vm.percent),
            "ram_used": self._round(vm.used / GB),
            "ram_total": self._round(vm.total / GB),
            "disk_usage": self._round(disk_usage),
            "disk_used": self._round(disk_used),
            "disk_total": self._round(disk_total),
            "disk_health": self._round(p["disk_health"]),
            "fan_rpm": self._round(p["fan_rpm"]),
            "net_down": down,
            "net_up": up,
            "ping_ms": self._round(self._refresh_ping()),
            "fps": None,
            "frame_time_ms": None,
            "uptime_s": self._round(uptime, 0),
            "recording": False,
        }
        with self._lock:
            self._cache = snap
            self._cache_at = time.monotonic()
        return dict(snap)

    def sensors(self) -> list[dict[str, Any]]:
        return self.lhm.read()

    def fans(self) -> list[dict[str, Any]]:
        sensors = self.sensors()
        controllable_hw = {c["hardware"] for c in self.lhm.control_info()}
        fans = _matching(sensors, ("",), "Fan")
        result = []
        for fan in fans:
            result.append(
                {
                    "name": fan["name"],
                    "hardware": fan["hardware"],
                    "rpm": self._round(fan["value"], 0),
                    "controllable": fan["hardware"] in controllable_hw,
                }
            )
        return result

    def detailed(self) -> dict[str, Any]:
        snap = self.snapshot()
        sensors = self.sensors()
        disks = []
        try:
            for part in psutil.disk_partitions(all=False):
                if "cdrom" in (part.opts or "") or not part.fstype:
                    continue
                try:
                    usage = psutil.disk_usage(part.mountpoint)
                except Exception:
                    continue
                disks.append(
                    {
                        "device": part.device,
                        "mountpoint": part.mountpoint,
                        "fstype": part.fstype,
                        "total_gb": self._round(usage.total / GB),
                        "used_gb": self._round(usage.used / GB),
                        "usage_pct": self._round(usage.percent),
                        "health": snap.get("disk_health") if len(disks) == 0 else None,
                    }
                )
        except Exception:
            pass
        gpu_name = None
        for s in sensors:
            if str(s["hardware_type"]).startswith("Gpu"):
                gpu_name = s["hardware"]
                break
        if gpu_name is None and self._gpu_names:
            gpu_name = self._gpu_names[0]
        return {
            "timestamp": time.time(),
            "hostname": platform.node(),
            "os": f"{platform.system()} {platform.release()} ({platform.version()})",
            "metrics": snap,
            "cpu": {
                "name": self._cpu_name,
                "cores": psutil.cpu_count(logical=False),
                "threads": psutil.cpu_count(logical=True),
                "usage_pct": snap["cpu_usage"],
                "temp_c": snap["cpu_temp"],
                "clock_mhz": snap["cpu_clock"],
                "power_w": snap["cpu_power"],
            },
            "gpu": {
                "name": gpu_name,
                "usage_pct": snap["gpu_usage"],
                "temp_c": snap["gpu_temp"],
                "clock_mhz": snap["gpu_clock"],
                "mem_clock_mhz": snap["gpu_mem_clock"],
                "power_w": snap["gpu_power"],
                "vram_used_mb": snap["gpu_vram_used"],
                "vram_total_mb": snap["gpu_vram_total"],
                "control_available": False,
            },
            "ram": {
                "used_gb": snap["ram_used"],
                "total_gb": snap["ram_total"],
                "usage_pct": snap["ram_usage"],
            },
            "disks": disks,
            "fans": self.fans(),
            "sensors": sensors,
            "fan_controls": self.lhm.control_info(),
            "sources": {
                "psutil": True,
                "librehardwaremonitor": self.lhm.available,
                "lhm_error": self.lhm.error,
            },
        }
