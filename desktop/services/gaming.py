"""Gaming Center service: installed game detection, profiles and performance history."""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import psutil

from ..core.config import config_dir
from .telemetry import ServiceError

KNOWN_GAMES = [
    {
        "id": "cs2",
        "name": "Counter-Strike 2",
        "processes": ["cs2.exe"],
        "keywords": ["counter-strike 2", "counter strike 2"],
        "paths": [
            r"C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\bin\win64\cs2.exe",
        ],
    },
    {
        "id": "warzone",
        "name": "Call of Duty: Warzone",
        "processes": ["modernwarfare.exe", "warzone.exe", "cod.exe"],
        "keywords": ["call of duty", "warzone"],
        "paths": [
            r"C:\Program Files (x86)\Call of Duty\_retail_\cod.exe",
            r"C:\Program Files\Call of Duty\_retail_\cod.exe",
            r"C:\Program Files (x86)\Battle.net\Call of Duty\_retail_\cod.exe",
        ],
    },
]
EXCLUDED_STEAM_KEYWORDS = ("redistributable", "sdk", "runtime", "proton", "steamworks", "dedicated server")
MAX_SAMPLES = 6000


def _registry_steam_path() -> str | None:
    if os.name != "nt":
        return None
    try:
        import winreg  # type: ignore

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            value, _ = winreg.QueryValueEx(key, "SteamPath")
            return str(value)
    except Exception:
        return None


def _registry_installed_programs() -> list[dict[str, str]]:
    if os.name != "nt":
        return []
    import winreg  # type: ignore

    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    programs: list[dict[str, str]] = []
    for hive, path in roots:
        try:
            with winreg.OpenKey(hive, path) as key:
                index = 0
                while True:
                    try:
                        sub = winreg.EnumKey(key, index)
                    except OSError:
                        break
                    index += 1
                    try:
                        with winreg.OpenKey(hive, path + "\\" + sub) as item:
                            try:
                                name, _ = winreg.QueryValueEx(item, "DisplayName")
                            except OSError:
                                continue
                            try:
                                location, _ = winreg.QueryValueEx(item, "InstallLocation")
                            except OSError:
                                location = ""
                            programs.append({"name": str(name), "location": str(location)})
                    except OSError:
                        continue
        except OSError:
            continue
    return programs


def _known_game_by_name(name: str) -> dict[str, Any] | None:
    low = name.lower()
    for game in KNOWN_GAMES:
        if any(keyword in low for keyword in game["keywords"]):
            return game
    return None


