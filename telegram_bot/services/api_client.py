"""Async client for the PCly Core internal bot API and the Telegram outbox."""
from __future__ import annotations

from typing import Any

import httpx


class ApiError(Exception):
    def __init__(self, code: str, status_code: int = 0) -> None:
        super().__init__(code)
        self.code = code
        self.status_code = status_code


class PclyApi:
    def __init__(self, base_url: str, bot_secret: str, *, client: httpx.AsyncClient | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=self.base_url,
            headers={"X-Bot-Secret": bot_secret},
            timeout=httpx.Timeout(40.0, connect=10.0),
        )
        if client is not None:
            client.headers["X-Bot-Secret"] = bot_secret

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _request(self, method: str, path: str, *, json: dict | None = None, params: dict | None = None) -> Any:
        try:
            response = await self._client.request(method, path, json=json, params=params)
        except httpx.HTTPError:
            raise ApiError("server_unreachable")
        if response.status_code >= 400:
            code = "request_failed"
            try:
                detail = response.json().get("detail")
                if isinstance(detail, str):
                    code = detail
                elif isinstance(detail, list) and detail:
                    code = "invalid_payload"
            except ValueError:
                pass
            if response.status_code == 429:
                code = "rate_limited"
            raise ApiError(code, response.status_code)
        try:
            return response.json()
        except ValueError:
            return None

    # ---------- accounts ----------
    async def ensure_user(self, telegram_id: int, username: str | None, first_name: str | None) -> dict[str, Any]:
        return await self._request(
            "POST", "/internal/bot/users/ensure",
            json={"telegram_id": telegram_id, "username": username, "first_name": first_name},
        )

    async def link(self, telegram_id: int, code: str) -> dict[str, Any]:
        return await self._request("POST", "/internal/bot/link", json={"telegram_id": telegram_id, "code": code})

    async def web_login(self, telegram_id: int) -> dict[str, Any]:
        return await self._request("POST", "/internal/bot/web-login", json={"telegram_id": telegram_id})

    # ---------- connection codes ----------
    async def create_connect_code(self, telegram_id: int) -> dict[str, Any]:
        return await self._request("POST", "/internal/bot/connect-codes", json={"telegram_id": telegram_id})

    async def list_codes(self, telegram_id: int) -> list[dict[str, Any]]:
        return await self._request("GET", "/internal/bot/connect-codes", params={"telegram_id": telegram_id})

    async def revoke_codes(self, telegram_id: int) -> dict[str, Any]:
        return await self._request("POST", "/internal/bot/connect-codes/revoke", json={"telegram_id": telegram_id})

    async def pending_requests(self, telegram_id: int) -> list[dict[str, Any]]:
        return await self._request("GET", "/internal/bot/requests", params={"telegram_id": telegram_id})

    async def approve_request(self, telegram_id: int, request_code: str) -> dict[str, Any]:
        return await self._request(
            "POST", "/internal/bot/requests/approve", json={"telegram_id": telegram_id, "request_code": request_code}
        )

    # ---------- devices ----------
    async def list_devices(self, telegram_id: int) -> list[dict[str, Any]]:
        return await self._request("GET", "/internal/bot/devices", params={"telegram_id": telegram_id})

    async def revoke_device(self, telegram_id: int, device_id: str) -> dict[str, Any]:
        return await self._request(
            "POST", "/internal/bot/devices/revoke", json={"telegram_id": telegram_id, "device_id": device_id}
        )

    async def command(self, telegram_id: int, device_id: str, action: str, payload: dict | None = None) -> dict[str, Any]:
        result = await self._request(
            "POST",
            "/internal/bot/commands",
            json={"telegram_id": telegram_id, "device_id": device_id, "action": action, "payload": payload or {}},
        )
        if not isinstance(result, dict) or not result.get("ok"):
            raise ApiError(str((result or {}).get("error") or "command_failed"))
        return result.get("data") or {}

    async def telemetry(self, telegram_id: int, device_id: str) -> dict[str, Any]:
        return await self._request("GET", "/internal/bot/telemetry", params={"telegram_id": telegram_id, "device_id": device_id})

    # ---------- outbox ----------
    async def outbox(self, limit: int = 20) -> list[dict[str, Any]]:
        return await self._request("GET", "/internal/bot/outbox", params={"limit": limit})

    async def download_outbox_file(self, item_id: int) -> bytes:
        try:
            response = await self._client.get(f"/internal/bot/outbox/{item_id}/file")
        except httpx.HTTPError:
            raise ApiError("server_unreachable")
        if response.status_code >= 400:
            raise ApiError("file_not_found", response.status_code)
        return response.content

    async def outbox_done(self, item_id: int, ok: bool, error: str | None = None) -> None:
        await self._request("POST", f"/internal/bot/outbox/{item_id}/done", json={"ok": ok, "error": error})

    async def notify(self, telegram_id: int, text: str) -> None:
        await self._request("POST", "/internal/bot/notify", json={"telegram_id": telegram_id, "text": text})

    async def activity(self, telegram_id: int, limit: int = 20) -> list[dict[str, Any]]:
        return await self._request("GET", "/internal/bot/activity", params={"telegram_id": telegram_id, "limit": limit})
