# PCly API Summary

Base URL: `http://<server>:8000`. JSON in and out unless noted.

## Auth

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/api/auth/register` | `{email, password, display_name}` → tokens |
| POST | `/api/auth/login` | `{email, password}` → tokens |
| POST | `/api/auth/refresh` | `{refresh_token}` → rotated tokens |
| POST | `/api/auth/logout` | revokes the refresh session |
| GET | `/api/auth/me` | current user |

## Account

| Method | Path | Notes |
| --- | --- | --- |
| PATCH | `/api/account` | display name, language, `notify_email` |
| POST | `/api/account/test-email` | sends a Resend test email to the user |
| POST | `/api/account/password` | change password |
| POST | `/api/account/link-code` | one-time code to link Telegram |
| GET | `/api/account/sessions` | active sessions |
| DELETE | `/api/account/sessions/{id}` | revoke one session |
| DELETE | `/api/account/sessions` | revoke other sessions |
| GET | `/api/account/activity` | activity log |

## Connection and devices

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/api/connect/requests` | desktop creates a request → `request_id`, `request_secret`, `request_code` |
| POST | `/api/connect/redeem` | `{code, request_id, request_secret}` → `device_id`, `device_token`, `device_name` |
| GET | `/api/devices` | list own devices |
| PATCH | `/api/devices/{id}` | rename |
| DELETE | `/api/devices/{id}` | revoke |
| POST | `/api/devices/{id}/commands` | `{action, payload}`; sensitive actions need `payload.confirm = true` |
| GET | `/api/devices/{id}/telemetry` | last cached telemetry |

## Notifications and files

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/api/notifications` | own notifications |
| POST | `/api/notifications/{id}/read` | mark one read |
| POST | `/api/notifications/read-all` | mark all read |
| POST | `/api/files/upload` | device token; queues a Telegram document |

## Internal bot (header `X-Bot-Secret`)

`/internal/bot/users/ensure`, `/link`, `/web-login`, `/connect-codes` (POST/GET), `/connect-codes/revoke`, `/requests`, `/requests/approve`, `/devices`, `/devices/revoke`, `/commands`, `/telemetry`, `/outbox`, `/outbox/{id}/file`, `/outbox/{id}/done`.

## WebSockets

- `GET /ws/device` — desktop agent. First message: `{"type":"auth","token":"pcly_dev_...","agent_version":"1.0.0"}`. Then telemetry, command results and notifications.
- `GET /ws/control?token=<access JWT>` — browser. Receives telemetry, device state and notifications for the token owner.

## Health

- `GET /api/health` → `{status:"ok", service:"pcly-core", online_devices}`
- `GET /api/info` → service version and public relay URL
