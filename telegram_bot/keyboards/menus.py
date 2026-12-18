"""Inline keyboard builders for the PCly Master Bot."""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from ..services.texts import tr


def main_menu(lang: str) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(tr(lang, "btn_status"), callback_data="status"),
         InlineKeyboardButton(tr(lang, "btn_net"), callback_data="cmd:net")],
        [InlineKeyboardButton(tr(lang, "btn_temps"), callback_data="cmd:temps"),
         InlineKeyboardButton(tr(lang, "btn_ram"), callback_data="cmd:ram")],
        [InlineKeyboardButton(tr(lang, "btn_rec_start"), callback_data="cmd:rec_start"),
         InlineKeyboardButton(tr(lang, "btn_rec_stop"), callback_data="cmd:rec_stop")],
        [InlineKeyboardButton(tr(lang, "btn_screenshot"), callback_data="cmd:screenshot"),
         InlineKeyboardButton(tr(lang, "btn_recordings"), callback_data="cmd:recordings")],
        [InlineKeyboardButton(tr(lang, "btn_rgb"), callback_data="cmd:rgb"),
         InlineKeyboardButton(tr(lang, "btn_notifs"), callback_data="cmd:notifs")],
        [InlineKeyboardButton(tr(lang, "btn_shutdown"), callback_data="ask:shutdown"),
         InlineKeyboardButton(tr(lang, "btn_restart"), callback_data="ask:restart")],
        [InlineKeyboardButton(tr(lang, "btn_devices"), callback_data="devices"),
         InlineKeyboardButton(tr(lang, "btn_connect"), callback_data="code:new")],
        [InlineKeyboardButton(tr(lang, "btn_requests"), callback_data="requests"),
         InlineKeyboardButton(tr(lang, "btn_web"), callback_data="web:login")],
    ]
    return InlineKeyboardMarkup(rows)


def device_picker(lang: str, devices: list[dict], back: bool = True) -> InlineKeyboardMarkup:
    rows = []
    for device in devices:
        mark = "🟢" if device.get("online") else "⚪"
        rows.append([InlineKeyboardButton(f"{mark} {device['name']}", callback_data=f"dev:{device['id']}")])
    if back:
        rows.append([InlineKeyboardButton(tr(lang, "btn_back"), callback_data="menu")])
    return InlineKeyboardMarkup(rows)


def device_menu(lang: str) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(tr(lang, "btn_status"), callback_data="status"),
         InlineKeyboardButton(tr(lang, "btn_temps"), callback_data="cmd:temps")],
        [InlineKeyboardButton(tr(lang, "btn_ram"), callback_data="cmd:ram"),
         InlineKeyboardButton(tr(lang, "btn_net"), callback_data="cmd:net")],
        [InlineKeyboardButton(tr(lang, "btn_rec_start"), callback_data="cmd:rec_start"),
         InlineKeyboardButton(tr(lang, "btn_rec_stop"), callback_data="cmd:rec_stop")],
        [InlineKeyboardButton(tr(lang, "btn_screenshot"), callback_data="cmd:screenshot"),
         InlineKeyboardButton(tr(lang, "btn_recordings"), callback_data="cmd:recordings")],
        [InlineKeyboardButton(tr(lang, "btn_rgb"), callback_data="cmd:rgb"),
         InlineKeyboardButton(tr(lang, "btn_notifs"), callback_data="cmd:notifs")],
        [InlineKeyboardButton(tr(lang, "btn_shutdown"), callback_data="ask:shutdown"),
         InlineKeyboardButton(tr(lang, "btn_restart"), callback_data="ask:restart")],
        [InlineKeyboardButton(tr(lang, "btn_back"), callback_data="devices")],
    ]
    return InlineKeyboardMarkup(rows)


def confirm_actions(lang: str, action: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[
            InlineKeyboardButton(tr(lang, "confirm_btn"), callback_data=f"confirm:{action}"),
            InlineKeyboardButton(tr(lang, "cancel_btn"), callback_data="cancel"),
        ]]
    )


def approve_buttons(lang: str, requests: list[dict]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(
            tr(lang, "approve_btn", name=r["machine_name"][:24], code=r["request_code"]),
            callback_data=f"approve:{r['request_code']}",
        )]
        for r in requests[:8]
    ]
    rows.append([InlineKeyboardButton(tr(lang, "btn_back"), callback_data="menu")])
    return InlineKeyboardMarkup(rows)


def send_file_buttons(lang: str, files: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for index, item in enumerate(files[:10]):
        size_mb = round(int(item.get("size_bytes") or 0) / (1024 * 1024), 1)
        rows.append([InlineKeyboardButton(
            tr(lang, "send_file_btn", name=item["name"][:32], size=size_mb), callback_data=f"sendfile:{index}"
        )])
    rows.append([InlineKeyboardButton(tr(lang, "btn_back"), callback_data="device_menu")])
    return InlineKeyboardMarkup(rows)


def rgb_buttons(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🟠 " + ("روشن (رنگ ذخیره‌شده)" if lang == "fa" else "On (saved color)"), callback_data="rgb:on"),
             InlineKeyboardButton("⚫ " + ("خاموش" if lang == "fa" else "Off"), callback_data="rgb:off")],
            [InlineKeyboardButton(tr(lang, "btn_back"), callback_data="device_menu")],
        ]
    )


def revoke_buttons(lang: str, devices: list[dict]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(tr(lang, "revoke_btn", name=d["name"][:28]), callback_data=f"revoke:{d['id']}")]
        for d in devices[:10]
    ]
    rows.append([InlineKeyboardButton(tr(lang, "btn_back"), callback_data="menu")])
    return InlineKeyboardMarkup(rows)


def confirm_revoke(lang: str, device_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[
            InlineKeyboardButton(tr(lang, "confirm_btn"), callback_data=f"revoke_yes:{device_id}"),
            InlineKeyboardButton(tr(lang, "cancel_btn"), callback_data="cancel"),
        ]]
    )


def back_to_device(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(tr(lang, "btn_back"), callback_data="device_menu")]])
