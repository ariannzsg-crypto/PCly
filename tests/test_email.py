"""Email delivery tests. Resend HTTP calls are mocked; no real mail is sent."""
from __future__ import annotations

import asyncio
import time

from fastapi.testclient import TestClient

from server.services import email as email_service


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_email_service_calls_resend(monkeypatch, settings):
    captured: dict = {}

    class FakeResponse:
        status_code = 200
        text = "{}"

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            captured.update(url=url, headers=headers, json=json)
            return FakeResponse()

    monkeypatch.setattr(email_service.httpx, "AsyncClient", FakeClient)
    settings.resend_api_key = "test-key"
    settings.email_enabled = True
    ok, error = asyncio.run(
        email_service.send_notification_email(settings, "owner@example.com", "CPU hot", "CPU is 95 C", "Rig")
    )
    assert ok is True and error is None
    assert captured["url"] == "https://api.resend.com/emails"
    assert captured["headers"]["Authorization"] == "Bearer test-key"
    assert captured["json"]["to"] == ["owner@example.com"]
    assert captured["json"]["from"] == settings.resend_from_email
    assert "CPU hot" in captured["json"]["subject"]
    assert "CPU is 95 C" in captured["json"]["html"]

    # Disabled email never calls the network.
    settings.email_enabled = False
    ok2, error2 = asyncio.run(email_service.send_email(settings, "owner@example.com", "x", "<p>x</p>"))
    assert ok2 is False and error2 == "email_disabled"


def test_account_test_email_endpoint(client: TestClient, monkeypatch):
    tokens = client.post(
        "/api/auth/register",
        json={"email": "owner@example.com", "password": "password-123", "display_name": "Owner"},
    ).json()
    assert client.get("/api/auth/me", headers=auth(tokens["access_token"])).json()["notify_email"] is True

    calls: list[dict] = []

    async def fake_send_email(settings, to, subject, html_body):
        calls.append({"to": to, "subject": subject})
        return True, None

    monkeypatch.setattr(email_service, "send_email", fake_send_email)
    res = client.post("/api/account/test-email", headers=auth(tokens["access_token"]))
    assert res.status_code == 200, res.text
    assert res.json() == {"ok": True, "error": None}
    assert calls and calls[0]["to"] == "owner@example.com"

    # The user can turn email alerts off.
    patched = client.patch("/api/account", headers=auth(tokens["access_token"]), json={"notify_email": False})
    assert patched.json()["notify_email"] is False


def test_notification_triggers_email_for_owner_only(client: TestClient, bot_headers, monkeypatch):
    from tests.test_core_flow import connect_device, link_telegram

    calls: list[dict] = []

    async def fake_send_notification_email(settings, to, title, body, device_name=None):
        calls.append({"to": to, "title": title, "body": body, "device": device_name})
        return True, None

    monkeypatch.setattr("server.realtime.routes.send_notification_email", fake_send_notification_email)

    alice = client.post(
        "/api/auth/register",
        json={"email": "alice@example.com", "password": "password-123", "display_name": "Alice"},
    ).json()
    bob = client.post(
        "/api/auth/register",
        json={"email": "bob@example.com", "password": "password-123", "display_name": "Bob"},
    ).json()
    link_telegram(client, bot_headers, alice["access_token"], 3001)
    device = connect_device(client, bot_headers, alice["access_token"], 3001, "Alice Rig")
    with client.websocket_connect("/ws/device") as dev_ws:
        dev_ws.send_json({"type": "auth", "token": device["device_token"]})
        assert dev_ws.receive_json()["type"] == "auth_ok"
        dev_ws.send_json(
            {
                "type": "notify",
                "notification": {"kind": "gpu_temp_high", "severity": "critical", "title": "GPU hot", "body": "GPU 96 C"},
            }
        )
        deadline = time.time() + 3
        while not calls and time.time() < deadline:
            time.sleep(0.05)
    assert len(calls) == 1
    assert calls[0]["to"] == "alice@example.com"
    assert calls[0]["device"] == "Alice Rig"
    assert calls[0]["title"] == "GPU hot"
    assert all(c["to"] != "bob@example.com" for c in calls)
    assert bob["access_token"]
