"""Small formatting helpers shared by desktop pages."""
from __future__ import annotations

from datetime import datetime

ERROR_LABELS = {
    "device_offline": "The computer is offline.",
    "device_not_found": "Device not found or not yours.",
    "device_not_linked": "This computer is not linked to an account.",
    "confirmation_required": "This action needs confirmation.",
    "not_recording": "No recording is running.",
    "already_recording": "Recording has already started.",
    "not_paused": "Recording is not paused.",
    "already_paused": "Recording is already paused.",
    "ffmpeg_not_found": "FFmpeg was not found. Install FFmpeg or set FFMPEG_PATH.",
    "ffmpeg_start_failed": "FFmpeg could not start the capture.",
    "encoder_unavailable": "The selected encoder is not available.",
    "microphone_unavailable": "No microphone capture device was found.",
    "system_audio_unavailable": "No system audio loopback device was found.",
    "openrgb_not_found": "OpenRGB was not found on this computer.",
    "openrgb_sdk_unreachable": "The OpenRGB SDK server is not reachable.",
    "openrgb_timeout": "OpenRGB did not answer in time.",
    "openrgb_apply_failed": "OpenRGB could not apply the change.",
    "openrgb_effect_failed": "OpenRGB could not set that effect mode.",
    "fan_control_unavailable": "Fan control is not supported on this computer.",
    "custom_profile_not_found": "Save a custom fan profile first.",
    "coming_soon": "This feature is coming soon.",
    "invalid_curve": "The fan curve is not valid.",
    "invalid_mode": "Unknown fan mode.",
    "invalid_color": "The color must be a hex value like #ff7a1a.",
    "invalid_effect": "The effect name is not valid.",
    "path_not_allowed": "That path is outside the PCly output folder.",
    "file_not_found": "File not found.",
    "file_in_use": "The file is being recorded right now.",
    "destination_exists": "A file with that name already exists there.",
    "path_required": "A path is required.",
    "destination_required": "A destination folder is required.",
    "windows_only": "This action is available on Windows only.",
    "requires_admin": "This item needs administrator rights.",
    "no_scheduled_shutdown": "There is no scheduled shutdown to cancel.",
    "invalid_minutes": "Enter a number of minutes between 1 and 10080.",
    "invalid_profile_name": "Enter a profile name.",
    "invalid_payload": "The request is not valid.",
    "invalid_code": "The connection code is not valid.",
    "code_revoked": "This code was cancelled in the bot.",
    "code_already_used": "This code was already used.",
    "code_expired": "This code has expired. Create a new one in the bot.",
    "too_many_attempts": "Too many attempts. Create a new code in the bot.",
    "request_mismatch_or_expired": "The request expired. Create a new request and try again.",
    "telegram_not_linked": "This account is not linked to Telegram.",
    "device_token_invalid": "The device credential is not valid. Link the computer again.",
    "server_unreachable": "The PCly server is not reachable.",
    "invalid_credentials": "Email or password is not correct.",
    "email_already_registered": "This email is already registered.",
    "code_expired": "This one-time code has expired.",
}


def error_text(code: str) -> str:
    text = str(code or "unknown_error")
    if text in ERROR_LABELS:
        return ERROR_LABELS[text]
    for prefix in ("ffmpeg_failed", "screenshot_failed", "openrgb", "windows_error", "upload_failed"):
        if text.startswith(prefix):
            return text
    return text


def as_number(value) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def fmt_num(value, digits: int = 0) -> str | None:
    number = as_number(value)
    if number is None:
        return None
    return f"{number:.{digits}f}"


def fmt_uptime(seconds) -> str | None:
    number = as_number(seconds)
    if number is None:
        return None
    total = max(0, int(number))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    if days:
        return f"{days}d {hours}h {minutes}m"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def fmt_bytes(size) -> str:
    number = as_number(size)
    if number is None:
        return "—"
    value = float(number)
    if value < 1024:
        return f"{int(value)} B"
    for unit in ("KB", "MB", "GB", "TB"):
        value /= 1024.0
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}"
    return f"{value:.1f} TB"


def fmt_time(value) -> str:
    if value is None or value == "":
        return "—"
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(float(value)).strftime("%Y-%m-%d %H:%M")
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M")
    except (ValueError, OSError):
        return str(value)
