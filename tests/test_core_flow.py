"""End-to-end checks for accounts, connection codes, device auth and isolation."""
from __future__ import annotations

import threading

from fastapi.testclient import TestClient


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def register(client: TestClient, email: str, name: str = "User") -> dict:
    res = client.post("/api/auth/register", json={"email": email, "password": "password-123", "display_name": name})
    assert res.status_code == 201, res.text
    return res.json()


def new_request(client: TestClient, name: str = "Test PC") -> dict:
    res = client.post(
        "/api/connect/requests",
        json={"machine_code": f"machine-{name}", "machine_name": name, "os_info": "Windows 11"},
    )
    assert res.status_code == 201, res.text
    return res.json()


def link_telegram(client: TestClient, bot_headers: dict, access: str, telegram_id: int) -> None:
    code = client.post("/api/account/link-code", headers=auth(access)).json()["code"]
    res = client.post("/internal/bot/link", headers=bot_headers, json={"telegram_id": telegram_id, "code": code})
    assert res.status_code == 200, res.text
    assert res.json()["ok"] is True


def bot_code(client: TestClient, bot_headers: dict, telegram_id: int) -> str:
    res = client.post("/internal/bot/connect-codes", headers=bot_headers, json={"telegram_id": telegram_id})
    assert res.status_code == 200, res.text
    return res.json()["code"]


def connect_device(client: TestClient, bot_headers: dict, access: str, telegram_id: int, name: str = "Test PC") -> dict:
    req = new_request(client, name)
    code = bot_code(client, bot_headers, telegram_id)
    res = client.post(
        "/api/connect/redeem",
        json={"code": code, "request_id": req["request_id"], "request_secret": req["request_secret"]},
    )
    assert res.status_code == 200, res.text
    return res.json()


def test_health_and_auth_flow(client: TestClient):
    assert client.get("/api/health").json()["status"] == "ok"
    tokens = register(client, "alice@example.com", "Alice")
    me = client.get("/api/auth/me", headers=auth(tokens["access_token"]))
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"
    assert me.json()["telegram_linked"] is False

    # Duplicate registration and wrong password are rejected.
    dup = client.post("/api/auth/register", json={"email": "alice@example.com", "password": "password-123"})
    assert dup.status_code == 409
    bad = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "wrong-password"})
    assert bad.status_code == 401

    # Refresh rotates the token and invalidates the old refresh token.
    refreshed = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200, refreshed.text
    again = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert again.status_code == 401


def test_connect_code_lifecycle_and_limits(client: TestClient, bot_headers: dict):
    alice = register(client, "alice2@example.com", "Alice")
    link_telegram(client, bot_headers, alice["access_token"], 1001)

    req = new_request(client, "Alice PC")
    other_req = new_request(client, "Other PC")
    code = bot_code(client, bot_headers, 1001)

    # A caller without the installation's private request secret cannot redeem the code.
    mismatch = client.post(
        "/api/connect/redeem",
        json={"code": code, "request_id": other_req["request_id"], "request_secret": "wrong-secret"},
    )
    assert mismatch.status_code == 400
    assert mismatch.json()["detail"] == "request_mismatch_or_expired"

    ok = client.post(
        "/api/connect/redeem",
        json={"code": code, "request_id": req["request_id"], "request_secret": req["request_secret"]},
    )
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["device_token"].startswith("pcly_dev_")
    assert body["device_name"] == "Alice PC"

    # One-time: the same code cannot be used again.
    reuse = client.post(
        "/api/connect/redeem",
        json={"code": code, "request_id": req["request_id"], "request_secret": req["request_secret"]},
    )
    assert reuse.status_code == 400
    assert reuse.json()["detail"] == "code_already_used"

    # Attempt limit blocks brute force on a short code.
    limited_code = bot_code(client, bot_headers, 1001)
    for _ in range(5):
        res = client.post(
            "/api/connect/redeem",
            json={"code": limited_code, "request_id": other_req["request_id"], "request_secret": "wrong"},
        )
        assert res.status_code == 400
    blocked = client.post(
        "/api/connect/redeem",
        json={"code": limited_code, "request_id": req["request_id"], "request_secret": req["request_secret"]},
    )
    assert blocked.status_code == 429

    # Revoked codes cannot be used.
    another = bot_code(client, bot_headers, 1001)
    revoke = client.post("/internal/bot/connect-codes/revoke", headers=bot_headers, json={"telegram_id": 1001})
    assert revoke.status_code == 200
    fresh_req = new_request(client, "Fresh PC")
    res = client.post(
        "/api/connect/redeem",
        json={"code": another, "request_id": fresh_req["request_id"], "request_secret": fresh_req["request_secret"]},
    )
    assert res.status_code == 400
    assert res.json()["detail"] == "code_revoked"