class GamingService:
    def __init__(self, config) -> None:
        self.config = config
        self._samples: list[dict[str, Any]] = []
        self._last_fps: float | None = None
        self._last_frame_time: float | None = None
        self._active_game_id: str | None = None
        self._load_history()

    # ---------- persistence ----------
    def _history_file(self) -> Path:
        return config_dir() / "gaming_history.json"

    def _load_history(self) -> None:
        try:
            data = json.loads(self._history_file().read_text(encoding="utf-8"))
            if isinstance(data, list):
                self._samples = data[-MAX_SAMPLES:]
        except (OSError, ValueError):
            self._samples = []

    def _save_history(self) -> None:
        try:
            self._history_file().write_text(json.dumps(self._samples[-MAX_SAMPLES:]), encoding="utf-8")
        except OSError:
            pass

    # ---------- installed games ----------
    def _steam_games(self) -> list[dict[str, Any]]:
        steam = _registry_steam_path()
        if not steam:
            return []
        libraries: list[Path] = []
        steam_root = Path(steam)
        vdf = steam_root / "steamapps" / "libraryfolders.vdf"
        if vdf.is_file():
            try:
                text = vdf.read_text(encoding="utf-8", errors="ignore")
                libraries += [Path(m.group(1)) for m in re.finditer(r'"path"\s+"([^"]+)"', text)]
            except OSError:
                pass
        if steam_root not in libraries:
            libraries.insert(0, steam_root)
        found: list[dict[str, Any]] = []
        for library in libraries:
            steamapps = library / "steamapps"
            if not steamapps.is_dir():
                continue
            for manifest in steamapps.glob("appmanifest_*.acf"):
                try:
                    text = manifest.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                name_match = re.search(r'"name"\s+"([^"]+)"', text)
                dir_match = re.search(r'"installdir"\s+"([^"]+)"', text)
                appid_match = re.search(r'"appid"\s+"(\d+)"', text)
                if not name_match or not dir_match:
                    continue
                name = name_match.group(1)
                low = name.lower()
                if any(word in low for word in EXCLUDED_STEAM_KEYWORDS):
                    continue
                install_path = steamapps / "common" / dir_match.group(1)
                if not install_path.is_dir():
                    continue
                known = _known_game_by_name(name)
                appid = appid_match.group(1) if appid_match else manifest.stem.replace("appmanifest_", "")
                found.append(
                    {
                        "id": known["id"] if known else f"steam:{appid}",
                        "name": known["name"] if known else name,
                        "path": str(install_path),
                        "source": "steam",
                        "profile_supported": bool(known),
                    }
                )
        return found

    def _known_path_games(self) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        for game in KNOWN_GAMES:
            for raw in game["paths"]:
                path = Path(raw)
                if path.exists():
                    found.append(
                        {
                            "id": game["id"],
                            "name": game["name"],
                            "path": str(path.parent),
                            "source": "manual_path",
                            "profile_supported": True,
                        }
                    )
                    break
        return found

    def _registry_games(self) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        for program in _registry_installed_programs():
            known = _known_game_by_name(program["name"])
            if known is None:
                continue
            found.append(
                {
                    "id": known["id"],
                    "name": known["name"],
                    "path": program["location"],
                    "source": "registry",
                    "profile_supported": True,
                }
            )
        return found

    def installed_games(self) -> list[dict[str, Any]]:
        merged: dict[str, dict[str, Any]] = {}
        for item in self._known_path_games() + self._registry_games() + self._steam_games():
            key = item["id"] if item["id"] in {g["id"] for g in KNOWN_GAMES} else f"{item['id']}|{item['path']}"
            if key not in merged:
                merged[key] = item
            else:
                merged[key]["path"] = merged[key]["path"] or item["path"]
        return sorted(merged.values(), key=lambda g: g["name"].lower())

    def running_game_ids(self) -> list[str]:
        names: set[str] = set()
        for proc in psutil.process_iter(["name"]):
            try:
                if proc.info.get("name"):
                    names.add(proc.info["name"].lower())
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        running = []
        for game in KNOWN_GAMES:
            if any(p.lower() in names for p in game["processes"]):
                running.append(game["id"])
        return running

    def current_fps(self) -> tuple[float | None, float | None]:
        """FPS and frame time need an external capture backend (PresentMon). Unavailable otherwise."""
        return self._last_fps, self._last_frame_time

    def _active_game(self) -> str | None:
        running = self.running_game_ids()
        return running[0] if running else None

    def list_games(self) -> dict[str, Any]:
        profiles = self.config.get_path("game_profiles", {}) or {}
        running = self.running_game_ids()
        games = self.installed_games()
        for game in games:
            game["running"] = game["id"] in running
            game["profile"] = profiles.get(game["id"])
        fps, frame_time = self.current_fps()
        return {
            "games": games,
            "running": running,
            "active": running[0] if running else None,
            "fps": fps,
            "frame_time_ms": frame_time,
            "fps_available": fps is not None,
            "fps_backend": "PresentMon" if fps is not None else None,
        }

    def save_profile(self, payload: dict[str, Any]) -> dict[str, Any]:
        game_id = str(payload.get("game_id") or "").strip()
        if not game_id:
            raise ServiceError("game_id_required")
        name = str(payload.get("profile_name") or "Game profile").strip()[:80]
        raw_settings = payload.get("settings") if isinstance(payload.get("settings"), dict) else {}
        settings: dict[str, Any] = {}
        if "resolution" in raw_settings:
            settings["resolution"] = str(raw_settings["resolution"])[:24]
        if "fps_limit" in raw_settings:
            try:
                limit = int(raw_settings["fps_limit"])
                settings["fps_limit"] = max(0, min(limit, 1000))
            except (TypeError, ValueError):
                pass
        if "notes" in raw_settings:
            settings["notes"] = str(raw_settings["notes"])[:500]
        self.config.update({"game_profiles": {game_id: {"profile_name": name, "settings": settings,
                                                         "updated_at": datetime.now().isoformat(timespec="seconds")}}})
        return {"game_id": game_id, "profile": self.config.get_path("game_profiles", {}).get(game_id)}

    # ---------- sampling while a game is running ----------
    def sample(self, snapshot: dict[str, Any]) -> None:
        active = self._active_game()
        self._active_game_id = active
        if not active:
            return
        entry = {
            "t": time.time(),
            "game_id": active,
            "fps": snapshot.get("fps"),
            "frame_time_ms": snapshot.get("frame_time_ms"),
            "cpu_usage": snapshot.get("cpu_usage"),
            "gpu_usage": snapshot.get("gpu_usage"),
            "cpu_temp": snapshot.get("cpu_temp"),
            "gpu_temp": snapshot.get("gpu_temp"),
            "ram_usage": snapshot.get("ram_usage"),
        }
        self._samples.append(entry)
        if len(self._samples) > MAX_SAMPLES:
            self._samples = self._samples[-MAX_SAMPLES:]
        if len(self._samples) % 10 == 1:
            self._save_history()

    def history(self) -> dict[str, Any]:
        samples = sorted(self._samples, key=lambda s: s["t"])
        names = {g["id"]: g["name"] for g in KNOWN_GAMES}
        sessions: list[dict[str, Any]] = []
        current: list[dict[str, Any]] = []
        for entry in samples:
            if current and (entry["game_id"] != current[-1]["game_id"] or entry["t"] - current[-1]["t"] > 20):
                sessions.append(self._summarize(current, names))
                current = []
            current.append(entry)
        if current:
            sessions.append(self._summarize(current, names))
        sessions.sort(key=lambda s: s["started_at"], reverse=True)
        self._save_history()
        return {"samples": samples[-500:], "sessions": sessions[:100], "sample_count": len(samples)}

    @staticmethod
    def _summarize(entries: list[dict[str, Any]], names: dict[str, str]) -> dict[str, Any]:
        def values(key: str) -> list[float]:
            return [float(e[key]) for e in entries if e.get(key) is not None]

        def avg(items: list[float]) -> float | None:
            return round(sum(items) / len(items), 2) if items else None

        started = entries[0]["t"]
        ended = entries[-1]["t"]
        fps = values("fps")
        cpu_t = values("cpu_temp")
        gpu_t = values("gpu_temp")
        return {
            "game_id": entries[0]["game_id"],
            "game_name": names.get(entries[0]["game_id"], entries[0]["game_id"]),
            "started_at": datetime.fromtimestamp(started).isoformat(timespec="seconds"),
            "duration_s": round(ended - started, 1),
            "sample_count": len(entries),
            "avg_fps": avg(fps),
            "min_fps": min(fps) if fps else None,
            "avg_frame_time_ms": avg(values("frame_time_ms")),
            "avg_cpu_temp": avg(cpu_t),
            "max_cpu_temp": max(cpu_t) if cpu_t else None,
            "avg_gpu_temp": avg(gpu_t),
            "max_gpu_temp": max(gpu_t) if gpu_t else None,
            "avg_cpu_usage": avg(values("cpu_usage")),
            "avg_gpu_usage": avg(values("gpu_usage")),
            "avg_ram_usage": avg(values("ram_usage")),
        }
