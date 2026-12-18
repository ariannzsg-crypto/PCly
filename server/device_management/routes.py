"""Device management and remote command dispatch for signed-in users."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.protocol import SENSITIVE_COMMANDS, validate_command

from ..authentication.service import log_activity
from ..config import Settings
from ..deps import client_ip, get_current_user, get_db, get_settings_dep
from ..models import Device, User, utcnow
from ..realtime.hub import Hub
from ..schemas import CommandIn, DeviceOut, DeviceRenameIn

router = APIRouter(prefix="/api/devices", tags=["devices"])


def device_out(device: Device, hub: Hub) -> DeviceOut:
    return DeviceOut(
        id=device.id,
        name=device.name,
        machine_code=device.machine_code,
        os_info=device.os_info,
        online=hub.is_online(device.id) and device.revoked_at is None,
        last_seen_at=device.last_seen_at,
        created_at=device.created_at,
        revoked=device.revoked_at is not None,
    )


async def owned_device(db: AsyncSession, user_id: str, device_id: str, include_revoked: bool = False) -> Device:
    device = await db.get(Device, device_id)
    if device is None or device.user_id != user_id:
        # Do not reveal whether another user's device exists.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device_not_found")
    if not include_revoked and device.revoked_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device_not_found")
    return device


@router.get("", response_model=list[DeviceOut])
async def list_devices(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DeviceOut]:
    hub: Hub = request.app.state.hub
    rows = (
        await db.execute(
            select(Device).where(Device.user_id == user.id, Device.revoked_at.is_(None)).order_by(Device.created_at)
        )
    ).scalars().all()
    return [device_out(d, hub) for d in rows]


@router.get("/{device_id}", response_model=DeviceOut)
async def get_device(
    device_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DeviceOut:
    hub: Hub = request.app.state.hub
    device = await owned_device(db, user.id, device_id)
    return device_out(device, hub)


@router.patch("/{device_id}", response_model=DeviceOut)
async def rename_device(
    device_id: str,
    body: DeviceRenameIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DeviceOut:
    hub: Hub = request.app.state.hub
    device = await owned_device(db, user.id, device_id)
    device.name = body.name.strip()
    await log_activity(db, "device.renamed", user_id=user.id, device_id=device.id, detail=device.name)
    await db.commit()
    return device_out(device, hub)


@router.delete("/{device_id}")
async def revoke_device(
    device_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Revoke a device. Its credential stops working immediately and the socket is closed."""
    hub: Hub = request.app.state.hub
    device = await owned_device(db, user.id, device_id)
    device.revoked_at = utcnow()
    await log_activity(db, "device.revoked", user_id=user.id, device_id=device.id, detail=device.name, ip=client_ip(request))
    await db.commit()
    await hub.drop_device(device_id, "revoked")
    await hub.broadcast_user(user.id, {"type": "device_status", "device_id": device_id, "online": False})
    return {"ok": True}


@router.post("/{device_id}/commands")
async def send_device_command(
    device_id: str,
    body: CommandIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    hub: Hub = request.app.state.hub
    device = await owned_device(db, user.id, device_id)
    error = validate_command(body.action, body.payload)
    if error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, error)
    if not hub.is_online(device_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "device_offline")
    result = await hub.send_command(device_id, body.action, body.payload, timeout=settings.command_timeout_seconds)
    if body.action in SENSITIVE_COMMANDS:
        detail = f"{body.action} {body.payload.get('action', '')}".strip()
        await log_activity(db, "device.command", user_id=user.id, device_id=device.id, detail=detail, ip=client_ip(request))
        await db.commit()
    return result
