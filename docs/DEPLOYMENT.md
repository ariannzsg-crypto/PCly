# PCly Deployment

PCly has three parts that are deployed separately:

- **PCly Core** (`server/`) — FastAPI REST API, `/internal/bot/*` and the WebSocket relay (`/ws/device`, `/ws/control`). Runs on **Vercel Functions** (FastAPI framework preset, Fluid compute, WebSockets enabled) with a **Neon Postgres** database from the Vercel Marketplace.
- **PCly Web** (`web/`) — Next.js panel. Runs on **Vercel**.
- **PCly Master Bot** (`telegram_bot/`) — Telegram long-polling worker. Runs as an always-on process on a PC or any worker host, never on Vercel Functions.

The repository holds two Vercel projects linked to the same GitHub repo:

| Project | Root Directory | Framework | Entry |
| --- | --- | --- | --- |
| `pcly-core` | repository root | FastAPI (Python 3.12) | `app.py` → `server.main:app` |
| `pcly-web` | `web` | Next.js | `web/package.json` |

## 1. PCly Core on Vercel

### How it is wired

- `app.py` (repo root) re-exports the ASGI `app` from `server.main`. Vercel's FastAPI framework preset (detected from `requirements.txt`) builds the **whole app into a single Vercel Function**, so REST `/api/*`, `/internal/bot/*`, `/ws/device` and `/ws/control` all run in the same process and share the in-memory `Hub`.
- `vercel.json` (repo root) sets `"framework": "fastapi"`, `"regions": ["fra1"]` (same region as the Neon database), `functions.app.py.maxDuration: 300` (the Hobby maximum) and `excludeFiles` so `web/`, `desktop/`, `telegram_bot/`, `tests/` and `docs/` are not bundled into the function.
- `.python-version` pins Python 3.12 (Vercel's default).
- `server/database.py` normalizes managed Postgres URLs for asyncpg: `postgres://` / `postgresql://` → `postgresql+asyncpg://`, `sslmode=require` → asyncpg `ssl`, drops `channel_binding` (libpq-only), and sets `prepared_statement_cache_size=0` for `-pooler` hosts (PgBouncer transaction pooling). The pool is kept small (2 + 3 overflow) for serverless instances.
- Tables are created on startup by `init_models`; on PostgreSQL it takes a `pg_advisory_xact_lock` first so concurrent cold starts do not race on `CREATE TABLE`.
- `STORAGE_DIR` defaults to `<tmp>/pcly-storage` when the `VERCEL` environment variable is set (only `/tmp` is writable in a function).

### Setup

1. Import the repository into Vercel as a project with **Root Directory = repository root**. Vercel detects the FastAPI preset from `requirements.txt`; if not, set Framework Preset to FastAPI.
2. Add a **Neon** database: Project → Storage → Create Database → Neon (Marketplace, free plan) → connect it to the `pcly-core` project. The integration injects `DATABASE_URL` (pooled) plus `PG*`/`POSTGRES_*` variables. The server reads `DATABASE_URL` and converts it for asyncpg automatically — no manual edit needed.
3. Set environment variables (Production, and Preview/Development if you use them):

   | Variable | Value |
   | --- | --- |
   | `DATABASE_URL` | injected by the Neon integration (pooled `postgresql://...` is fine) |
   | `JWT_SECRET` | long random string |
   | `BOT_API_SECRET` | long random string — the bot uses the same value as `PCLY_BOT_API_SECRET` |
   | `ALLOWED_ORIGINS` | `https://<web-domain>` (comma-separated list of browser origins) |
   | `RELAY_PUBLIC_URL` | `wss://<server-domain>` (returned by `/api/info`) |
   | `PUBLIC_WEB_URL` | `https://<web-domain>` (used in bot/email links) |
   | `EMAIL_ENABLED` | `false` (set `true` plus `RESEND_API_KEY` / `RESEND_FROM_EMAIL` to enable email alerts) |
   | `STORAGE_DIR` | `/tmp/pcly-storage` (optional; already the default on Vercel) |

4. **Turn off Vercel Authentication for the project** (Settings → Deployment Protection → Vercel Authentication → Disabled, or `PATCH /v9/projects/{id}` with `{"ssoProtection": null}`). Teams with default protection otherwise require a Vercel login on `*.vercel.app`, which breaks the desktop agent, the bot and public web visitors.
5. Deploy (push to `main` or redeploy) and check `GET https://<server-domain>/api/health` → `{"status":"ok","service":"pcly-core","online_devices":0}`.

### Vercel limits you should know

- **WebSocket connections close at the function's maximum duration.** With Fluid compute the default is 300 s on every plan; Hobby is capped at 300 s (Pro 800 s, Enterprise up to 1800 s with the beta). Each `/ws/device` and `/ws/control` socket is therefore closed after about **5 minutes on Hobby**. PCly Desktop reconnects automatically (backoff 2 → 30 s, reset after a successful auth) and the web panel's realtime provider reconnects too, but commands sent during the reconnect gap fail with `device_offline` / `device_unreachable`, and notifications emitted while the device is disconnected are not queued.
- **The Hub is in-memory per function instance.** Fluid compute keeps one warm instance serving concurrent requests, so a single device + browser + bot normally share the Hub (verified: device socket, control socket, REST commands and bot commands on the same instance). If Vercel starts a second instance (scale-out or cold start) a device socket and a REST/bot request can land on different instances: the device appears offline and commands fail until a reconnect lands them together. Postgres (Neon) is the only state shared between instances.
- **`/tmp` storage is ephemeral.** Files uploaded by the desktop (`POST /api/files/upload`) are written to `/tmp/pcly-storage` on one instance; the bot can download them only from that same instance before it is recycled. Use a persistent object store for reliable large-file delivery.
- **Cold starts** add about 0.5–1 s to the first request after idle while the instance boots and opens its Neon connection.
- **Neon free plan** (Vercel Marketplace): 1 GB storage per project, 100 CU-hours compute per project per month, up to 100 projects, scale-to-zero after 5 minutes idle (the first query wakes it). The pooled connection string is used by default.
- **Vercel Hobby**: one function region (set to `fra1` in `vercel.json`), Fluid compute enabled by default, 300 s maximum duration, one concurrent build; the project keeps its 10 most recent deployments (older ones expire after 30 days).

If you need uninterrupted long-lived WebSockets and a Hub shared across every client, run PCly Core as a normal long-running process instead (Render Web Service, a VPS, or `uvicorn server.main:app` behind a reverse proxy) with the same environment variables — nothing in the code is Vercel-specific except `app.py`, `vercel.json` and the `/tmp` storage default.

## 2. PCly Web on Vercel

1. Import the same repository as a second Vercel project with **Root Directory = `web`** and Framework Preset **Next.js**. `web/vercel.json` pins the Next.js preset for this project; keep the repository-root `vercel.json` for `pcly-core` (the root config is also read by the web project, so `web/vercel.json` must stay).
2. Set environment variables (they are inlined at build time, so set them **before** deploying; a redeploy is needed after changing them):
   - `NEXT_PUBLIC_PCLY_API_URL=https://<server-domain>`
   - `NEXT_PUBLIC_PCLY_WS_URL=wss://<server-domain>`
3. Turn off Vercel Authentication deployment protection for this project too (otherwise `https://<web-domain>` asks visitors to sign in to Vercel).
4. Add `https://<web-domain>` to `ALLOWED_ORIGINS` on `pcly-core` so browser requests pass CORS.
5. Deploy and open the URL. Register/login calls the Core API directly from the browser.

## 3. PCly Master Bot

The bot uses Telegram long polling and talks only to `/internal/bot/*` on PCly Core with the `X-Bot-Secret` header, so it can run anywhere with outbound HTTPS:

- Build: `pip install -r requirements-bot.txt`
- Start: `python -m telegram_bot.master_bot.main` (run from the repository root)
- Environment:
  - `BOT_TOKEN=<from BotFather>` — bot process only, never put it in the web panel or desktop app
  - `PCLY_SERVER_URL=https://<server-domain>`
  - `PCLY_BOT_API_SECRET=<same value as BOT_API_SECRET on the server>`
  - `PUBLIC_WEB_URL=https://<web-domain>`

Keep the bot process running (a small always-on PC, a VPS, or a worker service). The outbox worker polls `/internal/bot/outbox` every 2 seconds and delivers queued notifications and uploaded files to Telegram chats.

## 4. Desktop app

On each Windows PC:

1. Download the latest `PCly.exe` from GitHub Releases (or run from source: install Python 3.11 and `pip install -r requirements-desktop.txt`, then `python -m desktop.main`).
2. Optional: install FFmpeg and add it to PATH (or set `FFMPEG_PATH`), install OpenRGB and start its SDK server, place `LibreHardwareMonitorLib.dll` in `desktop/drivers/` or set `PCLY_LHM_DLL`.
3. The default build points at the hosted PCly Core (`https://pcly-core.vercel.app` / `wss://pcly-core.vercel.app`); for your own deployment, open **Device Connection**, set the server and relay URLs under **Server endpoints** (or use `PCLY_SERVER_URL` / `PCLY_RELAY_URL`, or edit `%APPDATA%/PCly/config.json`), then press **New request**. Send the 6-character request code to the bot (or `/connect CODE`) to approve it, enter the 12-character connection code the bot returns, and press **Connect this PC**.

## Email with Resend

- Create a send-only API key at https://resend.com/api-keys and put it in `RESEND_API_KEY` on the server only.
- `onboarding@resend.dev` works for testing and delivers only to the Resend account owner's address.
- To email other users, verify a domain in Resend and set `RESEND_FROM_EMAIL` to an address on that domain.
- Set `EMAIL_ENABLED=true` to turn on notification emails.
- Rotate the key if it was ever shared in chat or logs.

## Alternative: PCly Core on Render (long-lived WebSockets)

If you prefer a persistent server process (no 5-minute WebSocket ceiling, one shared Hub):

1. Create a PostgreSQL instance on Render and copy its external connection string (`postgresql://...` works as-is; the server converts it for asyncpg).
2. Create a Web Service from the repository: Root directory = repo root, Build command `pip install -r requirements.txt`, Start command `uvicorn server.main:app --host 0.0.0.0 --port $PORT`, Health check path `/api/health`.
3. Set the same environment variables as above, with `RELAY_PUBLIC_URL=wss://<service>.onrender.com`.
4. WebSockets work on Render Web Services without extra configuration.
