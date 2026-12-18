"""Connection requests and one-time connection code redemption."""
from __future__ import annotations

import uuid
from datetime import timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..authentication.service import log_activity
from ..config import Settings
from ..deps import client_ip, get_db, get_settings_dep
from ..models import ConnectCode, ConnectRequest, Device, utcnow
from ..schemas import ConnectRedeemIn, ConnectRequestIn, ConnectRequestOut
from ..security import (
    generate_client_secret,
    generate_code,
    generate_device_token,
    hash_token,
    normalize_code,
)

router = APIRouter(prefix="/api/connect", tags=["connect"])


def _aware(dt):
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


@router.post("/requests", response_model=ConnectRequestOut, status_code=status.HTTP_201_CREATED)
async def create_connect_request(
    body: ConnectRequestIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> ConnectRequestOut:
    """Called by PCly Desktop. The desktop keeps request_secret private."""
    now = utcnow()
    expires = now + timedelta(seconds=settings.connect_request_ttl_seconds)
    request_id = uuid.uuid4().hex
    secret = generate_client_secret("pcly_req")
    # Request code shown in the desktop app so the user can approve it in the bot.
    for _ in range(10):
        request_code = generate_code(6, 6)
        clash = (
            await db.execute(
                select(ConnectRequest.id).where(
                    ConnectRequest.request_code == request_code, ConnectRequest.status == "pending"
                )
            )
        ).first()
        if clash is None:
            break
    row = ConnectRequest(
        id=request_id,
        request_secret_hash=hash_token(secret),
        request_code=request_code,
        machine_code=body.machine_code,
        machine_name=body.machine_name,
        os_info=body.os_info,
        status="pending",
        expires_at=expires,
    )
    db.add(row)
    await log_activity(db, "connect.request_created", device_id=None, detail=body.machine_name, ip=client_ip(request))
    await db.commit()
    return ConnectRequestOut(
        request_id=request_id, request_secret=secret, request_code=request_code, expires_at=expires
    )


@router.post("/redeem")
async def redeem_connect_code(
    body: ConnectRedeemIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    """Called by PCly Desktop with the one-time code generated in the master bot."""
    now = utcnow()
    normalized = normalize_code(body.code)
    code = (
        await db.execute(select(ConnectCode).where(ConnectCode.code_hash == hash_token(normalized)))
    ).scalar_one_or_none()
    if code is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_code")
    if code.revoked:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "code_revoked")
    if code.used_at is not None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "code_already_used")
    if _aware(code.expires_at) <= now:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "code_expired")
    if code.attempts >= settings.connect_code_max_attempts:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "too_many_attempts")

    request_row = await db.get(ConnectRequest, body.request_id)
    request_ok = (
        request_row is not None
        and hash_token(body.request_secret) == request_row.request_secret_hash
        and request_row.status != "consumed"
        and _aware(request_row.expires_at) > now
    )
    binding_ok = code.bound_request_id is None or code.bound_request_id == body.request_id
    if not request_ok or not binding_ok:
        # Count the failed attempt so brute force on short codes is limited.
        code.attempts += 1
        await db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "request_mismatch_or_expired")

    device_token = generate_device_token()
    device = Device(
        id=uuid.uuid4().hex,
        user_id=code.user_id,
        name=request_row.machine_name or "Windows PC",
        machine_code=request_row.machine_code,
        os_info=request_row.os_info,
        token_hash=hash_token(device_token),
    )
    db.add(device)
    code.used_at = now
    request_row.status = "consumed"
    request_row.approved_user_id = code.user_id
    request_row.consumed_at = now
    await log_activity(
        db,
        "connect.device_linked",
        user_id=code.user_id,
        device_id=device.id,
        detail=device.name,
        ip=client_ip(request),
    )
    await db.commit()
    return {
        "device_id": device.id,
        "device_token": device_token,
        "device_name": device.name,
    }
