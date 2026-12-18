"""Handlers for PCly Master Bot: account linking, connection codes, devices and remote control."""
from __future__ import annotations

import html
import logging
import re

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ..keyboards import menus
from ..services.api_client import ApiError, PclyApi
from ..services.texts import error_text, format_metrics, tr

log = logging.getLogger("pcly.bot")

REQUEST_CODE_RE = re.compile(r"^[A-Za-z0-9]{6}$")


def _api(context: ContextTypes.DEFAULT_TYPE) -> PclyApi:
    return context.application.bot_data["api"]


def _tg_id(update: Update) -> int:
    return update.effective_user.id


def _lang(context: ContextTypes.DEFAULT_TYPE, telegram_id: int) -> str:
    return context.application.bot_data.setdefault("langs", {}).get(telegram_id, "fa")


def _selected(context: ContextTypes.DEFAULT_TYPE, telegram_id: int) -> str | None:
    return context.application.bot_data.setdefault("selected", {}).get(telegram_id)


def _set_selected(context: ContextTypes.DEFAULT_TYPE, telegram_id: int, device_id: str | None) -> None:
    selected = context.application.bot_data.setdefault("selected", {})
    if device_id is None:
        selected.pop(telegram_id, None)
    else:
        selected[telegram_id] = device_id


async def _ensure(context: ContextTypes.DEFAULT_TYPE, update: Update) -> tuple[int, str, str]:
    user = update.effective_user
    data = await _api(context).ensure_user(user.id, user.username, user.first_name)
    lang = data.get("locale") or "fa"
    if lang not in {"fa", "en"}:
        lang = "fa"
    context.application.bot_data.setdefault("langs", {})[user.id] = lang
    return user.id, lang, data.get("display_name") or user.first_name or "PCly"


async def _reply(update: Update, text: str, keyboard=None) -> None:
    kwargs = {"parse_mode": ParseMode.HTML, "disable_web_page_preview": True}
    if keyboard is not None:
        kwargs["reply_markup"] = keyboard
    if update.callback_query is not None:
        await update.callback_query.edit_message_text(text, **kwargs)
    elif update.message is not None:
        await update.message.reply_text(text, **kwargs)


async def _devices(context: ContextTypes.DEFAULT_TYPE, telegram_id: int) -> list[dict]:
    try:
        return await _api(context).list_devices(telegram_id)
    except ApiError as exc:
        if exc.code == "user_not_registered":
            return []
        raise


async def _resolve_device(context: ContextTypes.DEFAULT_TYPE, telegram_id: int) -> dict | None:
    devices = await _devices(context, telegram_id)
    if not devices:
        return None
    selected = _selected(context, telegram_id)
    if selected:
        for device in devices:
            if device["id"] == selected:
                return device
    _set_selected(context, telegram_id, devices[0]["id"])
    return devices[0]


async def _require_device(update: Update, context: ContextTypes.DEFAULT_TYPE, lang: str) -> dict | None:
    telegram_id = _tg_id(update)
    device = await _resolve_device(context, telegram_id)
    if device is None:
        await _reply(update, tr(lang, "no_devices"), menus.main_menu(lang))
        return None
    return device