def test_bot_approves_request_code(client: TestClient, bot_headers: dict):
    alice = register(client, "alice3@example.com", "Alice")
    link_telegram(client, bot_headers, alice["access_token"], 1003)
    req = new_request(client, "Approved PC")

    pending = client.get("/internal/bot/requests", headers=bot_headers, params={"telegram_id": 1003}).json()
    assert any(r["request_code"] == req["request_code"] for r in pending)

    approved = client.post(
        "/internal/bot/requests/approve",
        headers=bot_headers,
        json={"telegram_id": 1003, "request_code": req["request_code"].lower()},
    )
    assert approved.status_code == 200, approved.text
    code = approved.json()["code"]

    redeemed = client.post(
        "/api/connect/redeem",
        json={"code": code, "request_id": req["request_id"], "request_secret": req["request_secret"]},
    )
    assert redeemed.status_code == 200, redeemed.text


def test_device_isolation_realtime_and_revoke(client: TestClient, bot_headers: dict):
    alice = register(client, "alice4@example.com", "Alice")
    bob = register(client, "bob4@example.com", "Bob")
    link_telegram(client, bot_headers, alice["access_token"], 1004)
    link_telegram(client, bot_headers, bob["access_token"], 1005)

    device = connect_device(client, bot_headers, alice["access_token"], 1004, "Alice Rig")
    device_id = device["device_id"]
    device_token = device["device_token"]

    # Bob cannot see, rename, command or revoke Alice's device.
    assert client.get(f"/api/devices/{device_id}", headers=auth(bob["access_token"])).status_code == 404
    assert client.patch(f"/api/devices/{device_id}", headers=auth(bob["access_token"]), json={"name": "x"}).status_code == 404
    assert (
        client.post(
            f"/api/devices/{device_id}/commands",
            headers=auth(bob["access_token"]),
            json={"action": "agent.ping", "payload": {}},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/devices/{device_id}", headers=auth(bob["access_token"])).status_code == 404

    # Bob's bot API calls cannot touch Alice's device either.
    assert (
        client.post(
            "/internal/bot/commands",
            headers=bot_headers,
            json={"telegram_id": 1005, "device_id": device_id, "action": "agent.ping", "payload": {}},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/internal/bot/devices/revoke",
            headers=bot_headers,
            json={"telegram_id": 1005, "device_id": device_id},
        ).status_code
        == 404
    )

    # Missing bot secret is rejected.
    assert client.get("/internal/bot/devices", params={"telegram_id": 1004}).status_code == 401

    with client.websocket_connect(f"/ws/control?token={alice['access_token']}") as alice_ctrl:
        snapshot = alice_ctrl.receive_json()
        assert snapshot["type"] == "snapshot"
        with client.websocket_connect(f"/ws/control?token={bob['access_token']}") as bob_ctrl:
            assert bob_ctrl.receive_json()["type"] == "snapshot"

            with client.websocket_connect("/ws/device") as dev_ws:
                dev_ws.send_json({"type": "auth", "token": device_token})
                auth_ok = dev_ws.receive_json()
                assert auth_ok["type"] == "auth_ok"
                assert auth_ok["device_id"] == device_id

                status = alice_ctrl.receive_json()
                assert status == {"type": "device_status", "device_id": device_id, "online": True}

                dev_ws.send_json({"type": "telemetry", "data": {"cpu_usage": 12.5, "gpu_temp": None}})
                telemetry = alice_ctrl.receive_json()
                assert telemetry["type"] == "telemetry"
                assert telemetry["data"]["cpu_usage"] == 12.5
                assert telemetry["data"]["gpu_temp"] is None

                # Command from Alice reaches the device and its result comes back.
                result_box: dict = {}

                def run_command():
                    res = client.post(
                        f"/api/devices/{device_id}/commands",
                        headers=auth(alice["access_token"]),
                        json={"action": "agent.ping", "payload": {}},
                    )
                    result_box["status"] = res.status_code
                    result_box["body"] = res.json()

                thread = threading.Thread(target=run_command)
                thread.start()
                command = dev_ws.receive_json()
                assert command["type"] == "command"
                assert command["action"] == "agent.ping"
                dev_ws.send_json({"type": "result", "id": command["id"], "ok": True, "data": {"pong": True}})
                thread.join(timeout=10)
                assert result_box["status"] == 200, result_box
                assert result_box["body"]["ok"] is True
                assert result_box["body"]["data"] == {"pong": True}

                # Sensitive operations need explicit confirmation (checked before sending).
                unconfirmed = client.post(
                    f"/api/devices/{device_id}/commands",
                    headers=auth(alice["access_token"]),
                    json={"action": "windows.power", "payload": {"action": "shutdown"}},
                )
                assert unconfirmed.status_code == 400
                assert unconfirmed.json()["detail"] == "confirmation_required"

                # Unknown actions are rejected.
                unknown = client.post(
                    f"/api/devices/{device_id}/commands",
                    headers=auth(alice["access_token"]),
                    json={"action": "gpu.overclock", "payload": {"confirm": True}},
                )
                assert unknown.status_code == 400

                # A notification is stored for Alice and queued for Telegram.
                dev_ws.send_json(
                    {
                        "type": "notify",
                        "notification": {
                            "kind": "cpu_temp_high",
                            "severity": "warning",
                            "title": "CPU hot",
                            "body": "CPU temperature is 95 C",
                        },
                    }
                )
                # The command result is also pushed to the browser channel first.
                result_msg = alice_ctrl.receive_json()
                assert result_msg["type"] == "result"
                assert result_msg["ok"] is True

                note_msg = alice_ctrl.receive_json()
                assert note_msg["type"] == "notification"
                assert note_msg["notification"]["kind"] == "cpu_temp_high"

                notes = client.get("/api/notifications", headers=auth(alice["access_token"])).json()
                assert len(notes) == 1
                assert client.get("/api/notifications", headers=auth(bob["access_token"])).json() == []

                outbox = client.get("/internal/bot/outbox", headers=bot_headers).json()
                assert any(item["chat_id"] == 1004 and "CPU hot" in item["text"] for item in outbox)

            # Device socket closed: Alice sees the offline event.
            offline = alice_ctrl.receive_json()
            assert offline == {"type": "device_status", "device_id": device_id, "online": False}

            # Revoking the device invalidates its credential immediately.
            revoked = client.delete(f"/api/devices/{device_id}", headers=auth(alice["access_token"]))
            assert revoked.status_code == 200
            assert client.get("/api/devices", headers=auth(alice["access_token"])).json() == []

    with client.websocket_connect("/ws/device") as dev_ws2:
        dev_ws2.send_json({"type": "auth", "token": device_token})
        denied = dev_ws2.receive_json()
        assert denied["type"] == "auth_error"
        assert denied["error"] == "invalid_device_token"


def test_bot_web_login_and_account_linking(client: TestClient, bot_headers: dict):
    # Telegram-first user gets an account through the master bot and a one-time web login code.
    ensured = client.post("/internal/bot/users/ensure", headers=bot_headers, json={"telegram_id": 2001, "first_name": "Sara"})
    assert ensured.status_code == 200 and ensured.json()["created"] is True

    login_code = client.post("/internal/bot/web-login", headers=bot_headers, json={"telegram_id": 2001}).json()["code"]
    tokens = client.post("/api/auth/bot-login", json={"code": login_code})
    assert tokens.status_code == 200, tokens.text
    access = tokens.json()["access_token"]
    me = client.get("/api/auth/me", headers=auth(access)).json()
    assert me["telegram_linked"] is True and me["display_name"] == "Sara"

    # The login code is one-time.
    assert client.post("/api/auth/bot-login", json={"code": login_code}).status_code == 401

    # Web-first user creates an account, links Telegram, and the bot-only starter account is merged.
    web = register(client, "sara-web@example.com", "Sara Web")
    link_telegram(client, bot_headers, web["access_token"], 2002)
    code = client.post("/api/account/link-code", headers=auth(web["access_token"])).json()["code"]
    web_id = client.get("/api/auth/me", headers=auth(web["access_token"])).json()["id"]
    merged = client.post("/internal/bot/link", headers=bot_headers, json={"telegram_id": 2001, "code": code})
    assert merged.status_code == 200, merged.text
    assert merged.json()["merged"] is True
    assert merged.json()["user_id"] == web_id


def test_device_upload_requires_linked_telegram(client: TestClient, bot_headers: dict):
    alice = register(client, "alice5@example.com", "Alice")
    link_telegram(client, bot_headers, alice["access_token"], 1006)
    device = connect_device(client, bot_headers, alice["access_token"], 1006, "Upload PC")

    res = client.post(
        "/api/files/upload",
        headers=auth(device["device_token"]),
        files={"file": ("clip.mp4", b"fake-video-bytes", "video/mp4")},
        data={"caption": "Clip"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["ok"] is True
    outbox = client.get("/internal/bot/outbox", headers=bot_headers).json()
    item = next(i for i in outbox if i["kind"] == "document" and i["file_name"] == "clip.mp4")
    downloaded = client.get(f"/internal/bot/outbox/{item['id']}/file", headers=bot_headers)
    assert downloaded.status_code == 200
    assert downloaded.content == b"fake-video-bytes"
    done = client.post(f"/internal/bot/outbox/{item['id']}/done", headers=bot_headers, json={"ok": True})
    assert done.status_code == 200
    # Device tokens cannot call user APIs.
    assert client.get("/api/devices", headers=auth(device["device_token"])).status_code == 401
