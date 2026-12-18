# PCly Architecture

## Components

```
Desktop (PySide6) ──WS /ws/device──►  PCly Core (FastAPI)  ◄──WS /ws/control── Web (Next.js)
        │                                   │  ▲
        │ REST /api/files/upload           │  │ REST /api/*
        ▼                                   ▼  │
   Local services                    SQLite / PostgreSQL
   (psutil, LHM, FFmpeg, OpenRGB)           ▲
                                            │ /internal/bot/* (X-Bot-Secret)
                                     PCly Master Bot (Telegram)
```

### PCly Core (`server/`)

- `main.py` — app factory, lifespan creates engine, session factory and the realtime `Hub`.
- `models.py` — `User`, `AuthSession`, `ConnectRequest`, `ConnectCode`, `Device`, `Notification`, `ActivityLog`, `TelegramOutbox`, `OneTimeCode`.
- `security.py` — scrypt password hashing, HS256 JWT access tokens, hashed device tokens (`pcly_dev_...`).
- `realtime/hub.py` — tracks device sockets and browser sockets per user, pending command futures, telemetry cache.
- `realtime/routes.py` — `/ws/device` (agent) and `/ws/control?token=<JWT>` (browser).
- `api/` — auth, account, connect, devices, notifications, files upload, internal bot routes.
- `services/email.py` — Resend HTTP API for notification emails.

### PCly Desktop (`desktop/`)

- `core/config.py` — JSON config in `%APPDATA%/PCly` (override with `PCLY_CONFIG_DIR`).
- `core/agent.py` — background WebSocket client: auth, telemetry push every 2 s, command execution, notifications.
- `core/router.py` — maps protocol actions to services; validates confirmations.
- `drivers/hardware.py` — psutil + optional LibreHardwareMonitor via pythonnet.
- `services/` — telemetry, recording, gaming, network, rgb, fans, files, windows_manager, monitor.
- `app/` — PySide6 window, pages, widgets, background workers.
- `core/themes.py` — theme catalog, effective theme (mode/overrides), QSS builder, import/export.

### PCly Web (`web/`)

- App Router pages under `app/(panel)/` for every section, plus `login` and `register`.
- `components/Providers.tsx` — Auth, I18n, Theme and Realtime contexts.
- `lib/api.ts` — fetch wrapper with token refresh; `lib/themes.ts`, `lib/i18n.ts`, `lib/types.ts`.
- Commands go through REST `POST /api/devices/{id}/commands`; telemetry arrives over `/ws/control`.

### PCly Master Bot (`telegram_bot/`)

- Talks only to `/internal/bot/*` with the `X-Bot-Secret` header.
- Polls `/internal/bot/outbox` to deliver notifications and uploaded files to Telegram.
- Commands: `/start`, `/help`, `/connect`, `/devices`, `/link`, `/web`, `/status`.

## Realtime flow

1. Desktop connects to `/ws/device` and sends `{type:"auth", token, agent_version}`.
2. Browser connects to `/ws/control?token=<access JWT>`.
3. Browser sends a command via REST. The server validates ownership and confirmation, then forwards it through the Hub to the device socket and waits for the result.
4. Desktop executes the action in a worker thread and replies `{type:"result", id, ok, data, error}`.
5. Telemetry messages update the Hub cache and are broadcast to the owner's browser sockets.
6. Device notifications are stored, queued for Telegram, and emailed when enabled.

## Protocol actions

Defined in `shared/protocol.py`: `agent.ping`, `device.info`, `system.metrics`, `hardware.snapshot`, `notifications.list`, `gaming.list`, `gaming.profile.save`, `gaming.history`, `gpu.status`, `fan.status`, `fan.set_mode`, `fan.set_profile`, `rgb.devices`, `rgb.set_color`, `rgb.set_effect`, `rgb.power`, `recording.capabilities`, `recording.start`, `recording.stop`, `recording.pause`, `recording.resume`, `recording.screenshot`, `recording.replay`, `recording.list`, `network.status`, `network.diagnose`, `windows.power`, `windows.schedule`, `windows.cancel_schedule`, `windows.startup.list`, `windows.startup.set`, `files.list`, `files.preview`, `files.delete`, `files.move`, `files.send_telegram`.

`SENSITIVE_COMMANDS` marks actions that need `confirm: true` in the payload.
