"""WebSocket endpoints: device relay and browser push channel."""
from __future__ import annotations

import asyncio
import uuid

import anyio
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from ..models import Device, Notification, TelegramOutbox, User, utcnow
from ..security import decode_token, hash_token
from ..services.email import send_notification_email

router = APIRouter(tags=["realtime"])
SEVERITIES = {"info", "warning", "critical"}


@router.websocket("/ws/device")
async def device_socket(websocket: WebSocket) -> None:
    app = websocket.app
    hub = app.state.hub
    settings = app.state.settings
    factory = app.state.session_factory

    await websocket.accept()
    try:
        auth = await asyncio.wait_for(websocket.receive_json(), timeout=10)
    except Exception:
        await websocket.close(code=4401, reason="authentication_required")
        return
    if not isinstance(auth, dict) or auth.get("type") != "auth" or not auth.get("token"):
        await websocket.send_json({"type": "auth_error", "error": "authentication_required"})
        await websocket.close(code=4401)
        return

    async with factory() as db:
        device = (
            await db.execute(
                select(Device).where(
                    Device.token_hash == hash_token(str(auth["token"])),
                    Device.revoked_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if device is None:
            await websocket.send_json({"type": "auth_error", "error": "invalid_device_token"})
            await websocket.close(code=4401)
            return
        device_id = device.id
        user_id = device.user_id
        device.last_seen_at = utcnow()
        if isinstance(auth.get("agent_version"), str):
            device.agent_version = auth["agent_version"][:32]
        await db.commit()

    await hub.connect_device(device_id, websocket)
    await websocket.send_json({"type": "auth_ok", "device_id": device_id, "user_id": user_id})
    await hub.broadcast_user(user_id, {"type": "device_status", "device_id": device_id, "online": True})

    try:
        while True:
            msg = await websocket.receive_json()
            if not isinstance(msg, dict):
                continue
            mtype = msg.get("type")
            if mtype == "telemetry" and isinstance(msg.get("data"), dict):
                data = msg["data"]
                hub.set_telemetry(device_id, data)
                await hub.broadcast_user(user_id, {"type": "telemetry", "device_id": device_id, "data": data})
            elif mtype == "result":
                result = {"ok": bool(msg.get("ok")), "data": msg.get("data"), "error": msg.get("error")}
                hub.resolve_result(msg.get("id"), result)
                await hub.broadcast_user(
                    user_id, {"type": "result", "id": msg.get("id"), "device_id": device_id, **result}
                )
            elif mtype == "notify":
                note = msg.get("notification") if isinstance(msg.get("notification"), dict) else {}
                kind = str(note.get("kind") or "info")[:48]
                severity = str(note.get("severity") or "info")
                if severity not in SEVERITIES:
                    severity = "info"
                title = str(note.get("title") or kind)[:200]
                body = str(note.get("body") or "")[:2000]
                note_id = uuid.uuid4().hex
                created = utcnow()
                email_to: str | None = None
                device_name: str | None = None
                async with factory() as db:
                    db.add(
                        Notification(
                            id=note_id,
                            user_id=user_id,
                            device_id=device_id,
                            kind=kind,
                            severity=severity,
                            title=title,
                            body=body,
                            created_at=created,
                        )
                    )
                    user = await db.get(User, user_id)
                    device_row = await db.get(Device, device_id)
                    device_name = device_row.name if device_row else "PCly device"
                    if user is not None and user.telegram_id is not None and user.notify_telegram:
                        icon = {"warning": "⚠️", "critical": "🚨", "info": "🔔"}.get(severity, "🔔")
                        db.add(
                            TelegramOutbox(
                                chat_id=user.telegram_id,
                                user_id=user_id,
                                kind="message",
                                text=f"{icon} {title}\n{body}\n— {device_name}",
                            )
                        )
                    if user is not None and user.email and user.notify_email:
                        email_to = user.email
                    await db.commit()
                if email_to and settings.email_enabled:
                    asyncio.create_task(send_notification_email(settings, email_to, title, body, device_name))
                await hub.broadcast_user(
                    user_id,
                    {
                        "type": "notification",
                        "notification": {
                            "id": note_id,
                            "device_id": device_id,
                            "kind": kind,
                            "severity": severity,
                            "title": title,
                            "body": body,
                            "created_at": created.isoformat(),
                            "read_at": None,
                        },
                    },
                )
            elif mtype == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        # Shield cleanup so an offline event is still broadcast if the task is cancelled.
        with anyio.CancelScope(shield=True):
            removed = await hub.disconnect_device(device_id, websocket)
            if removed:
                await hub.broadcast_user(user_id, {"type": "device_status", "device_id": device_id, "online": False})
            try:
                async with factory() as db:
                    device_row = await db.get(Device, device_id)
                    if device_row is not None:
                        device_row.last_seen_at = utcnow()
                        await db.commit()
            except Exception:
                pass


@router.websocket("/ws/control")
async def control_socket(websocket: WebSocket, token: str = Query(default="")) -> None:
    app = websocket.app
    hub = app.state.hub
    settings = app.state.settings
    factory = app.state.session_factory

    try:
        claims = decode_token(token, settings.jwt_secret, "access")
    except ValueError:
        await websocket.close(code=4401, reason="invalid_token")
        return

    async with factory() as db:
        user = await db.get(User, claims.get("sub"))
        if user is None or claims.get("ver") != user.token_version:
            await websocket.close(code=4401, reason="invalid_token")
            return
        user_id = user.id
        devices = (
            await db.execute(select(Device).where(Device.user_id == user_id, Device.revoked_at.is_(None)))
        ).scalars().all()
        snapshot = [
            {
                "device_id": d.id,
                "online": hub.is_online(d.id),
                "telemetry": hub.get_telemetry(d.id)[0],
            }
            for d in devices
        ]

    await websocket.accept()
    await hub.register_web(user_id, websocket)
    try:
        await websocket.send_json({"type": "snapshot", "devices": snapshot})
        while True:
            msg = await websocket.receive_json()
            if isinstance(msg, dict) and msg.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        await hub.unregister_web(user_id, websocket)
