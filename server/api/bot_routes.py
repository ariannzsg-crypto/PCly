"""Internal API used only by the PCly Master Bot process (shared-secret auth)."""
from __future__ import annotations

import uuid
from datetime import timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from shared.protocol import SENSITIVE_COMMANDS, validate_command

from ..authentication.service import log_activity
from ..config import Settings
from ..deps import get_db, get_settings_dep, require_bot_secret
from ..models import (
    ActivityLog,
    ConnectCode,
    ConnectRequest,
    Device,
    Notification,
    OneTimeCode,
    TelegramOutbox,
    User,
    utcnow,
)
from ..schemas import (
    BotCommandIn,
    BotDeviceIn,
    BotLinkIn,
    BotNotifyIn,
    BotOutboxDoneIn,
    BotRequestApproveIn,
    BotTelegramIdIn,
    BotUserIn,
)
from ..security import generate_code, hash_token, normalize_code

router = APIRouter(prefix="/internal/bot", tags=["bot-internal"], dependencies=[Depends(require_bot_secret)])


def _aware(dt):
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


async def _find_user(db: AsyncSession, telegram_id: int) -> User | None:
    return (await db.execute(select(User).where(User.telegram_id == telegram_id))).scalar_one_or_none()


async def _ensure_user(db: AsyncSession, telegram_id: int, username: str | None, first_name: str | None) -> tuple[User, bool]:
    user = await _find_user(db, telegram_id)
    if user is not None:
        if username and user.telegram_username != username:
            user.telegram_username = username
        return user, False
    display = (first_name or username or f"Telegram {telegram_id}").strip()[:120]
    user = User(
        id=uuid.uuid4().hex,
        email=None,
        password_hash=None,
        display_name=display,
        telegram_id=telegram_id,
        telegram_username=username,
        locale="fa",
    )
    db.add(user)
    await db.flush()
    await log_activity(db, "bot.user_registered", user_id=user.id, detail=f"telegram:{telegram_id}")
    return user, True


