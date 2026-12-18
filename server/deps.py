"""Shared FastAPI dependencies."""
from __future__ import annotations

import hmac
from collections.abc import AsyncIterator

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import Settings
from .models import Device, User
from .security import decode_token, hash_token

bearer_scheme = HTTPBearer(auto_error=False)


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.session_factory() as session:
        yield session


def client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    if request.client:
        return request.client.host
    return None


async def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> User:
    if creds is None or not creds.credentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not_authenticated", headers={"WWW-Authenticate": "Bearer"})
    try:
        claims = decode_token(creds.credentials, settings.jwt_secret, "access")
    except ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_token")
    user = await db.get(User, claims.get("sub"))
    if user is None or claims.get("ver") != user.token_version:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_token")
    return user


async def get_current_device(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> Device:
    if creds is None or not creds.credentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "device_not_authenticated")
    device = (
        await db.execute(
            select(Device).where(Device.token_hash == hash_token(creds.credentials), Device.revoked_at.is_(None))
        )
    ).scalar_one_or_none()
    if device is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_device_token")
    return device


async def require_bot_secret(request: Request, settings: Settings = Depends(get_settings_dep)) -> None:
    supplied = request.headers.get("x-bot-secret", "")
    if not supplied or not hmac.compare_digest(supplied, settings.bot_api_secret):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_bot_secret")
