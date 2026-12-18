"""Recording Studio service built on FFmpeg.

Supports desktop capture, configurable resolution/FPS/bitrate, encoder selection
(AMD AMF / NVENC / QSV / libx264) and optional audio input from DirectShow devices.
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import psutil

from shared.protocol import RECORDING_ENCODERS, RECORDING_FPS, RECORDING_RESOLUTIONS
from .telemetry import ServiceError

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ENCODER_ORDER = ["h264_amf", "h264_nvenc", "h264_qsv", "libx264"]


class RecordingService:
    def __init__(self, config, notify=None) -> None:
        self.config = config
        self.notify = notify or (lambda *args: None)
        self._lock = threading.RLock()
        self._proc: subprocess.Popen | None = None
        self._file: Path | None = None
        self._log_handle = None
        self._started_at: float | None = None
        self._paused = False
        self._settings: dict[str, Any] = {}
        self._encoders_cache: dict[str, bool] | None = None
        self._ffmpeg_cache: str | None | bool = False

    # ---------- discovery ----------
    def ffmpeg_path(self) -> str | None:
        if self._ffmpeg_cache is not False:
            return self._ffmpeg_cache  # type: ignore[return-value]
        env = os.environ.get("FFMPEG_PATH") or "ffmpeg"
        found = None
        if Path(env).is_file():
            found = env
        else:
            found = shutil.which(env) or shutil.which("ffmpeg")
        self._ffmpeg_cache = found
        return found

    def ffprobe_path(self) -> str | None:
        return shutil.which("ffprobe")

    def _run(self, args: list[str], timeout: float = 20.0) -> subprocess.CompletedProcess:
        return subprocess.run(
            args,
            capture_output=True,
            timeout=timeout,
            creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
            check=False,
        )

    def available_encoders(self, refresh: bool = False) -> dict[str, bool]:
        if self._encoders_cache is not None and not refresh:
            return self._encoders_cache
        ffmpeg = self.ffmpeg_path()
        result = {name: False for name in ENCODER_ORDER}
        if ffmpeg:
            try:
                proc = self._run([ffmpeg, "-hide_banner", "-encoders"])
                text = (proc.stdout or b"").decode("utf-8", "ignore") + (proc.stderr or b"").decode("utf-8", "ignore")
                for name in ENCODER_ORDER:
                    result[name] = bool(re.search(rf"(^|\s){re.escape(name)}\s", text, re.MULTILINE))
            except Exception:
                pass
        self._encoders_cache = result
        return result

    def list_audio_devices(self) -> list[str]:
        """Return DirectShow audio device names (Windows). Empty when unavailable."""
        if os.name != "nt":
            return []
        ffmpeg = self.ffmpeg_path()
        if not ffmpeg:
            return []
        try:
            proc = self._run([ffmpeg, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"])
            text = (proc.stderr or b"").decode("utf-8", "ignore")
            return [m.group(1) for m in re.finditer(r'"([^"]+)"\s*\(audio\)', text)]
        except Exception:
            return []

    def capability(self) -> dict[str, Any]:
        ffmpeg = self.ffmpeg_path()
        return {
            "ffmpeg": ffmpeg,
            "ffmpeg_available": bool(ffmpeg),
            "encoders": self.available_encoders(refresh=True),
            "audio_devices": self.list_audio_devices(),
            "resolutions": list(RECORDING_RESOLUTIONS.keys()),
            "fps_options": sorted(RECORDING_FPS),
            "instant_replay": "coming_soon",
        }

    # ---------- output folders ----------
    def output_dir(self) -> Path:
        path = Path(self.config.get_path("recording.output_dir"))
        path.mkdir(parents=True, exist_ok=True)
        return path

    def screenshots_dir(self) -> Path:
        path = self.output_dir() / "screenshots"
        path.mkdir(parents=True, exist_ok=True)
        return path

    # ---------- state ----------
    @property
    def is_recording(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    @property
    def state(self) -> str:
        if not self.is_recording:
            return "idle"
        return "paused" if self._paused else "recording"

    def status(self) -> dict[str, Any]:
        with self._lock:
            state = self.state
            return {
                "state": state,
                "recording": self.is_recording,
                "paused": self._paused,
                "file": str(self._file) if self._file else None,
                "file_name": self._file.name if self._file else None,
                "elapsed_s": round(time.time() - self._started_at, 1) if (self._started_at and self.is_recording) else 0,
                "settings": dict(self._settings) if self.is_recording else self.config.get_path("recording"),
                "capabilities": {
                    "ffmpeg_available": bool(self.ffmpeg_path()),
                    "encoders": self.available_encoders(),
                },
            }

    def _pick_audio_device(self, kind: str, settings: dict[str, Any], devices: list[str]) -> str | None:
        configured = (settings.get(f"{kind}_device") or "").strip()
        if configured and (not devices or configured in devices):
            return configured
        if configured and devices:
            return configured
        if kind == "system_audio":
            for candidate in devices:
                low = candidate.lower()
                if "virtual-audio-capturer" in low or "stereo mix" in low or "cable output" in low or "loopback" in low:
                    return candidate
        for candidate in devices:
            low = candidate.lower()
            if kind == "microphone" and ("microphone" in low or "mic" in low):
                return candidate
        return None

    # ---------- recording ----------
    def start(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        with self._lock:
            if self.is_recording:
                raise ServiceError("already_recording")
            saved = self.config.get_path("recording")
            settings = dict(saved)
            for key in (
                "resolution",
                "fps",
                "bitrate_kbps",
                "encoder",
                "record_system_audio",
                "record_microphone",
            ):
                if key in payload and payload[key] is not None:
                    settings[key] = payload[key]
            try:
                settings["fps"] = int(settings["fps"])
                settings["bitrate_kbps"] = int(settings["bitrate_kbps"])
            except (TypeError, ValueError):
                raise ServiceError("invalid_recording_settings")
            resolution = str(settings.get("resolution", "1080p"))
            if resolution not in RECORDING_RESOLUTIONS:
                raise ServiceError("invalid_resolution")
            if settings["fps"] not in RECORDING_FPS:
                raise ServiceError("invalid_fps")
            if not (1000 <= settings["bitrate_kbps"] <= 100000):
                raise ServiceError("invalid_bitrate")
            requested_encoder = str(settings.get("encoder", "auto"))
            if requested_encoder not in RECORDING_ENCODERS:
                raise ServiceError("invalid_encoder")
            ffmpeg = self.ffmpeg_path()
            if not ffmpeg:
                raise ServiceError("ffmpeg_not_found")
            encoders = self.available_encoders(refresh=True)
            if requested_encoder == "auto":
                encoder = next((e for e in ENCODER_ORDER if encoders.get(e)), None)
            else:
                encoder = requested_encoder if encoders.get(requested_encoder) else None
            if encoder is None:
                raise ServiceError("encoder_unavailable")

            width, height = RECORDING_RESOLUTIONS[resolution]
            outdir = self.output_dir()
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = outdir / f"PCly_{stamp}.mp4"
            suffix = 1
            while target.exists():
                target = outdir / f"PCly_{stamp}_{suffix}.mp4"
                suffix += 1

            warnings: list[str] = []
            args = [ffmpeg, "-hide_banner", "-loglevel", "warning", "-y"]
            if os.name == "nt":
                args += ["-f", "gdigrab", "-framerate", str(settings["fps"]), "-i", "desktop"]
            else:
                args += ["-f", "x11grab", "-framerate", str(settings["fps"]), "-video_size", f"{width}x{height}",
                         "-i", os.environ.get("DISPLAY", ":0") + ".0"]

            devices = self.list_audio_devices()
            audio_device = None
            if settings.get("record_microphone"):
                audio_device = self._pick_audio_device("microphone", settings, devices)
                if not audio_device:
                    warnings.append("microphone_unavailable")
            if audio_device is None and settings.get("record_system_audio"):
                audio_device = self._pick_audio_device("system_audio", settings, devices)
                if not audio_device:
                    warnings.append("system_audio_unavailable")
            if audio_device:
                args += ["-f", "dshow", "-i", f"audio={audio_device}", "-map", "0:v:0", "-map", "1:a:0",
                         "-c:a", "aac", "-b:a", "192k"]

            args += ["-vf", f"scale={width}:{height}:force_original_aspect_ratio=decrease", "-c:v", encoder]
            if encoder == "libx264":
                args += ["-preset", "veryfast", "-tune", "zerolatency", "-crf", "20", "-maxrate", f"{settings['bitrate_kbps']}k",
                         "-bufsize", f"{settings['bitrate_kbps'] * 2}k"]
            else:
                args += ["-b:v", f"{settings['bitrate_kbps']}k", "-maxrate", f"{int(settings['bitrate_kbps'] * 1.5)}k",
                         "-bufsize", f"{settings['bitrate_kbps'] * 2}k"]
            args += ["-pix_fmt", "yuv420p", "-r", str(settings["fps"]), "-movflags", "+faststart", str(target)]

            log_dir = outdir / ".logs"
            log_dir.mkdir(exist_ok=True)
            log_handle = (log_dir / f"ffmpeg_{stamp}.log").open("wb")
            try:
                proc = subprocess.Popen(
                    args,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=log_handle,
                    creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
            except OSError:
                log_handle.close()
                raise ServiceError("ffmpeg_start_failed")

            time.sleep(0.6)
            if proc.poll() is not None:
                log_handle.close()
                detail = ""
                try:
                    detail = (log_dir / f"ffmpeg_{stamp}.log").read_text(encoding="utf-8", errors="ignore")[-400:]
                except OSError:
                    pass
                target.unlink(missing_ok=True)
                raise ServiceError(f"ffmpeg_failed: {detail.strip() or 'unknown_error'}")

            self._proc = proc
            self._file = target
            self._log_handle = log_handle
            self._started_at = time.time()
            self._paused = False
            self._settings = {**settings, "encoder_used": encoder, "audio_device": audio_device, "warnings": warnings}
            self.notify("recording_started", "info", "Recording started", target.name)
            return {
                "path": str(target),
                "file_name": target.name,
                "resolution": resolution,
                "fps": settings["fps"],
                "bitrate_kbps": settings["bitrate_kbps"],
                "encoder": encoder,
                "audio_device": audio_device,
                "warnings": warnings,
            }

    def _history_path(self) -> Path:
        return self.output_dir() / ".pcly_history.json"

    def _load_history(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self._history_path().read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def _append_history(self, entry: dict[str, Any]) -> None:
        history = self._load_history()
        history.insert(0, entry)
        try:
            self._history_path().write_text(json.dumps(history[:300], indent=2), encoding="utf-8")
        except OSError:
            pass

    def history(self) -> dict[str, Any]:
        return {"entries": self._load_history()}

    def stop(self) -> dict[str, Any]:
        with self._lock:
            if not self.is_recording:
                raise ServiceError("not_recording")
            proc = self._proc
            target = self._file
            settings = dict(self._settings)
            started_at = self._started_at or time.time()
            self._paused = False
            try:
                if proc.stdin:
                    proc.stdin.write(b"q\n")
                    proc.stdin.flush()
            except Exception:
                pass
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
            if self._log_handle:
                try:
                    self._log_handle.close()
                except Exception:
                    pass
            ended = time.time()
            self._proc = None
            self._file = None
            self._log_handle = None
            self._started_at = None
            if target is None or not target.exists() or target.stat().st_size == 0:
                raise ServiceError("recording_failed")
            entry = {
                "path": str(target),
                "file_name": target.name,
                "started_at": datetime.fromtimestamp(started_at).isoformat(timespec="seconds"),
                "ended_at": datetime.fromtimestamp(ended).isoformat(timespec="seconds"),
                "duration_s": round(ended - started_at, 1),
                "size_bytes": target.stat().st_size,
                "resolution": settings.get("resolution"),
                "fps": settings.get("fps"),
                "bitrate_kbps": settings.get("bitrate_kbps"),
                "encoder": settings.get("encoder_used"),
            }
            self._append_history(entry)
            self._settings = {}
        self.notify("recording_stopped", "info", "Recording stopped", entry["file_name"])
        return entry

    def pause(self) -> dict[str, Any]:
        with self._lock:
            if not self.is_recording:
                raise ServiceError("not_recording")
            if self._paused:
                raise ServiceError("already_paused")
            try:
                psutil.Process(self._proc.pid).suspend()
            except Exception:
                raise ServiceError("pause_failed")
            self._paused = True
            return self.status()

    def resume(self) -> dict[str, Any]:
        with self._lock:
            if not self.is_recording:
                raise ServiceError("not_recording")
            if not self._paused:
                raise ServiceError("not_paused")
            try:
                psutil.Process(self._proc.pid).resume()
            except Exception:
                raise ServiceError("resume_failed")
            self._paused = False
            return self.status()

    def screenshot(self) -> dict[str, Any]:
        ffmpeg = self.ffmpeg_path()
        if not ffmpeg:
            raise ServiceError("ffmpeg_not_found")
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = self.screenshots_dir() / f"Shot_{stamp}.png"
        suffix = 1
        while target.exists():
            target = self.screenshots_dir() / f"Shot_{stamp}_{suffix}.png"
            suffix += 1
        if os.name == "nt":
            args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "gdigrab", "-i", "desktop", "-frames:v", "1", str(target)]
        else:
            args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "x11grab", "-i", os.environ.get("DISPLAY", ":0") + ".0", "-frames:v", "1", str(target)]
        try:
            proc = self._run(args, timeout=30)
        except Exception:
            raise ServiceError("screenshot_failed")
        if not target.exists() or target.stat().st_size == 0:
            err = (proc.stderr or b"").decode("utf-8", "ignore").strip()[-300:]
            raise ServiceError(f"screenshot_failed: {err or 'unknown_error'}")
        return {"path": str(target), "file_name": target.name, "size_bytes": target.stat().st_size}

    def instant_replay(self) -> dict[str, Any]:
        raise ServiceError("coming_soon")

    def list_recordings(self, limit: int = 100) -> dict[str, Any]:
        recordings = []
        for path in sorted(self.output_dir().glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]:
            stat = path.stat()
            recordings.append(
                {
                    "path": str(path),
                    "name": path.name,
                    "kind": "recording",
                    "size_bytes": stat.st_size,
                    "modified": stat.st_mtime,
                    "mime": "video/mp4",
                }
            )
        shots = []
        for path in sorted(self.screenshots_dir().glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]:
            stat = path.stat()
            shots.append(
                {
                    "path": str(path),
                    "name": path.name,
                    "kind": "screenshot",
                    "size_bytes": stat.st_size,
                    "modified": stat.st_mtime,
                    "mime": "image/png",
                }
            )
        return {"recordings": recordings, "screenshots": shots, "output_dir": str(self.output_dir())}

    def thumbnail_base64(self, path: Path, width: int = 480) -> str | None:
        ffmpeg = self.ffmpeg_path()
        if not ffmpeg or not path.is_file():
            return None
        try:
            proc = self._run(
                [ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", "0.5", "-i", str(path), "-frames:v", "1",
                 "-vf", f"scale={width}:-2", "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
                timeout=20,
            )
            if proc.stdout:
                return base64.b64encode(proc.stdout).decode("ascii")
        except Exception:
            pass
        return None

    def probe_duration(self, path: Path) -> float | None:
        ffprobe = self.ffprobe_path()
        if not ffprobe or not path.is_file():
            return None
        try:
            proc = self._run(
                [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
                timeout=15,
            )
            text = (proc.stdout or b"").decode("utf-8", "ignore").strip()
            return round(float(text), 2) if text else None
        except Exception:
            return None
