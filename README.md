# PCly — Control Everything. From Anywhere.

PCly is a remote PC control ecosystem made of four parts:

| Part | Folder | Stack | What it does |
| --- | --- | --- | --- |
| PCly Core | `server/` | FastAPI, SQLAlchemy async, WebSocket | Accounts, devices, realtime relay, connection codes, notifications, email |
| PCly Desktop | `desktop/` | Python, PySide6 | Windows agent + violet/teal UI with bundled Persian typography: telemetry, hardware, gaming, recording, RGB, fans, network, files |
| PCly Web | `web/` | Next.js 15, React 19, TypeScript | Browser control panel with themes, fa/en, RTL/LTR |
| PCly Master Bot | `telegram_bot/` | python-telegram-bot | Telegram control, connection codes, approvals, reports |

Shared code lives in `shared/` (`protocol.py`, `themes.json`).

## Requirements

- Windows 10/11
- Python 3.11 (a virtual environment is already at `.venv/`)
- Node.js 20+ for the web panel
- Optional: FFmpeg (recording, screenshots), OpenRGB (RGB lighting), LibreHardwareMonitor DLL + pythonnet (temperatures, clocks, fan control)

## Quick start (local)

All commands run from the `PCly/` folder.

1. Configuration: copy `.env.example` to `.env` and fill values. Never commit `.env`.

2. Server:

   ```bash
   .venv/Scripts/python.exe -m uvicorn server.main:app --host 127.0.0.1 --port 8000
   ```

3. Web panel:

   ```bash
   cd web
   npm install
   npm run dev
   ```

   Open http://localhost:3000. The UI language is English by default; use the language button for Persian (RTL).

4. Desktop app:

   ```bash
   .venv/Scripts/python.exe -m desktop.main
   ```

5. Telegram bot (needs `BOT_TOKEN` and `PCLY_BOT_API_SECRET` in the environment):

   ```bash
   .venv/Scripts/python.exe -m telegram_bot.master_bot.main
   ```

## Linking a computer

1. In the desktop app open **Device Connection** and press **New request**. A 6-character request code is shown.
2. In the bot send `/connect` to get a 12-character connection code, or send the 6-character request code to approve that request.
3. Enter the connection code in the desktop app and press **Connect this PC**.
4. The computer receives its own device credential. You can revoke it later from the bot or the web panel.

## Desktop design

- Frameless dark shell with a custom title bar: PCly brand on the start side, quick actions (updates, connection, language) and window controls on the end side; drag the bar to move, double-click to maximize, drag window edges to resize.
- Sidebar groups every page under section headers (Overview, Monitoring, Control, Tools) with a violet active pill, and a footer status card that shows the installed version and the live update state (idle, checking, update available, downloading, ready to install, error) plus the device link status.
- The default **Midnight Glass** theme is near-black with a violet primary (`#7c5cff`), teal positive accent (`#2dd4a8`) and dense reference-style components: ring-gauge stat tiles, sparklines, sensor table with favourites, recording quality slider, RGB device preview and swatches, and grouped rows.
- All 8 bundled themes remain selectable, custom themes can still be created/imported/exported, and the light display mode stays readable. The whole shell is RTL-first: switching to Persian mirrors the sidebar, title bar, cards and inputs.

- Persian typography uses the bundled **Vazirmatn** family (Regular/Medium/SemiBold/Bold/ExtraBold, SIL Open Font License 1.1) from `desktop/assets/fonts/`; `desktop/app/fonts.py` registers every weight at startup with `QFontDatabase.addApplicationFont`, the RTL stylesheet and painted charts use Vazirmatn first with Segoe UI/Tahoma fallbacks, and letter-spacing is removed on Persian headings. Latin UI keeps Segoe UI. The font folder and `shared/themes.json` are bundled into the portable exe and resolved through `sys._MEIPASS` when frozen.

## Release notes — v1.2.0

- **Hosted PCly Core out of the box**: the desktop app now defaults to `https://pcly-core.vercel.app` (REST) and `wss://pcly-core.vercel.app` (WebSocket relay), so new installs connect to the hosted web panel and the Telegram bot (`@Pclymasterbot`) without manual configuration.
- **Automatic migration for existing installs**: configs that still store the old localhost defaults (`http://127.0.0.1:8000` / `ws://127.0.0.1:8000`) are migrated once on startup to the hosted endpoints; custom server or relay URLs are kept. The migration stamps `config_version: 2`, so switching back to localhost later is respected.
- **Editable endpoints**: the Device Connection page now lets you view and change the server and relay URLs directly; `PCLY_SERVER_URL` / `PCLY_RELAY_URL` environment variables also override the stored values.
- **In-app update**: v1.1.0 installs see v1.2.0 in Settings → Updates and can install it in place.

## Release notes — v1.1.0

- **Violet/teal shell rework**: near-black Midnight Glass theme with violet primary and teal accent, frameless custom title bar, grouped RTL-first sidebar with a footer status card (version + live update state), dense reference-style components across all 13 pages.
- **Prettier Persian typography**: bundled Vazirmatn font family (OFL 1.1) loaded at startup for headings, nav, body, buttons, inputs, tables and painted charts, with tuned sizes/weights for RTL; English keeps Segoe UI.
- **In-app updates**: GitHub Releases check, release notes, verified download with progress/cancel, and swap-on-restart self-install for the packaged Windows exe (source runs are never replaced).
- **Portable Windows build**: `PCly.exe` built with PyInstaller (`--onefile --windowed`) and published with a `PCly.exe.sha256` checksum asset.

## Building the portable Windows exe

