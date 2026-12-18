"""Account, session, link-code and activity endpoints for signed-in users."""
from __future__ import annotations

import uuid
from datetime import timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..authentication.service import issue_tokens, log_activity, user_out
from ..config import Settings
from ..deps import bearer_scheme, client_ip, get_current_user, get_db, get_settings_dep
from ..models import ActivityLog, AuthSession, OneTimeCode, User, utcnow
from ..schemas import (
    AccountPatch,
    ActivityOut,
    PasswordChangeIn,
    SessionOut,
    TokenPair,
    UserOut,
)
from ..security import create_token, generate_code, hash_password, hash_token, normalize_code, verify_password

router = APIRouter(prefix="/api/account", tags=["account"])


@router.patch("", response_model=UserOut)
async def patch_account(
    body: AccountPatch,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    if body.display_name is not None:
        user.display_name = body.display_name.strip() or user.display_name
    if body.locale is not None:
        user.locale = body.locale
    if body.notify_telegram is not None:
        user.notify_telegram = body.notify_telegram
    if body.notify_email is not None:
        user.notify_email = body.notify_email
    await db.commit()
    return user_out(user)


@router.post("/test-email")
async def send_test_email(
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    """Send a test alert email to the signed-in user's address through Resend."""
    if not user.email:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "no_email_on_account")
    from ..services.email import _render_notification_html, send_email

    ok, error = await send_email(
        settings,
        user.email,
        "PCly test email",
        _render_notification_html(
            "Test email",
            "Email alerts are connected to your PCly account.",
            None,
            settings.public_web_url,
        ),
    )
    return {"ok": ok, "error": error}


@router.post("/password", response_model=TokenPair)
async def change_password(
    body: PasswordChangeIn,
    request: Request,
    creds=Depends(bearer_scheme),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> TokenPair:
    if user.password_hash is not None:
        if not body.current_password or not verify_password(body.current_password, user.password_hash):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "current_password_wrong")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1
    await db.execute(update(AuthSession).where(AuthSession.user_id == user.id).values(revoked=True))
    tokens = await issue_tokens(db, settings, user, request)
    await log_activity(db, "account.password_changed", user_id=user.id, ip=client_ip(request))
    await db.commit()
    return tokens


@router.post("/link-code")
async def create_link_code(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    """Create a one-time code the user sends to the master bot as /link CODE."""
    code = generate_code(8, 4)
    now = utcnow()
    db.add(
        OneTimeCode(
            purpose="account_link",
            code_hash=hash_token(normalize_code(code)),
            user_id=user.id,
            expires_at=now + timedelta(seconds=settings.account_link_ttl_seconds),
        )
    )
    await db.commit()
    return {"code": code, "expires_at": (now + timedelta(seconds=settings.account_link_ttl_seconds)).isoformat()}


@router.get("/sessions", response_model=list[SessionOut])
async def list_sessions(
    creds=Depends(bearer_scheme),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> list[SessionOut]:
    current_sid = None
    if creds is not None:
        from ..security import decode_token

        try:
            current_sid = decode_token(creds.credentials, settings.jwt_secret, "access").get("sid")
        except ValueError:
            current_sid = None
    rows = (
        await db.execute(
            select(AuthSession)
            .where(AuthSession.user_id == user.id, AuthSession.revoked.is_(False))
            .order_by(AuthSession.created_at.desc())
        )
    ).scalars().all()
    now = utcnow()
    result = []
    for row in rows:
        expires = row.expires_at.replace(tzinfo=timezone.utc) if row.expires_at.tzinfo is None else row.expires_at
        if expires <= now:
            continue
        result.append(
            SessionOut(
                id=row.id,
                user_agent=row.user_agent,
                ip=row.ip,
                created_at=row.created_at,
                expires_at=row.expires_at,
                current=row.id == current_sid,
            )
        )
    return result


@router.delete("/sessions/{session_id}")
async def revoke_session(
    session_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        update(AuthSession)
        .where(AuthSession.id == session_id, AuthSession.user_id == user.id)
        .values(revoked=True)
    )
    if result.rowcount == 0:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "session_not_found")
    await log_activity(db, "account.session_revoked", user_id=user.id)
    await db.commit()
    return {"ok": True}


@router.delete("/sessions")
async def revoke_other_sessions(
    creds=Depends(bearer_scheme),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    current_sid = None
    if creds is not None:
        from ..security import decode_token

        try:
            current_sid = decode_token(creds.credentials, settings.jwt_secret, "access").get("sid")
        except ValueError:
            current_sid = None
    stmt = update(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked.is_(False))
    if current_sid:
        stmt = stmt.where(AuthSession.id != current_sid)
    await db.execute(stmt.values(revoked=True))
    await log_activity(db, "account.other_sessions_revoked", user_id=user.id)
    await db.commit()
    return {"ok": True}


@router.get("/activity", response_model=list[ActivityOut])
async def account_activity(
    limit: int = 50,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ActivityOut]:
    limit = max(1, min(limit, 200))
    rows = (
        await db.execute(
            select(ActivityLog).where(ActivityLog.user_id == user.id).order_by(ActivityLog.id.desc()).limit(limit)
        )
    ).scalars().all()
    return [
        ActivityOut(
            id=r.id, user_id=r.user_id, device_id=r.device_id, action=r.action, detail=r.detail, created_at=r.created_at
        )
        for r in rows
    ]
