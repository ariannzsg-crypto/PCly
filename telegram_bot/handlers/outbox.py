"""Background worker that delivers queued notifications and files to Telegram chats."""
from __future__ import annotations

import asyncio
import io
import logging

from telegram import InputFile
from telegram.error import TelegramError

from ..services.api_client import ApiError, PclyApi

log = logging.getLogger("pcly.bot.outbox")


async def outbox_worker(bot, api: PclyApi, interval: float = 2.0) -> None:
    while True:
        try:
            items = await api.outbox(limit=20)
        except ApiError:
            await asyncio.sleep(interval)
            continue
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("outbox poll failed")
            await asyncio.sleep(interval)
            continue
        for item in items or []:
            ok = True
            error = None
            try:
                chat_id = int(item["chat_id"])
                kind = item.get("kind")
                text = item.get("text") or ""
                if kind == "document" and item.get("has_file"):
                    content = await api.download_outbox_file(int(item["id"]))
                    document = InputFile(io.BytesIO(content), filename=item.get("file_name") or "file.bin")
                    await bot.send_document(chat_id=chat_id, document=document, caption=text[:1000] or None)
                else:
                    await bot.send_message(chat_id=chat_id, text=text[:4000] or "PCly")
            except (TelegramError, ApiError, ValueError) as exc:
                ok = False
                error = str(exc)[:500]
                log.warning("outbox item %s failed: %s", item.get("id"), exc)
            except Exception as exc:
                ok = False
                error = f"{type(exc).__name__}: {exc}"[:500]
                log.exception("outbox item %s crashed", item.get("id"))
            try:
                await api.outbox_done(int(item["id"]), ok, error)
            except ApiError:
                pass
        await asyncio.sleep(interval)
