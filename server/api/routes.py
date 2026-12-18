"""Health, notification and activity endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..deps import get_current_user, get_db
from ..models import Notification, User, utcnow
from ..schemas import NotificationOut

router = APIRouter(prefix="/api", tags=["core"])


@router.get("/health")
async def health(request: Request) -> dict:
    hub = request.app.state.hub
    return {"status": "ok", "service": "pcly-core", "online_devices": len(hub.online_device_ids())}


@router.get("/info")
async def info(request: Request) -> dict:
    settings = request.app.state.settings
    return {"service": "pcly-core", "version": "1.0.0", "relay_url": settings.relay_public_url}


@router.get("/notifications", response_model=list[NotificationOut])
async def list_notifications(
    limit: int = 50,
    unread_only: bool = False,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[NotificationOut]:
    limit = max(1, min(limit, 200))
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    rows = (await db.execute(stmt.order_by(Notification.created_at.desc()).limit(limit))).scalars().all()
    return [
        NotificationOut(
            id=n.id,
            device_id=n.device_id,
            kind=n.kind,
            severity=n.severity,
            title=n.title,
            body=n.body,
            created_at=n.created_at,
            read_at=n.read_at,
        )
        for n in rows
    ]


@router.post("/notifications/{notification_id}/read")
async def mark_notification_read(
    notification_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        update(Notification)
        .where(Notification.id == notification_id, Notification.user_id == user.id)
        .values(read_at=utcnow())
    )
    if result.rowcount == 0:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "notification_not_found")
    await db.commit()
    return {"ok": True}


@router.post("/notifications/read-all")
async def mark_all_read(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await db.execute(
        update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None)).values(read_at=utcnow())
    )
    await db.commit()
    return {"ok": True}