# ---------- commands ----------
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_chat.type != "private":
        await update.message.reply_text(tr("fa", "private_only"))
        return
    try:
        _tg, lang, name = await _ensure(context, update)
    except ApiError as exc:
        await update.message.reply_text("PCly core is not reachable: " + exc.code)
        return
    await update.message.reply_text(
        tr(lang, "welcome", name=html.escape(name)), parse_mode=ParseMode.HTML, reply_markup=menus.main_menu(lang)
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        _tg, lang, _name = await _ensure(context, update)
    except ApiError:
        lang = "fa"
    await update.message.reply_text(tr(lang, "help"), parse_mode=ParseMode.HTML)


async def cmd_link(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    telegram_id = _tg_id(update)
    try:
        _tg, lang, _name = await _ensure(context, update)
    except ApiError as exc:
        await update.message.reply_text("PCly core is not reachable: " + exc.code)
        return
    if not context.args:
        await update.message.reply_text(tr(lang, "link_usage"), parse_mode=ParseMode.HTML)
        return
    code = " ".join(context.args).strip()
    try:
        await _api(context).link(telegram_id, code)
        await update.message.reply_text(tr(lang, "link_ok"), parse_mode=ParseMode.HTML)
    except ApiError as exc:
        await update.message.reply_text(error_text(lang, exc.code))


async def cmd_connect(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    telegram_id = _tg_id(update)
    try:
        _tg, lang, _name = await _ensure(context, update)
    except ApiError as exc:
        await update.message.reply_text("PCly core is not reachable: " + exc.code)
        return
    if context.args:
        # /connect ABC123 approves a pending desktop request.
        request_code = context.args[0].strip()
        await _approve_request_code(update, context, lang, request_code)
        return
    api = _api(context)
    minutes = 10
    try:
        code = await api.create_connect_code(telegram_id)
        minutes = int(code.get("ttl_seconds", 600)) // 60
        await update.message.reply_text(
            tr(lang, "code_created", code=code["code"], minutes=minutes), parse_mode=ParseMode.HTML
        )
    except ApiError as exc:
        await update.message.reply_text(error_text(lang, exc.code))
        return
    try:
        requests = await api.pending_requests(telegram_id)
    except ApiError:
        requests = []
    if requests:
        await update.message.reply_text(
            tr(lang, "request_prompt"), parse_mode=ParseMode.HTML, reply_markup=menus.approve_buttons(lang, requests)
        )


async def cmd_devices(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    telegram_id = _tg_id(update)
    try:
        _tg, lang, _name = await _ensure(context, update)
    except ApiError as exc:
        await update.message.reply_text("PCly core is not reachable: " + exc.code)
        return
    devices = await _devices(context, telegram_id)
    if not devices:
        await update.message.reply_text(tr(lang, "no_devices"), parse_mode=ParseMode.HTML)
        return
    lines = [tr(lang, "devices_title")]
    for d in devices:
        status = tr(lang, "online") if d.get("online") else tr(lang, "offline")
        lines.append("• " + tr(lang, "device_row", name=html.escape(d["name"]), status=status, id=d["id"]))
    await update.message.reply_text(
        "\n".join(lines), parse_mode=ParseMode.HTML, reply_markup=menus.device_picker(lang, devices)
    )


async def cmd_web(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    telegram_id = _tg_id(update)
    try:
        _tg, lang, _name = await _ensure(context, update)
    except ApiError as exc:
        await update.message.reply_text("PCly core is not reachable: " + exc.code)
        return
    await _send_web_code(update, context, lang, telegram_id, edit=False)


async def _send_web_code(update: Update, context: ContextTypes.DEFAULT_TYPE, lang: str, telegram_id: int, edit: bool) -> None:
    try:
        data = await _api(context).web_login(telegram_id)
    except ApiError as exc:
        await _reply(update, error_text(lang, exc.code))
        return
    minutes = int(data.get("expires_in", 300)) // 60
    text = tr(lang, "web_code", code=data["code"], minutes=minutes)
    web_url = context.application.bot_data.get("web_url")
    if web_url:
        text += "\n\n" + tr(lang, "web_url", url=web_url)
    await _reply(update, text)


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    telegram_id = _tg_id(update)
    try:
        _tg, lang, _name = await _ensure(context, update)
    except ApiError as exc:
        await update.message.reply_text("PCly core is not reachable: " + exc.code)
        return
    device = await _require_device(update, context, lang)
    if device is None:
        return
    await _send_status(update, context, lang, telegram_id, device)


async def _send_status(update: Update, context: ContextTypes.DEFAULT_TYPE, lang: str, telegram_id: int, device: dict) -> None:
    try:
        data = await _api(context).telemetry(telegram_id, device["id"])
    except ApiError as exc:
        await _reply(update, error_text(lang, exc.code), menus.device_menu(lang))
        return
    if not data.get("online"):
        await _reply(update, format_metrics(lang, data.get("telemetry"), device["name"]) + "\n\n⚪ " + tr(lang, "offline"),
                     menus.device_menu(lang))
        return
    await _reply(update, format_metrics(lang, data.get("telemetry"), device["name"]), menus.device_menu(lang))


async def cmd_unknown(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        _tg, lang, _name = await _ensure(context, update)
    except ApiError:
        lang = "fa"
    await update.message.reply_text(tr(lang, "unknown_command"))


# ---------- request approval ----------
async def _approve_request_code(update: Update, context: ContextTypes.DEFAULT_TYPE, lang: str, request_code: str) -> None:
    telegram_id = _tg_id(update)
    if not REQUEST_CODE_RE.match(request_code or ""):
        await _reply(update, error_text(lang, "request_not_found_or_expired"))
        return
    try:
        data = await _api(context).approve_request(telegram_id, request_code)
        minutes = int(data.get("ttl_seconds", 600)) // 60
        await _reply(update, tr(lang, "request_approved", name=html.escape(data.get("machine_name") or "PC"),
                                 code=data["code"], minutes=minutes))
    except ApiError as exc:
        await _reply(update, error_text(lang, exc.code), menus.main_menu(lang))


# ---------- command execution helpers ----------
async def _run_device_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    lang: str,
    action: str,
    payload: dict | None = None,
    success_text: str | None = None,
) -> dict | None:
    telegram_id = _tg_id(update)
    device = await _require_device(update, context, lang)
    if device is None:
        return None
    try:
        data = await _api(context).command(telegram_id, device["id"], action, payload)
    except ApiError as exc:
        await _reply(update, error_text(lang, exc.code), menus.device_menu(lang))
        return None
    if success_text is not None:
        await _reply(update, success_text, menus.device_menu(lang))
    return data if isinstance(data, dict) else {}


# ---------- callbacks ----------
async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None:
        return
    await query.answer()
    telegram_id = query.from_user.id
    data = query.data or ""
    try:
        _tg, lang, _name = await _ensure(context, update)
    except ApiError as exc:
        await _reply(update, "PCly core is not reachable: " + exc.code)
        return
    api = _api(context)

    try:
        if data == "menu":
            await _reply(update, tr(lang, "menu_prompt"), menus.main_menu(lang))
        elif data == "device_menu":
            device = await _resolve_device(context, telegram_id)
            if device is None:
                await _reply(update, tr(lang, "no_devices"), menus.main_menu(lang))
            else:
                status = tr(lang, "online") if device.get("online") else tr(lang, "offline")
                await _reply(update, tr(lang, "device_menu", name=html.escape(device["name"]), status=status),
                             menus.device_menu(lang))
        elif data == "devices":
            devices = await _devices(context, telegram_id)
            if not devices:
                await _reply(update, tr(lang, "no_devices"), menus.main_menu(lang))
            else:
                await _reply(update, tr(lang, "choose_device"), menus.device_picker(lang, devices))
        elif data.startswith("dev:"):
            device_id = data.split(":", 1)[1]
            devices = await _devices(context, telegram_id)
            device = next((d for d in devices if d["id"] == device_id), None)
            if device is None:
                await _reply(update, error_text(lang, "device_not_found"), menus.main_menu(lang))
                return
            _set_selected(context, telegram_id, device_id)
            status = tr(lang, "online") if device.get("online") else tr(lang, "offline")
            await _reply(update, tr(lang, "device_menu", name=html.escape(device["name"]), status=status),
                         menus.device_menu(lang))
        elif data == "status":
            device = await _resolve_device(context, telegram_id)
            if device is None:
                await _reply(update, tr(lang, "no_devices"), menus.main_menu(lang))
            else:
                await _send_status(update, context, lang, telegram_id, device)
        elif data == "cmd:temps":
            device = await _resolve_device(context, telegram_id)
            if device is None:
                await _reply(update, tr(lang, "no_devices"), menus.main_menu(lang))
                return
            info = await api.telemetry(telegram_id, device["id"])
            snap = info.get("telemetry") or {}
            na = tr(lang, "unavailable")
            temp_lines = [
                f"🌡 CPU: {snap['cpu_temp']} °C" if snap.get("cpu_temp") is not None else f"🌡 CPU: {na}",
                f"🌡 GPU: {snap['gpu_temp']} °C" if snap.get("gpu_temp") is not None else f"🌡 GPU: {na}",
                f"🌀 Fan: {snap['fan_rpm']} RPM" if snap.get("fan_rpm") is not None else f"🌀 Fan: {na}",
            ]
            await _reply(update, "\n".join(temp_lines), menus.device_menu(lang))
        elif data == "cmd:ram":
            device = await _resolve_device(context, telegram_id)
            if device is None:
                await _reply(update, tr(lang, "no_devices"), menus.main_menu(lang))
                return
            info = await api.telemetry(telegram_id, device["id"])
            snap = info.get("telemetry") or {}
            na = tr(lang, "unavailable")
            text = (
                f"🧠 RAM: {snap.get('ram_used')} / {snap.get('ram_total')} GB ({snap.get('ram_usage')}%)"
                if snap.get("ram_usage") is not None
                else f"🧠 RAM: {na}"
            )
            await _reply(update, text, menus.device_menu(lang))
        elif data == "cmd:net":
            device = await _resolve_device(context, telegram_id)
            if device is None:
                await _reply(update, tr(lang, "no_devices"), menus.main_menu(lang))
                return
            try:
                net = await api.command(telegram_id, device["id"], "network.status", {})
            except ApiError as exc:
                await _reply(update, error_text(lang, exc.code), menus.device_menu(lang))
                return
            na = tr(lang, "unavailable")
            lines = [tr(lang, "net_title")]
            lines.append(f"⬇ {net.get('net_down')} Kbit/s" if net.get("net_down") is not None else f"⬇ {na}")
            lines.append(f"⬆ {net.get('net_up')} Kbit/s" if net.get("net_up") is not None else f"⬆ {na}")
            lines.append(f"📡 Ping: {net.get('ping_ms')} ms" if net.get("ping_ms") is not None else f"📡 Ping: {na}")
            for iface in net.get("interfaces", []):
                if iface.get("up"):
                    lines.append(f"🔌 {html.escape(iface['name'])}: {', '.join(iface.get('addresses') or []) or 'no IPv4'}")
            await _reply(update, "\n".join(lines), menus.device_menu(lang))
        elif data == "cmd:rec_start":
            result = await _run_device_command(update, context, lang, "recording.start", {})
            if result is not None:
                warn = result.get("warnings") or []
                text = tr(lang, "rec_started", file=html.escape(result.get("file_name") or ""))
                if warn:
                    text += "\n⚠️ " + ", ".join(warn)
                await _reply(update, text, menus.device_menu(lang))
        elif data == "cmd:rec_stop":
            result = await _run_device_command(update, context, lang, "recording.stop", {})
            if result is not None:
                await _reply(update, tr(lang, "rec_stopped", file=html.escape(result.get("file_name") or ""),
                                        duration=result.get("duration_s")), menus.device_menu(lang))
        elif data == "cmd:screenshot":
            device = await _require_device(update, context, lang)
            if device is None:
                return
            shot = await _run_device_command(update, context, lang, "recording.screenshot", {})
            if shot is None:
                return
            try:
                await api.command(telegram_id, device["id"], "files.send_telegram",
                                  {"path": shot["path"], "caption": f"📸 {shot['file_name']}"})
                await _reply(update, tr(lang, "screenshot_done"), menus.device_menu(lang))
            except ApiError as exc:
                await _reply(update, error_text(lang, exc.code), menus.device_menu(lang))
        elif data == "cmd:recordings":
            device = await _require_device(update, context, lang)
            if device is None:
                return
            try:
                listing = await api.command(telegram_id, device["id"], "files.list",
                                            {"kind": "recordings", "sort": "date", "order": "desc", "limit": 10})
            except ApiError as exc:
                await _reply(update, error_text(lang, exc.code), menus.device_menu(lang))
                return
            files = listing.get("files") or []
            if not files:
                await _reply(update, tr(lang, "no_recordings"), menus.device_menu(lang))
                return
            context.application.bot_data.setdefault("recordings", {})[telegram_id] = files
            await _reply(update, tr(lang, "recordings_title"), menus.send_file_buttons(lang, files))
        elif data.startswith("sendfile:"):
            device = await _require_device(update, context, lang)
            if device is None:
                return
            try:
                index = int(data.split(":", 1)[1])
            except ValueError:
                return
            files = context.application.bot_data.setdefault("recordings", {}).get(telegram_id, [])
            if index < 0 or index >= len(files):
                await _reply(update, error_text(lang, "device_not_found"), menus.device_menu(lang))
                return
            target = files[index]
            try:
                await api.command(telegram_id, device["id"], "files.send_telegram", {"path": target["path"],
                                                                                     "caption": target["name"]})
                await _reply(update, tr(lang, "file_queued"), menus.device_menu(lang))
            except ApiError as exc:
                await _reply(update, error_text(lang, exc.code), menus.device_menu(lang))
        elif data == "cmd:rgb":
            device = await _require_device(update, context, lang)
            if device is None:
                return
            try:
                info = await api.command(telegram_id, device["id"], "rgb.devices", {})
            except ApiError as exc:
                await _reply(update, error_text(lang, exc.code), menus.device_menu(lang))
                return
            devices = info.get("devices") or []
            if not info.get("available") or not devices:
                reason = info.get("reason") or "no_device"
                await _reply(update, tr(lang, "rgb_none") + f"\n<code>{html.escape(reason)}</code>", menus.rgb_buttons(lang))
                return
            lines = [tr(lang, "rgb_title")] + [f"• {html.escape(d['name'])}" for d in devices]
            await _reply(update, "\n".join(lines), menus.rgb_buttons(lang))
        elif data in {"rgb:on", "rgb:off"}:
            on = data == "rgb:on"
            try:
                result = await _run_device_command(update, context, lang, "rgb.power", {"on": on})
            except ApiError as exc:
                await _reply(update, error_text(lang, exc.code), menus.rgb_buttons(lang))
                return
            if result is None:
                return
            text = tr(lang, "rgb_on", count=result.get("devices", 0)) if on else tr(lang, "rgb_off")
            await _reply(update, text, menus.rgb_buttons(lang))
        elif data in {"ask:shutdown", "ask:restart"}:
            action = data.split(":", 1)[1]
            await _reply(update, tr(lang, "confirm_prompt", action=action), menus.confirm_actions(lang, action))
        elif data in {"confirm:shutdown", "confirm:restart"}:
            action = data.split(":", 1)[1]
            device = await _require_device(update, context, lang)
            if device is None:
                return
            try:
                await api.command(telegram_id, device["id"], "windows.power", {"action": action, "confirm": True})
                await _reply(update, tr(lang, "action_done", action=action))
            except ApiError as exc:
                await _reply(update, error_text(lang, exc.code), menus.device_menu(lang))
        elif data == "cancel":
            await _reply(update, tr(lang, "cancelled"), menus.main_menu(lang))
        elif data == "cmd:notifs":
            device = await _require_device(update, context, lang)
            if device is None:
                return
            try:
                info = await api.command(telegram_id, device["id"], "notifications.list", {})
            except ApiError as exc:
                await _reply(update, error_text(lang, exc.code), menus.main_menu(lang))
                return
            notes = (info.get("notifications") or [])[:10]
            if not notes:
                await _reply(update, tr(lang, "no_notifications"), menus.main_menu(lang))
                return
            lines = [tr(lang, "notifs_title")]
            for note in notes:
                icon = {"critical": "🚨", "warning": "⚠️"}.get(note.get("severity"), "🔔")
                lines.append(f"{icon} <b>{html.escape(note.get('title') or '')}</b>\n{html.escape(note.get('body') or '')}")
            await _reply(update, "\n\n".join(lines), menus.main_menu(lang))
        elif data == "code:new":
            code = await api.create_connect_code(telegram_id)
            minutes = int(code.get("ttl_seconds", 600)) // 60
            await _reply(update, tr(lang, "code_created", code=code["code"], minutes=minutes), menus.main_menu(lang))
        elif data == "requests":
            requests = await api.pending_requests(telegram_id)
            if not requests:
                await _reply(update, tr(lang, "no_requests"), menus.main_menu(lang))
            else:
                await _reply(update, tr(lang, "request_prompt"), menus.approve_buttons(lang, requests))
        elif data.startswith("approve:"):
            await _approve_request_code(update, context, lang, data.split(":", 1)[1])
        elif data == "web:login":
            await _send_web_code(update, context, lang, telegram_id, edit=True)
        elif data == "revoke_list":
            devices = await _devices(context, telegram_id)
            if not devices:
                await _reply(update, tr(lang, "no_devices"), menus.main_menu(lang))
            else:
                await _reply(update, tr(lang, "choose_device"), menus.revoke_buttons(lang, devices))
        elif data.startswith("revoke:"):
            device_id = data.split(":", 1)[1]
            devices = await _devices(context, telegram_id)
            device = next((d for d in devices if d["id"] == device_id), None)
            if device is None:
                await _reply(update, error_text(lang, "device_not_found"), menus.main_menu(lang))
                return
            await _reply(update, tr(lang, "revoke_confirm", name=html.escape(device["name"])),
                         menus.confirm_revoke(lang, device_id))
        elif data.startswith("revoke_yes:"):
            device_id = data.split(":", 1)[1]
            try:
                await api.revoke_device(telegram_id, device_id)
                if _selected(context, telegram_id) == device_id:
                    _set_selected(context, telegram_id, None)
                await _reply(update, tr(lang, "revoked"), menus.main_menu(lang))
            except ApiError as exc:
                await _reply(update, error_text(lang, exc.code), menus.main_menu(lang))
        else:
            await _reply(update, tr(lang, "unknown_command"), menus.main_menu(lang))
    except ApiError as exc:
        await _reply(update, error_text(lang, exc.code), menus.main_menu(lang))
    except Exception:
        log.exception("callback failed: %s", data)
        await _reply(update, tr(lang, "error", detail="internal_error"), menus.main_menu(lang))
