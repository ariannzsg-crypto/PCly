"""File upload from PCly Desktop, queued for delivery through the master bot."""
from __future__ import annotations

import re
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..deps import get_current_device, get_db, get_settings_dep
from ..config import Settings
from ..models import Device, TelegramOutbox, User

router = APIRouter(prefix="/api/files", tags=["files"])

MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024  # 2 GB
CHUNK = 1024 * 1024


def safe_name(name: str) -> str:
    base = Path(name).name
    cleaned = re.sub(r"[^A-Za-z0-9._\- ()\[\]]+", "_", base).strip(" .")
    return cleaned[:180] or "file.bin"


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    caption: str | None = Form(default=None),
    device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    """Store a file for the device owner and queue it for their Telegram chat."""
    owner = await db.get(User, device.user_id)
    if owner is None or owner.telegram_id is None:
        return {"ok": False, "error": "telegram_not_linked"}

    name = safe_name(file.filename or "file.bin")
    folder = Path(settings.storage_dir) / "uploads" / device.id
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{uuid.uuid4().hex}_{name}"
    size = 0
    try:
        with target.open("wb") as out:
            while True:
                chunk = await file.read(CHUNK)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "file_too_large")
                out.write(chunk)
    except HTTPException:
        target.unlink(missing_ok=True)
        raise
    except OSError:
        target.unlink(missing_ok=True)
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "storage_write_failed")

    db.add(
        TelegramOutbox(
            chat_id=owner.telegram_id,
            user_id=owner.id,
            kind="document",
            text=(caption or device.name)[:1000],
            file_path=str(target),
            file_name=name,
        )
    )
    await db.commit()
    return {"ok": True, "queued": True, "file_name": name, "size": size}
