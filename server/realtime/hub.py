"""Realtime hub: authenticated device sockets, browser push sockets and command routing."""
from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any

from fastapi import WebSocket


class Hub:
    def __init__(self) -> None:
        self._devices: dict[str, WebSocket] = {}
        self._web: dict[str, set[WebSocket]] = {}
        self._telemetry: dict[str, dict[str, Any]] = {}
        self._telemetry_at: dict[str, float] = {}
        self._pending: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._pending_device: dict[str, str] = {}

    # ---------- device sockets ----------
    def is_online(self, device_id: str) -> bool:
        return device_id in self._devices

    def online_device_ids(self) -> set[str]:
        return set(self._devices)

    async def connect_device(self, device_id: str, ws: WebSocket) -> None:
        old = self._devices.get(device_id)
        self._devices[device_id] = ws
        if old is not None and old is not ws:
            try:
                await old.close(code=4000, reason="replaced by new connection")
            except Exception:
                pass

    async def disconnect_device(self, device_id: str, ws: WebSocket | None = None) -> bool:
        current = self._devices.get(device_id)
        if current is None:
            return False
        if ws is not None and current is not ws:
            return False
        self._devices.pop(device_id, None)
        self.fail_device_commands(device_id, "device_disconnected")
        return True

    async def drop_device(self, device_id: str, reason: str = "revoked") -> None:
        ws = self._devices.pop(device_id, None)
        self.fail_device_commands(device_id, reason)
        if ws is not None:
            try:
                await ws.close(code=4003, reason=reason)
            except Exception:
                pass

    def set_telemetry(self, device_id: str, data: dict[str, Any]) -> None:
        self._telemetry[device_id] = data
        self._telemetry_at[device_id] = time.time()

    def get_telemetry(self, device_id: str) -> tuple[dict[str, Any] | None, float | None]:
        return self._telemetry.get(device_id), self._telemetry_at.get(device_id)

    # ---------- browser sockets ----------
    async def register_web(self, user_id: str, ws: WebSocket) -> None:
        self._web.setdefault(user_id, set()).add(ws)

    async def unregister_web(self, user_id: str, ws: WebSocket) -> None:
        sockets = self._web.get(user_id)
        if sockets is not None:
            sockets.discard(ws)
            if not sockets:
                self._web.pop(user_id, None)

    async def broadcast_user(self, user_id: str, message: dict[str, Any]) -> None:
        sockets = list(self._web.get(user_id, ()))
        if not sockets:
            return
        dead: list[WebSocket] = []
        for ws in sockets:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.unregister_web(user_id, ws)

    # ---------- command routing ----------
    async def send_command(
        self, device_id: str, action: str, payload: dict[str, Any] | None = None, timeout: float = 25.0
    ) -> dict[str, Any]:
        ws = self._devices.get(device_id)
        if ws is None:
            return {"ok": False, "error": "device_offline"}
        cmd_id = uuid.uuid4().hex
        loop = asyncio.get_running_loop()
        future: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._pending[cmd_id] = future
        self._pending_device[cmd_id] = device_id
        try:
            await ws.send_json({"type": "command", "id": cmd_id, "action": action, "payload": payload or {}})
        except Exception:
            self._pending.pop(cmd_id, None)
            self._pending_device.pop(cmd_id, None)
            return {"ok": False, "error": "device_unreachable"}
        try:
            return await asyncio.wait_for(future, timeout=timeout)
        except asyncio.TimeoutError:
            return {"ok": False, "error": "timeout"}
        finally:
            self._pending.pop(cmd_id, None)
            self._pending_device.pop(cmd_id, None)

    def resolve_result(self, cmd_id: str | None, result: dict[str, Any]) -> None:
        if not cmd_id:
            return
        future = self._pending.get(cmd_id)
        if future is not None and not future.done():
            future.set_result(result)

    def fail_device_commands(self, device_id: str, reason: str) -> None:
        for cmd_id, owner in list(self._pending_device.items()):
            if owner != device_id:
                continue
            future = self._pending.get(cmd_id)
            if future is not None and not future.done():
                future.set_result({"ok": False, "error": reason})
