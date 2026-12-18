"""Public authentication endpoints."""
from __future__ import annotations

import uuid
from datetime import timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import Settings
from ..deps import bearer_scheme, client_ip, get_current_user, get_db, get_settings_dep
from ..models import AuthSession, OneTimeCode, User, utcnow
from ..schemas import BotLoginIn, LoginIn, RefreshIn, RegisterIn, TokenPair, UserOut
from ..security import decode_token, hash_password, hash_token, normalize_code, verify_password
from .service import issue_tokens, log_activity, user_out

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenPair, status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> TokenPair:
    email = body.email.strip().lower()
    existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "email_already_registered")
    user = User(
        id=uuid.uuid4().hex,
        email=email,
        password_hash=hash_password(body.password),
        display_name=body.display_name.strip() or "PCly user",
    )
    db.add(user)
    await db.flush()
    tokens = await issue_tokens(db, settings, user, request)
    await log_activity(db, "auth.register", user_id=user.id, ip=client_ip(request))
    await db.commit()
    return tokens


@router.post("/login", response_model=TokenPair)
async def login(
    body: LoginIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> TokenPair:
    email = body.email.strip().lower()
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
    tokens = await issue_tokens(db, settings, user, request)
    await log_activity(db, "auth.login", user_id=user.id, ip=client_ip(request))
    await db.commit()
    return tokens


@router.post("/refresh", response_model=TokenPair)
async def refresh(
    body: RefreshIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> TokenPair:
    session = (
        await db.execute(select(AuthSession).where(AuthSession.refresh_token_hash == hash_token(body.refresh_token)))
    ).scalar_one_or_none()
    now = utcnow()
    if session is None or session.revoked:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_refresh_token")
    expires = session.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= now:
        session.revoked = True
        await db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "refresh_token_expired")
    user = await db.get(User, session.user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_refresh_token")
    session.revoked = True
    tokens = await issue_tokens(db, settings, user, request)
    await db.commit()
    return tokens


@router.post("/logout")
async def logout(
    request: Request,
    creds=Depends(bearer_scheme),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    if creds is not None:
        try:
            claims = decode_token(creds.credentials, settings.jwt_secret, "access")
            sid = claims.get("sid")
            if sid:
                await db.execute(update(AuthSession).where(AuthSession.id == sid).values(revoked=True))
        except ValueError:
            pass
    await log_activity(db, "auth.logout", user_id=user.id, ip=client_ip(request))
    await db.commit()
    return {"ok": True}


@router.post("/bot-login", response_model=TokenPair)
async def bot_login(
    body: BotLoginIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> TokenPair:
    code_hash = hash_token(normalize_code(body.code))
    row = (
        await db.execute(
            select(OneTimeCode).where(
                OneTimeCode.purpose == "bot_login",
                OneTimeCode.code_hash == code_hash,
                OneTimeCode.used_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    now = utcnow()
    if row is None or row.user_id is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_code")
    expires = row.expires_at.replace(tzinfo=timezone.utc) if row.expires_at.tzinfo is None else row.expires_at
    if expires <= now:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "code_expired")
    user = await db.get(User, row.user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_code")
    row.used_at = now
    tokens = await issue_tokens(db, settings, user, request)
    await log_activity(db, "auth.bot_login", user_id=user.id, ip=client_ip(request))
    await db.commit()
    return tokens


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)) -> UserOut:
    return user_out(user)
