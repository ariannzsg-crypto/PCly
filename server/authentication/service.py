"""Authentication helpers: session issuing, activity logging, user serialization."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import Settings
from ..models import ActivityLog, AuthSession, User, utcnow
from ..schemas import TokenPair, UserOut
from ..security import create_token, generate_refresh_token, hash_token
from ..deps import client_ip


async def issue_tokens(db: AsyncSession, settings: Settings, user: User, request: Request | None = None) -> TokenPair:
    sid = uuid.uuid4().hex
    access = create_token(
        {"sub": user.id, "typ": "access", "ver": user.token_version, "sid": sid},
        settings.jwt_secret,
        settings.access_token_minutes * 60,
    )
    refresh_raw = generate_refresh_token()
    session = AuthSession(
        id=sid,
        user_id=user.id,
        refresh_token_hash=hash_token(refresh_raw),
        user_agent=(request.headers.get("user-agent", "") if request else "")[:300] or None,
        ip=client_ip(request) if request else None,
        expires_at=utcnow() + timedelta(days=settings.refresh_token_days),
    )
    db.add(session)
    await db.flush()
    return TokenPair(
        access_token=access,
        refresh_token=refresh_raw,
        expires_in=settings.access_token_minutes * 60,
    )


async def log_activity(
    db: AsyncSession,
    action: str,
    *,
    user_id: str | None = None,
    device_id: str | None = None,
    detail: str = "",
    ip: str | None = None,
) -> None:
    db.add(ActivityLog(user_id=user_id, device_id=device_id, action=action, detail=detail[:2000], ip=ip))


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        telegram_linked=user.telegram_id is not None,
        telegram_username=user.telegram_username,
        notify_telegram=user.notify_telegram,
        notify_email=user.notify_email,
        locale=user.locale,
        created_at=user.created_at,
    )


def as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def iso(dt: datetime | None) -> str | None:
    value = as_utc(dt)
    return value.isoformat() if value else None


def to_dict(obj: Any, fields: list[str]) -> dict[str, Any]:
    return {f: getattr(obj, f) for f in fields}