```bash
.venv/Scripts/python.exe -m pip install pyinstaller
.venv/Scripts/python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name PCly ^
  --paths . ^
  --add-data "shared/themes.json;shared" ^
  --add-data "desktop/assets/fonts;desktop/assets/fonts" ^
  desktop/main.py
```

The build lands in `dist/PCly.exe` (`build/`, `dist/` and `*.spec` are git-ignored). Smoke-test the packaged app headlessly; it writes `smoke.json` (version, language, loaded fonts, theme catalog, pages) and a screenshot, then exits:

```bash
set PCLY_CONFIG_DIR=%TEMP%\pcly-smoke
set QT_QPA_PLATFORM=offscreen
dist\PCly.exe --smoke-test %TEMP%\pcly-smoke
```

## Desktop in-app updates

The desktop app checks GitHub Releases (`ariannzsg-crypto/PCly`, `/releases/latest`) against `APP_VERSION` in `desktop/core/config.py`.

- **Settings → Updates** shows the current version, a **Check for updates** button and clear states: checking, up to date, update available (version, release notes, asset size), downloading with progress, ready to install and error messages.
- On startup the app checks silently in the background; when a newer release exists, a dismissible banner appears above the page and opens **Settings → Updates**.
- The release asset `PCly.exe` is downloaded to `<config dir>/updates/` (for example `%APPDATA%\PCly\updates`) with progress and a Cancel button. The file size is verified, and the SHA-256 is verified when the release ships a checksum asset (`PCly.exe.sha256`, `SHA256SUMS.txt`, `checksums.txt`, ...).
- Installing always asks for confirmation. A packaged Windows build launches a hidden detached PowerShell helper that waits for PCly to exit, renames the running `PCly.exe` to `PCly.old.exe`, moves the new exe into place, starts it, and removes the backup; if the swap fails it rolls back to the old exe. Leftover backups and `.part` files are cleaned on the next start.
- When running from source (`sys.frozen` is false), automatic installation is disabled: the app explains this and offers to open the release page instead.
- Optional: set `GITHUB_TOKEN` in the environment to raise GitHub API rate limits. Network errors, timeouts, rate limits and malformed responses are reported in the UI without blocking the app.

## Deployment

PCly Core (FastAPI + WebSockets) and the PCly Web panel both run on Vercel, with Neon Postgres from the Vercel Marketplace; the Telegram bot runs as a separate always-on process. See `docs/DEPLOYMENT.md` for the two Vercel projects (`pcly-core` at the repo root with `app.py` + `vercel.json`, `pcly-web` at `web/`), the environment variables, and the realtime limits of Vercel Functions (WebSocket connections close at the 300 s Hobby maximum duration and the desktop agent reconnects automatically; the in-memory Hub lives per function instance).

## Environment variables

See `.env.example` for the full list. Important ones:

- `DATABASE_URL` — SQLite locally, PostgreSQL in production (`postgresql+asyncpg://...`; plain `postgresql://` URLs from Neon/Render are converted automatically, including `sslmode` and pooler settings)
- `JWT_SECRET`, `BOT_API_SECRET` — long random strings
- `RESEND_API_KEY`, `RESEND_FROM_EMAIL`, `EMAIL_ENABLED`, `PUBLIC_WEB_URL` — email notifications
- `BOT_TOKEN` — Telegram bot token (bot process only)
- `PCLY_SERVER_URL`, `PCLY_RELAY_URL` — override the desktop app's server and relay endpoints (defaults: `https://pcly-core.vercel.app`, `wss://pcly-core.vercel.app`)
- `NEXT_PUBLIC_PCLY_API_URL`, `NEXT_PUBLIC_PCLY_WS_URL` — web panel endpoints

## What is real and what is not

Real and tested:

- Accounts, login, refresh tokens, sessions, activity log
- One-time connection codes (expiring, revocable, attempt-limited, single-use)
- Device credentials, per-user device isolation, realtime WebSocket relay
- Telemetry from psutil (CPU, RAM, disk, network, uptime) and LibreHardwareMonitor when present
- FFmpeg recording, pause/resume, screenshots, file manager
- OpenRGB lighting control when OpenRGB is installed
- Fan control only when LibreHardwareMonitor exposes control channels
- Windows power actions (with confirmation), scheduling, startup apps
- Themes (Midnight Glass default, Cyberpunk Neon and 6 more), custom themes, import/export, fa/en
- In-app update check against GitHub Releases, verified download and swap-on-restart self-install for the packaged Windows exe

Shown honestly as **Unavailable** or **Coming Soon**:

- FPS and frame time (needs PresentMon)
- Per-app network usage (needs an ETW driver)
- Instant Replay
- GPU tuning controls (overclock, voltage, power limit, undervolt, stability test)
- RGB speed/brightness sliders are stored in the PCly profile; OpenRGB CLI applies color and mode only
- Sensors or fan channels that the hardware or LibreHardwareMonitor does not expose

## Tests

```bash
.venv/Scripts/python.exe -m pytest tests -q
cd web && npm run build
```

## Documentation

- `docs/ARCHITECTURE.md` — components, data flow, protocol
- `docs/SECURITY.md` — auth, isolation, confirmations, secrets
- `docs/API.md` — REST and WebSocket endpoints
- `docs/DEPLOYMENT.md` — Vercel (PCly Core + PCly Web), Neon Postgres, bot hosting, and the Vercel realtime limits

## Security notes

- Keep `.env` out of git. Rotate any key that was shared in chat or logs.
- The bot token is used only by the bot process.
- Device credentials are stored hashed on the server.
- Sensitive actions (power, delete, move, recording start/stop, fan changes) require explicit confirmation and are validated on the server and on the agent.