async def _require_user(db: AsyncSession, telegram_id: int) -> User:
    user = await _find_user(db, telegram_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user_not_registered")
    return user


async def _owned_device(db: AsyncSession, user_id: str, device_id: str) -> Device:
    device = await db.get(Device, device_id)
    if device is None or device.user_id != user_id or device.revoked_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device_not_found")
    return device


@router.post("/users/ensure")
async def ensure_bot_user(body: BotUserIn, db: AsyncSession = Depends(get_db)) -> dict:
    user, created = await _ensure_user(db, body.telegram_id, body.username, body.first_name)
    await db.commit()
    return {
        "user_id": user.id,
        "created": created,
        "display_name": user.display_name,
        "telegram_linked": True,
        "locale": user.locale,
        "notify_telegram": user.notify_telegram,
    }


@router.post("/link")
async def link_account(body: BotLinkIn, db: AsyncSession = Depends(get_db)) -> dict:
    """Attach a Telegram chat to a web account using the one-time link code from the web panel."""
    code = normalize_code(body.code)
    row = (
        await db.execute(
            select(OneTimeCode).where(
                OneTimeCode.purpose == "account_link",
                OneTimeCode.code_hash == hash_token(code),
                OneTimeCode.used_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    now = utcnow()
    if row is None or row.user_id is None or _aware(row.expires_at) <= now:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_or_expired_code")
    target = await db.get(User, row.user_id)
    if target is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_or_expired_code")
    if target.telegram_id == body.telegram_id:
        row.used_at = now
        await db.commit()
        return {"ok": True, "user_id": target.id, "display_name": target.display_name, "merged": False}

    existing = await _find_user(db, body.telegram_id)
    merged = False
    if existing is not None:
        if existing.email is not None or existing.password_hash is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "telegram_already_linked_to_another_account")
        # Merge the bot-only starter account into the web account.
        await db.execute(update(Device).where(Device.user_id == existing.id).values(user_id=target.id))
        await db.execute(update(Notification).where(Notification.user_id == existing.id).values(user_id=target.id))
        await db.execute(update(ConnectCode).where(ConnectCode.user_id == existing.id).values(user_id=target.id))
        await db.execute(update(ActivityLog).where(ActivityLog.user_id == existing.id).values(user_id=target.id))
        await db.execute(update(TelegramOutbox).where(TelegramOutbox.user_id == existing.id).values(user_id=target.id))
        await db.execute(update(OneTimeCode).where(OneTimeCode.user_id == existing.id).values(user_id=target.id))
        await db.flush()
        await db.delete(existing)
        await db.flush()
        merged = True
        target.telegram_username = existing.telegram_username
    target.telegram_id = body.telegram_id
    row.used_at = now
    await log_activity(db, "account.telegram_linked", user_id=target.id, detail=f"telegram:{body.telegram_id}")
    await db.commit()
    return {"ok": True, "user_id": target.id, "display_name": target.display_name, "merged": merged}


@router.post("/web-login")
async def create_web_login_code(
    body: BotTelegramIdIn,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    user = await _require_user(db, body.telegram_id)
    code = generate_code(8, 4)
    now = utcnow()
    ttl = settings.bot_login_code_ttl_seconds
    db.add(
        OneTimeCode(
            purpose="bot_login",
            code_hash=hash_token(normalize_code(code)),
            user_id=user.id,
            telegram_id=body.telegram_id,
            expires_at=now + timedelta(seconds=ttl),
        )
    )
    await log_activity(db, "bot.web_login_code", user_id=user.id)
    await db.commit()
    return {"code": code, "expires_in": ttl}


@router.post("/connect-codes")
async def create_connect_code(
    body: BotTelegramIdIn,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    user, _ = await _ensure_user(db, body.telegram_id, None, None)
    code = generate_code(12, 4)
    now = utcnow()
    expires = now + timedelta(seconds=settings.connect_code_ttl_seconds)
    row = ConnectCode(
        id=uuid.uuid4().hex,
        code_hash=hash_token(normalize_code(code)),
        code_hint=code[-4:],
        user_id=user.id,
        expires_at=expires,
    )
    db.add(row)
    await log_activity(db, "bot.connect_code_created", user_id=user.id)
    await db.commit()
    return {
        "id": row.id,
        "code": code,
        "expires_at": expires.isoformat(),
        "ttl_seconds": settings.connect_code_ttl_seconds,
    }


@router.get("/connect-codes")
async def list_connect_codes(telegram_id: int, db: AsyncSession = Depends(get_db)) -> list[dict]:
    user = await _find_user(db, telegram_id)
    if user is None:
        return []
    now = utcnow()
    rows = (
        await db.execute(
            select(ConnectCode)
            .where(ConnectCode.user_id == user.id, ConnectCode.used_at.is_(None), ConnectCode.revoked.is_(False))
            .order_by(ConnectCode.created_at.desc())
        )
    ).scalars().all()
    return [
        {
            "id": r.id,
            "code_hint": r.code_hint,
            "bound_request_id": r.bound_request_id,
            "expires_at": r.expires_at.isoformat(),
        }
        for r in rows
        if _aware(r.expires_at) > now
    ]


@router.post("/connect-codes/revoke")
async def revoke_connect_codes(body: BotTelegramIdIn, db: AsyncSession = Depends(get_db)) -> dict:
    user = await _require_user(db, body.telegram_id)
    result = await db.execute(
        update(ConnectCode)
        .where(
            ConnectCode.user_id == user.id,
            ConnectCode.used_at.is_(None),
            ConnectCode.revoked.is_(False),
        )
        .values(revoked=True)
    )
    await log_activity(db, "bot.connect_codes_revoked", user_id=user.id, detail=str(result.rowcount))
    await db.commit()
    return {"ok": True, "revoked": result.rowcount}


@router.get("/requests")
async def pending_requests(telegram_id: int, db: AsyncSession = Depends(get_db)) -> list[dict]:
    user = await _find_user(db, telegram_id)
    now = utcnow()
    rows = (
        await db.execute(
            select(ConnectRequest).where(ConnectRequest.status == "pending").order_by(ConnectRequest.created_at.desc())
        )
    ).scalars().all()
    result = []
    for r in rows:
        if _aware(r.expires_at) <= now:
            continue
        if user is not None and r.approved_user_id not in (None, user.id):
            continue
        result.append(
            {
                "id": r.id,
                "request_code": r.request_code,
                "machine_name": r.machine_name,
                "machine_code": r.machine_code,
                "os_info": r.os_info,
                "created_at": r.created_at.isoformat(),
                "expires_at": r.expires_at.isoformat(),
            }
        )
    return result


@router.post("/requests/approve")
async def approve_request(
    body: BotRequestApproveIn,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    user, _ = await _ensure_user(db, body.telegram_id, None, None)
    normalized = normalize_code(body.request_code)
    req = (
        await db.execute(select(ConnectRequest).where(ConnectRequest.request_code == normalized))
    ).scalar_one_or_none()
    now = utcnow()
    if req is None or req.status not in {"pending", "approved"} or _aware(req.expires_at) <= now:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "request_not_found_or_expired")
    if req.approved_user_id is not None and req.approved_user_id != user.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "request_approved_by_other_user")
    code = generate_code(12, 4)
    expires = now + timedelta(seconds=settings.connect_code_ttl_seconds)
    row = ConnectCode(
        id=uuid.uuid4().hex,
        code_hash=hash_token(normalize_code(code)),
        code_hint=code[-4:],
        user_id=user.id,
        bound_request_id=req.id,
        expires_at=expires,
    )
    req.status = "approved"
    req.approved_user_id = user.id
    req.expires_at = expires
    db.add(row)
    await log_activity(db, "bot.request_approved", user_id=user.id, detail=req.machine_name)
    await db.commit()
    return {
        "id": row.id,
        "code": code,
        "expires_at": expires.isoformat(),
        "ttl_seconds": settings.connect_code_ttl_seconds,
        "machine_name": req.machine_name,
    }


@router.get("/devices")
async def bot_list_devices(telegram_id: int, request: Request, db: AsyncSession = Depends(get_db)) -> list[dict]:
    user = await _find_user(db, telegram_id)
    if user is None:
        return []
    hub = request.app.state.hub
    rows = (
        await db.execute(
            select(Device).where(Device.user_id == user.id, Device.revoked_at.is_(None)).order_by(Device.created_at)
        )
    ).scalars().all()
    return [
        {
            "id": d.id,
            "name": d.name,
            "os_info": d.os_info,
            "online": hub.is_online(d.id),
            "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
            "created_at": d.created_at.isoformat(),
        }
        for d in rows
    ]


@router.post("/devices/revoke")
async def bot_revoke_device(body: BotDeviceIn, request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    user = await _require_user(db, body.telegram_id)
    device = await _owned_device(db, user.id, body.device_id)
    device.revoked_at = utcnow()
    await log_activity(db, "bot.device_revoked", user_id=user.id, device_id=device.id, detail=device.name)
    await db.commit()
    hub = request.app.state.hub
    await hub.drop_device(device.id, "revoked")
    await hub.broadcast_user(user.id, {"type": "device_status", "device_id": device.id, "online": False})
    return {"ok": True}


@router.post("/commands")
async def bot_command(
    body: BotCommandIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    user = await _require_user(db, body.telegram_id)
    device = await _owned_device(db, user.id, body.device_id)
    error = validate_command(body.action, body.payload)
    if error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, error)
    hub = request.app.state.hub
    if not hub.is_online(device.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "device_offline")
    result = await hub.send_command(device.id, body.action, body.payload, timeout=settings.command_timeout_seconds)
    if body.action in SENSITIVE_COMMANDS:
        detail = f"{body.action} {body.payload.get('action', '')}".strip()
        await log_activity(db, "device.command", user_id=user.id, device_id=device.id, detail=detail)
        await db.commit()
    return result


@router.get("/telemetry")
async def bot_telemetry(telegram_id: int, device_id: str, request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    user = await _find_user(db, telegram_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user_not_registered")
    device = await _owned_device(db, user.id, device_id)
    hub = request.app.state.hub
    data, at = hub.get_telemetry(device.id)
    return {"online": hub.is_online(device.id), "telemetry": data, "at": at}


@router.get("/outbox")
async def outbox_pending(limit: int = 20, db: AsyncSession = Depends(get_db)) -> list[dict]:
    limit = max(1, min(limit, 100))
    rows = (
        await db.execute(
            select(TelegramOutbox).where(TelegramOutbox.sent_at.is_(None)).order_by(TelegramOutbox.id).limit(limit)
        )
    ).scalars().all()
    return [
        {
            "id": r.id,
            "chat_id": r.chat_id,
            "kind": r.kind,
            "text": r.text,
            "file_name": r.file_name,
            "has_file": bool(r.file_path),
        }
        for r in rows
    ]


@router.get("/outbox/{item_id}/file")
async def outbox_file(item_id: int, db: AsyncSession = Depends(get_db)) -> FileResponse:
    item = await db.get(TelegramOutbox, item_id)
    if item is None or not item.file_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "file_not_found")
    path = Path(item.file_path)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "file_not_found")
    return FileResponse(path, filename=item.file_name or path.name)


@router.post("/outbox/{item_id}/done")
async def outbox_done(item_id: int, body: BotOutboxDoneIn, db: AsyncSession = Depends(get_db)) -> dict:
    item = await db.get(TelegramOutbox, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "outbox_item_not_found")
    if body.ok:
        item.sent_at = utcnow()
        item.error = None
    else:
        item.error = (body.error or "send_failed")[:2000]
        # Move failed items out of the queue after recording the error.
        item.sent_at = utcnow()
    await db.commit()
    return {"ok": True}


@router.post("/notify")
async def bot_queue_message(body: BotNotifyIn, db: AsyncSession = Depends(get_db)) -> dict:
    user = await _find_user(db, body.telegram_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user_not_registered")
    db.add(TelegramOutbox(chat_id=body.telegram_id, user_id=user.id, kind="message", text=body.text[:4000]))
    await db.commit()
    return {"ok": True}


@router.get("/activity")
async def bot_activity(telegram_id: int, limit: int = 20, db: AsyncSession = Depends(get_db)) -> list[dict]:
    user = await _find_user(db, telegram_id)
    if user is None:
        return []
    limit = max(1, min(limit, 100))
    rows = (
        await db.execute(
            select(ActivityLog).where(ActivityLog.user_id == user.id).order_by(ActivityLog.id.desc()).limit(limit)
        )
    ).scalars().all()
    return [
        {"id": r.id, "action": r.action, "detail": r.detail, "device_id": r.device_id, "created_at": r.created_at.isoformat()}
        for r in rows
    ]
