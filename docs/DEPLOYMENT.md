# PCly Deployment

Realtime needs a long-lived WebSocket server. Do not put the relay in Vercel serverless functions. Host PCly Core on a service that keeps a process running (for example Render Web Service) with a managed PostgreSQL database. Host the Next.js panel on Vercel.

## 1. PCly Core on Render

1. Create a PostgreSQL instance on Render and copy its external connection string. Convert it to `postgresql+asyncpg://...`.
2. Create a Web Service from the repository:
   - Root directory: `PCly`
   - Build command: `pip install -r requirements.txt`
   - Start command: `uvicorn server.main:app --host 0.0.0.0 --port $PORT`
   - Health check path: `/api/health`
3. Set environment variables:
   - `DATABASE_URL=postgresql+asyncpg://...`
   - `JWT_SECRET`, `BOT_API_SECRET` (long random strings)
   - `ALLOWED_ORIGINS=https://<your-vercel-domain>`
   - `RELAY_PUBLIC_URL=wss://<your-render-service>.onrender.com`
   - `RESEND_API_KEY`, `RESEND_FROM_EMAIL`, `EMAIL_ENABLED=true`, `PUBLIC_WEB_URL=https://<your-vercel-domain>`
4. WebSockets work on Render Web Services without extra configuration.

## 2. PCly Web on Vercel

1. Import the repository, set Root Directory to `PCly/web`. Framework preset: Next.js.
2. Set environment variables for Production (and Preview if needed):
   - `NEXT_PUBLIC_PCLY_API_URL=https://<your-render-service>.onrender.com`
   - `NEXT_PUBLIC_PCLY_WS_URL=wss://<your-render-service>.onrender.com`
3. Deploy. Then add the Vercel domain to `ALLOWED_ORIGINS` on the server.

## 3. PCly Master Bot

Run the bot as a separate always-on worker process (Render Background Worker, a small VPS, or a local machine):

- Build: `pip install -r requirements-bot.txt`
- Start: `python -m telegram_bot.master_bot.main`
- Environment:
  - `BOT_TOKEN=<from BotFather>`
  - `PCLY_SERVER_URL=https://<your-render-service>.onrender.com`
  - `PCLY_BOT_API_SECRET=<same value as BOT_API_SECRET>`
  - `PUBLIC_WEB_URL=https://<your-vercel-domain>`

Never put `BOT_TOKEN` in the web or desktop environment.

## 4. Desktop app

On each Windows PC:

1. Install Python 3.11 and run `pip install -r requirements-desktop.txt`.
2. Optional: install FFmpeg and add it to PATH (or set `FFMPEG_PATH`), install OpenRGB and start its SDK server, place `LibreHardwareMonitorLib.dll` in `desktop/drivers/` or set `PCLY_LHM_DLL`.
3. Set `PCLY_SERVER_URL` and `PCLY_RELAY_URL` (or edit them in the config file `%APPDATA%/PCly/config.json`).
4. Run `python -m desktop.main`, open **Device Connection**, create a request, approve it in the bot, and enter the connection code.

## Email with Resend

- Create a send-only API key at https://resend.com/api-keys and put it in `RESEND_API_KEY` on the server only.
- `onboarding@resend.dev` works for testing and delivers only to the Resend account owner's address.
- To email other users, verify a domain in Resend and set `RESEND_FROM_EMAIL` to an address on that domain.
- Rotate the key if it was ever shared in chat or logs.
