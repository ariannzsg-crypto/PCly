"""PCly Master Bot entry point.

The bot token is read from the BOT_TOKEN environment variable only.
It is never embedded in the desktop agent or web panel.
"""
from __future__ import annotations

import asyncio
import logging
import os

from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, filters

from ..handlers import outbox as outbox_handler
from ..handlers import user_handlers as handlers
from ..services.api_client import PclyApi


def build_application(token: str, server_url: str, bot_secret: str, web_url: str = ""):
    api = PclyApi(server_url, bot_secret)
    worker_task: dict[str, asyncio.Task | None] = {"task": None}

    async def post_init(application: Application) -> None:
        application.bot_data["api"] = api
        application.bot_data["web_url"] = web_url
        application.bot_data["selected"] = {}
        application.bot_data["langs"] = {}
        worker_task["task"] = asyncio.create_task(outbox_handler.outbox_worker(application.bot, api))

    async def post_shutdown(application: Application) -> None:
        task = worker_task.get("task")
        if task is not None:
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
        await api.close()

    application = (
        Application.builder()
        .token(token)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    application.add_handler(CommandHandler("start", handlers.cmd_start))
    application.add_handler(CommandHandler("help", handlers.cmd_help))
    application.add_handler(CommandHandler("connect", handlers.cmd_connect))
    application.add_handler(CommandHandler("devices", handlers.cmd_devices))
    application.add_handler(CommandHandler("link", handlers.cmd_link))
    application.add_handler(CommandHandler("web", handlers.cmd_web))
    application.add_handler(CommandHandler("status", handlers.cmd_status))
    application.add_handler(CallbackQueryHandler(handlers.on_callback))
    # A plain 6-character request code sent as a message approves that desktop request.
    application.add_handler(MessageHandler(filters.TEXT & filters.Regex(r"^[A-Za-z0-9]{6}$") & ~filters.COMMAND,
                                           _approve_text))
    application.add_handler(MessageHandler(filters.COMMAND, handlers.cmd_unknown))
    return application


async def _approve_text(update, context) -> None:
    telegram_id = update.effective_user.id
    try:
        _tg, lang, _name = await handlers._ensure(context, update)
    except Exception:
        lang = "fa"
    await handlers._approve_request_code(update, context, lang, update.message.text.strip())


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    token = os.environ.get("BOT_TOKEN", "").strip()
    server_url = os.environ.get("PCLY_SERVER_URL", "http://127.0.0.1:8000").strip()
    bot_secret = os.environ.get("PCLY_BOT_API_SECRET", "").strip()
    web_url = os.environ.get("PUBLIC_WEB_URL", "").strip()
    if not token:
        raise SystemExit("BOT_TOKEN is not set. Set it in the server-side environment (never in app source).")
    if not bot_secret:
        raise SystemExit("PCLY_BOT_API_SECRET is not set.")
    application = build_application(token, server_url, bot_secret, web_url)
    application.run_polling(allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    main()
