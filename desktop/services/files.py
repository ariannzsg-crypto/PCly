"""File Manager service: recordings and screenshots inside the PCly output folder only."""
from __future__ import annotations

import base64
import mimetypes
import os
import shutil
from pathlib import Path
from typing import Any

from .telemetry import ServiceError

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".webm"}
MAX_INLINE_IMAGE_BYTES = 4 * 1024 * 1024


class FileService:
    def __init__(self, config, recorder, hardware=None) -> None:
        self.config = config
        self.recorder = recorder

    # ---------- path safety ----------
    def base_dir(self) -> Path:
        return self.recorder.output_dir().resolve()

    def allowed_roots(self) -> list[Path]:
        return [self.base_dir(), self.recorder.screenshots_dir().resolve()]

    def _resolve(self, path_text: str, must_exist: bool = True) -> Path:
        if not path_text:
            raise ServiceError("path_required")
        candidate = Path(path_text)
        if not candidate.is_absolute():
            candidate = self.base_dir() / candidate
        try:
            resolved = candidate.resolve(strict=must_exist)
        except OSError:
            raise ServiceError("file_not_found")
        roots = self.allowed_roots()
        if not any(resolved == root or root in resolved.parents for root in roots):
            raise ServiceError("path_not_allowed")
        return resolved

    def _entry(self, path: Path) -> dict[str, Any]:
        stat = path.stat()
        suffix = path.suffix.lower()
        kind = "screenshot" if suffix in IMAGE_EXTENSIONS else "recording"
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return {
            "path": str(path),
            "name": path.name,
            "kind": kind,
            "size_bytes": stat.st_size,
            "modified": stat.st_mtime,
            "mime": mime,
            "relative": str(path.relative_to(self.base_dir())) if self.base_dir() in path.parents else path.name,
        }

    # ---------- listing ----------
    def list_files(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        kind = str(payload.get("kind") or "all")
        query = str(payload.get("query") or "").strip().lower()
        sort_by = str(payload.get("sort") or "date")
        order = str(payload.get("order") or "desc")
        limit = max(1, min(int(payload.get("limit") or 300), 1000))

        files: list[Path] = []
        if kind in {"all", "recordings"}:
            files += [p for p in self.recorder.output_dir().iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS]
        if kind in {"all", "screenshots"}:
            files += [
                p
                for p in self.recorder.screenshots_dir().iterdir()
                if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
            ]
        if query:
            files = [p for p in files if query in p.name.lower()]
        key_map = {
            "name": lambda p: p.name.lower(),
            "size": lambda p: p.stat().st_size,
            "date": lambda p: p.stat().st_mtime,
        }
        files.sort(key=key_map.get(sort_by, key_map["date"]), reverse=(order != "asc"))
        entries = [self._entry(p) for p in files[:limit]]
        total_size = sum(self._entry(p)["size_bytes"] for p in files)
        try:
            usage = shutil.disk_usage(self.base_dir())
            free, total = usage.free, usage.total
        except OSError:
            free = total = None
        return {
            "files": entries,
            "count": len(files),
            "total_size_bytes": total_size,
            "output_dir": str(self.base_dir()),
            "disk_free_bytes": free,
            "disk_total_bytes": total,
        }

    # ---------- preview ----------
    def preview(self, payload: dict[str, Any]) -> dict[str, Any]:
        path = self._resolve(str(payload.get("path") or ""))
        if not path.is_file():
            raise ServiceError("file_not_found")
        entry = self._entry(path)
        suffix = path.suffix.lower()
        result: dict[str, Any] = {**entry, "inline": False, "thumbnail_base64": None, "duration_s": None, "active": False}
        if self.recorder.is_recording and self.recorder._file is not None:
            try:
                result["active"] = path.resolve() == self.recorder._file.resolve()
            except OSError:
                result["active"] = False
        if suffix in IMAGE_EXTENSIONS and entry["size_bytes"] <= MAX_INLINE_IMAGE_BYTES:
            try:
                result["inline"] = True
                result["inline_base64"] = base64.b64encode(path.read_bytes()).decode("ascii")
            except OSError:
                result["inline"] = False
        elif suffix in VIDEO_EXTENSIONS:
            result["thumbnail_base64"] = self.recorder.thumbnail_base64(path)
            result["duration_s"] = self.recorder.probe_duration(path)
        return result

    # ---------- mutations ----------
    def delete(self, payload: dict[str, Any]) -> dict[str, Any]:
        if payload.get("confirm") is not True:
            raise ServiceError("confirmation_required")
        path = self._resolve(str(payload.get("path") or ""))
        if not path.is_file():
            raise ServiceError("file_not_found")
        if self.recorder.is_recording and self.recorder._file is not None:
            if path == self.recorder._file.resolve():
                raise ServiceError("file_in_use")
        try:
            path.unlink()
        except OSError:
            raise ServiceError("delete_failed")
        return {"deleted": path.name}

    def move(self, payload: dict[str, Any]) -> dict[str, Any]:
        if payload.get("confirm") is not True:
            raise ServiceError("confirmation_required")
        source = self._resolve(str(payload.get("path") or ""))
        if not source.is_file():
            raise ServiceError("file_not_found")
        destination_dir = str(payload.get("destination_dir") or "").strip()
        if not destination_dir:
            raise ServiceError("destination_required")
        base = self.base_dir()
        target_dir = (base / destination_dir).resolve()
        if not (target_dir == base or base in target_dir.parents):
            raise ServiceError("path_not_allowed")
        if self.recorder.is_recording and self.recorder._file is not None:
            if source == self.recorder._file.resolve():
                raise ServiceError("file_in_use")
        target = target_dir / source.name
        if target.exists():
            raise ServiceError("destination_exists")
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(target))
        except OSError:
            raise ServiceError("move_failed")
        return {"moved_to": str(target), "name": source.name}

    def send_telegram(self, payload: dict[str, Any]) -> dict[str, Any]:
        path = self._resolve(str(payload.get("path") or ""))
        if not path.is_file():
            raise ServiceError("file_not_found")
        token = self.config.get_path("device_token")
        if not token:
            raise ServiceError("device_not_linked")
        server = str(self.config.get_path("server_url") or "").rstrip("/")
        caption = str(payload.get("caption") or path.name)[:900]
        try:
            import httpx

            with path.open("rb") as handle:
                response = httpx.post(
                    f"{server}/api/files/upload",
                    headers={"Authorization": f"Bearer {token}"},
                    files={"file": (path.name, handle, mimetypes.guess_type(path.name)[0] or "application/octet-stream")},
                    data={"caption": caption},
                    timeout=600.0,
                )
        except Exception as exc:
            raise ServiceError(f"upload_failed: {type(exc).__name__}")
        if response.status_code == 401:
            raise ServiceError("device_token_invalid")
        if response.status_code >= 400:
            raise ServiceError(f"upload_failed_http_{response.status_code}")
        data = response.json()
        if not data.get("ok"):
            raise ServiceError(str(data.get("error") or "upload_failed"))
        return {"queued": True, "file_name": data.get("file_name") or path.name}
