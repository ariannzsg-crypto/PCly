"""PCly wire protocol shared by the desktop agent, server, bot and web panel.

Message envelope (JSON over WebSocket):
  device -> server : {"type": "auth", "token": "<device token>"}
  server -> device : {"type": "auth_ok", "device_id": "...", "user_id": "..."}
  device -> server : {"type": "telemetry", "data": {<metric>: value|null}}
  device -> server : {"type": "result", "id": "...", "ok": true, "data": {...}, "error": null}
  device -> server : {"type": "notify", "notification": {"kind": "...", "severity": "...", "title": "...", "body": "..."}}
  server -> device : {"type": "command", "id": "...", "action": "...", "payload": {...}}

A metric value of None means the sensor is not supported on this machine.
Clients MUST show such values as "Unavailable" and must never invent a value.
"""

PROTOCOL_VERSION = 1

# Telemetry snapshot keys and units.
METRIC_UNITS = {
    "cpu_usage": "%",
    "cpu_temp": "°C",
    "cpu_clock": "MHz",
    "cpu_power": "W",
    "gpu_usage": "%",
    "gpu_temp": "°C",
    "gpu_clock": "MHz",
    "gpu_mem_clock": "MHz",
    "gpu_power": "W",
    "gpu_vram_used": "MB",
    "gpu_vram_total": "MB",
    "ram_usage": "%",
    "ram_used": "GB",
    "ram_total": "GB",
    "disk_usage": "%",
    "disk_used": "GB",
    "disk_total": "GB",
    "disk_health": "%",
    "fan_rpm": "RPM",
    "net_down": "Kbit/s",
    "net_up": "Kbit/s",
    "ping_ms": "ms",
    "fps": "FPS",
    "frame_time_ms": "ms",
    "uptime_s": "s",
    "recording": "bool",
}

# Commands accepted by the desktop agent. Anything else must return an error.
COMMANDS = {
    "agent.ping",
    "system.metrics",
    "hardware.snapshot",
    "gaming.list",
    "gaming.profile.save",
    "gaming.history",
    "gpu.status",
    "fan.status",
    "fan.set_mode",
    "fan.set_profile",
    "rgb.devices",
    "rgb.set_color",
    "rgb.set_effect",
    "rgb.power",
    "recording.capabilities",
    "recording.start",
    "recording.stop",
    "recording.pause",
    "recording.resume",
    "recording.screenshot",
    "recording.replay",
    "recording.list",
    "network.status",
    "network.diagnose",
    "windows.power",
    "windows.schedule",
    "windows.cancel_schedule",
    "windows.startup.list",
    "windows.startup.set",
    "files.list",
    "files.preview",
    "files.delete",
    "files.move",
    "files.send_telegram",
    "notifications.list",
    "device.info",
}

POWER_ACTIONS = {"shutdown", "restart", "sleep", "hibernate", "lock"}
RECORDING_RESOLUTIONS = {"720p": (1280, 720), "1080p": (1920, 1080), "1440p": (2560, 1440)}
RECORDING_FPS = {30, 60}
RECORDING_ENCODERS = {"auto", "h264_amf", "h264_nvenc", "h264_qsv", "libx264"}

# Commands that change the machine or delete data. They need explicit confirmation.
SENSITIVE_COMMANDS = {
    "windows.power",
    "windows.schedule",
    "windows.startup.set",
    "files.delete",
    "files.move",
    "recording.start",
    "recording.stop",
    "fan.set_mode",
    "fan.set_profile",
}

# Real-time notifications raised by the agent.
NOTIFICATION_KINDS = {
    "cpu_temp_high",
    "gpu_temp_high",
    "internet_down",
    "internet_up",
    "hardware_error",
    "recording_started",
    "recording_stopped",
    "recording_saved",
    "system_shutdown",
    "daily_report",
    "security",
    "info",
}


def unavailable(value):
    """Return a float rounded for telemetry, or None when not available."""
    if value is None:
        return None
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None


def validate_command(action: str, payload: dict | None) -> str | None:
    """Return an error code when a command or payload is not valid."""
    if action not in COMMANDS:
        return "unknown_action"
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        return "invalid_payload"
    if action in {"windows.power", "files.delete", "files.move"} and payload.get("confirm") is not True:
        return "confirmation_required"
    if action == "windows.power" and payload.get("action") not in POWER_ACTIONS:
        return "invalid_power_action"
    if action == "recording.start":
        if payload.get("resolution", "1080p") not in RECORDING_RESOLUTIONS:
            return "invalid_resolution"
        if int(payload.get("fps", 60)) not in RECORDING_FPS:
            return "invalid_fps"
        if payload.get("encoder", "auto") not in RECORDING_ENCODERS:
            return "invalid_encoder"
        bitrate = payload.get("bitrate_kbps", 12000)
        if not isinstance(bitrate, int) or not (1000 <= bitrate <= 100000):
            return "invalid_bitrate"
    if action == "fan.set_mode" and payload.get("mode") not in {"silent", "balanced", "performance", "custom"}:
        return "invalid_mode"
    if action == "windows.startup.set":
        if not isinstance(payload.get("enabled"), bool) or not payload.get("name"):
            return "invalid_payload"
    if action == "windows.schedule" and payload.get("minutes") is not None:
        minutes = payload.get("minutes")
        if not isinstance(minutes, (int, float)) or not (1 <= minutes <= 60 * 24 * 7):
            return "invalid_minutes"
    return None
