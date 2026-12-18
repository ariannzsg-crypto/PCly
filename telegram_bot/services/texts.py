"""Bot text helpers shared by the master bot handlers (Persian and English)."""
from __future__ import annotations

from typing import Any

ERRORS: dict[str, dict[str, str]] = {
    "device_offline": {"fa": "کامپیوتر آفلاین است.", "en": "The computer is offline."},
    "device_not_found": {"fa": "دستگاه پیدا نشد یا متعلق به حساب شما نیست.", "en": "Device not found or not yours."},
    "confirmation_required": {"fa": "این عملیات به تأیید نیاز دارد.", "en": "This action needs confirmation."},
    "not_recording": {"fa": "ضبطی در جریان نیست.", "en": "No recording is running."},
    "already_recording": {"fa": "ضبط از قبل شروع شده است.", "en": "Recording has already started."},
    "ffmpeg_not_found": {"fa": "FFmpeg روی کامپیوتر نصب نیست.", "en": "FFmpeg is not installed on the computer."},
    "encoder_unavailable": {"fa": "انکودر انتخاب‌شده پشتیبانی نمی‌شود.", "en": "The selected encoder is not available."},
    "openrgb_not_found": {"fa": "OpenRGB روی کامپیوتر پیدا نشد.", "en": "OpenRGB was not found on the computer."},
    "openrgb_sdk_unreachable": {"fa": "سرور OpenRGB در دسترس نیست.", "en": "The OpenRGB SDK server is not reachable."},
    "coming_soon": {"fa": "این قابلیت به‌زودی اضافه می‌شود.", "en": "This feature is coming soon."},
    "fan_control_unavailable": {"fa": "کنترل فن روی این دستگاه پشتیبانی نمی‌شود.", "en": "Fan control is not supported on this device."},
    "device_not_linked": {"fa": "این کامپیوتر به حساب وصل نیست.", "en": "This computer is not linked to an account."},
    "user_not_registered": {"fa": "اول /start را بفرستید.", "en": "Send /start first."},
    "invalid_or_expired_code": {"fa": "کد نامعتبر یا منقضی است.", "en": "The code is invalid or expired."},
    "telegram_already_linked_to_another_account": {
        "fa": "این تلگرام به حساب دیگری وصل است.",
        "en": "This Telegram account is already linked to another account.",
    },
    "request_approved_by_other_user": {"fa": "این درخواست توسط کاربر دیگری تأیید شده است.", "en": "This request was approved by another user."},
    "request_not_found_or_expired": {"fa": "درخواست پیدا نشد یا منقضی شده است.", "en": "Request not found or expired."},
    "rate_limited": {"fa": "تلاش زیاد بود. کمی بعد امتحان کنید.", "en": "Too many attempts. Try again later."},
    "timeout": {"fa": "پاسخی از کامپیوتر نرسید.", "en": "The computer did not answer in time."},
    "device_disconnected": {"fa": "اتصال کامپیوتر قطع شد.", "en": "The computer disconnected."},
}

TEXTS: dict[str, dict[str, str]] = {
    "welcome": {
        "fa": "سلام {name} 👋\nبه <b>PCly Master Bot</b> خوش آمدید.\nشعار: Control Everything. From Anywhere.\n\nاز منوی زیر استفاده کنید یا /help را بفرستید.",
        "en": "Hi {name} 👋\nWelcome to <b>PCly Master Bot</b>.\nTagline: Control Everything. From Anywhere.\n\nUse the menu below or send /help.",
    },
    "help": {
        "fa": "دستورها:\n/start منوی اصلی\n/connect ساخت کد اتصال\n/devices کامپیوترهای من\n/link کد اتصال حساب وب\n/web ورود به پنل وب\n/status وضعیت کامپیوتر\n\nهر کد اتصال یک‌بارمصرف است و بعد از ۱۰ دقیقه منقضی می‌شود.",
        "en": "Commands:\n/start Main menu\n/connect Create a connection code\n/devices My computers\n/link CODE Link a web account\n/web Sign in to the web panel\n/status Computer status\n\nEach connection code is single-use and expires after 10 minutes.",
    },
    "menu_prompt": {"fa": "یکی از گزینه‌ها را انتخاب کنید:", "en": "Choose an option:"},
    "btn_status": {"fa": "📊 وضعیت کامپیوتر", "en": "📊 Computer status"},
    "btn_temps": {"fa": "🌡 دمای CPU و GPU", "en": "🌡 CPU & GPU temps"},
    "btn_ram": {"fa": "🧠 وضعیت RAM", "en": "🧠 RAM status"},
    "btn_rec_start": {"fa": "⏺ شروع ضبط", "en": "⏺ Start recording"},
    "btn_rec_stop": {"fa": "⏹ توقف ضبط", "en": "⏹ Stop recording"},
    "btn_screenshot": {"fa": "📸 اسکرین‌شات", "en": "📸 Screenshot"},
    "btn_recordings": {"fa": "🎬 فهرست ضبط‌ها", "en": "🎬 Recordings"},
    "btn_rgb": {"fa": "🌈 کنترل RGB", "en": "🌈 RGB control"},
    "btn_shutdown": {"fa": "⏻ خاموش‌کردن", "en": "⏻ Shutdown"},
    "btn_restart": {"fa": "🔄 راه‌اندازی مجدد", "en": "🔄 Restart"},
    "btn_net": {"fa": "🌐 وضعیت اینترنت", "en": "🌐 Internet status"},
    "btn_notifs": {"fa": "🔔 اعلان‌ها", "en": "🔔 Notifications"},
    "btn_devices": {"fa": "💻 دستگاه‌های من", "en": "💻 My devices"},
    "btn_connect": {"fa": "🔑 کد اتصال جدید", "en": "🔑 New connection code"},
    "btn_requests": {"fa": "📥 درخواست‌های اتصال", "en": "📥 Connection requests"},
    "btn_web": {"fa": "🌐 ورود به پنل وب", "en": "🌐 Web panel login"},
    "btn_back": {"fa": "⬅️ بازگشت", "en": "⬅️ Back"},
    "btn_send": {"fa": "📤 ارسال به تلگرام", "en": "📤 Send to Telegram"},
    "no_devices": {
        "fa": "هنوز کامپیوتری متصل نیست.\nابتدا PCly Desktop را نصب کنید، در برنامه کد درخواست را ببینید، سپس /connect را بفرستید و کد را در برنامه وارد کنید.",
        "en": "No computers are linked yet.\nInstall PCly Desktop, find the request code in the app, then send /connect and enter the code in the app.",
    },
    "choose_device": {"fa": "کامپیوتر مورد نظر را انتخاب کنید:", "en": "Choose a computer:"},
    "selected_device": {"fa": "دستگاه انتخاب‌شده: <b>{name}</b> ({status})", "en": "Selected device: <b>{name}</b> ({status})"},
    "online": {"fa": "متصل", "en": "online"},
    "offline": {"fa": "آفلاین", "en": "offline"},
    "code_created": {
        "fa": "🔑 کد اتصال شما:\n<code>{code}</code>\n\nاین کد یک‌بارمصرف است و {minutes} دقیقه اعتبار دارد.\nکد را در PCly Desktop وارد کنید.",
        "en": "🔑 Your connection code:\n<code>{code}</code>\n\nThis code is single-use and valid for {minutes} minutes.\nEnter it in PCly Desktop.",
    },
    "request_prompt": {
        "fa": "کد درخواست نمایش‌داده‌شده در PCly Desktop را وارد کنید (مثلاً <code>AB3K9Q</code>). می‌توانید همان دکمه‌های زیر را هم بزنید:",
        "en": "Enter the request code shown in PCly Desktop (for example <code>AB3K9Q</code>), or tap a request below:",
    },
    "no_requests": {"fa": "درخواست اتصال در انتظاری وجود ندارد.", "en": "There are no pending connection requests."},
    "request_approved": {
        "fa": "✅ درخواست <b>{name}</b> تأیید شد.\nکد اتصال:\n<code>{code}</code>\n\nآن را در PCly Desktop وارد کنید. اعتبار: {minutes} دقیقه.",
        "en": "✅ Request for <b>{name}</b> approved.\nConnection code:\n<code>{code}</code>\n\nEnter it in PCly Desktop. Valid for {minutes} minutes.",
    },
    "approve_btn": {"fa": "تأیید {name} · {code}", "en": "Approve {name} · {code}"},
    "code_cancelled": {"fa": "همه کدهای فعال لغو شدند.", "en": "All active codes were cancelled."},
    "link_usage": {"fa": "روش استفاده: <code>/link AB12-CD34</code>\nکد را از بخش امنیت پنل وب بگیرید.", "en": "Usage: <code>/link AB12-CD34</code>\nGet the code from Security in the web panel."},
    "link_ok": {"fa": "✅ حساب وب به این تلگرام وصل شد.", "en": "✅ The web account is linked to this Telegram."},
    "web_code": {
        "fa": "🌐 کد ورود یک‌بارمصرف پنل وب:\n<code>{code}</code>\n\n{minutes} دقیقه اعتبار دارد. در صفحه ورود پنل وب، گزینه «ورود با کد ربات» را بزنید.",
        "en": "🌐 One-time web panel login code:\n<code>{code}</code>\n\nValid for {minutes} minutes. On the web login page choose “Sign in with bot code”.",
    },
    "device_menu": {"fa": "پنل کنترل <b>{name}</b> ({status}):", "en": "Control panel for <b>{name}</b> ({status}):"},
    "status_title": {"fa": "📊 وضعیت <b>{name}</b>", "en": "📊 Status of <b>{name}</b>"},
    "rec_started": {"fa": "⏺ ضبط شروع شد.\nفایل: <code>{file}</code>", "en": "⏺ Recording started.\nFile: <code>{file}</code>"},
    "rec_stopped": {"fa": "⏹ ضبط متوقف شد.\nفایل: <code>{file}</code>\nمدت: {duration} ثانیه", "en": "⏹ Recording stopped.\nFile: <code>{file}</code>\nDuration: {duration} s"},
    "screenshot_done": {"fa": "📸 اسکرین‌شات ذخیره شد و برای ارسال در صف قرار گرفت.", "en": "📸 Screenshot saved and queued for delivery."},
    "recordings_title": {"fa": "🎬 ضبط‌های موجود:", "en": "🎬 Recordings:"},
    "no_recordings": {"fa": "ضبطی پیدا نشد.", "en": "No recordings found."},
    "send_file_btn": {"fa": "📤 {name} ({size} MB)", "en": "📤 {name} ({size} MB)"},
    "file_queued": {"fa": "📤 فایل برای ارسال به تلگرام در صف قرار گرفت.", "en": "📤 File queued for Telegram delivery."},
    "rgb_title": {"fa": "🌈 دستگاه‌های RGB:", "en": "🌈 RGB devices:"},
    "rgb_none": {"fa": "OpenRGB پیدا نشد یا دستگاه RGB شناسایی نشد.", "en": "OpenRGB was not found or no RGB device was detected."},
    "rgb_on": {"fa": "روشن شد ({count} دستگاه).", "en": "Lights on ({count} devices)."},
    "rgb_off": {"fa": "نورها خاموش شدند.", "en": "Lights turned off."},
    "confirm_prompt": {"fa": "⚠️ مطمئن هستید؟ این عملیات <b>{action}</b> انجام می‌شود.", "en": "⚠️ Are you sure? This will <b>{action}</b> the computer."},
    "confirm_btn": {"fa": "✅ تأیید", "en": "✅ Confirm"},
    "cancel_btn": {"fa": "❌ لغو", "en": "❌ Cancel"},
    "action_done": {"fa": "✅ انجام شد: {action}", "en": "✅ Done: {action}"},
    "cancelled": {"fa": "لغو شد.", "en": "Cancelled."},
    "net_title": {"fa": "🌐 شبکه", "en": "🌐 Network"},
    "notifs_title": {"fa": "🔔 اعلان‌های اخیر", "en": "🔔 Recent notifications"},
    "no_notifications": {"fa": "اعلانی وجود ندارد.", "en": "No notifications."},
    "devices_title": {"fa": "💻 کامپیوترهای شما:", "en": "💻 Your computers:"},
    "device_row": {"fa": "{name} — {status}\n<code>{id}</code>", "en": "{name} — {status}\n<code>{id}</code>"},
    "revoke_btn": {"fa": "🗑 لغو دسترسی {name}", "en": "🗑 Revoke {name}"},
    "revoke_confirm": {"fa": "⚠️ دسترسی <b>{name}</b> لغو شود؟ دستگاه دیگر نمی‌تواند کنترل شود.", "en": "⚠️ Revoke access for <b>{name}</b>? It will no longer be controlled."},
    "revoked": {"fa": "✅ دسترسی دستگاه لغو شد.", "en": "✅ Device access revoked."},
    "unavailable": {"fa": "ناموجود", "en": "Unavailable"},
    "unknown_command": {"fa": "دستور شناخته نشد. /help را بفرستید.", "en": "Unknown command. Send /help."},
    "private_only": {"fa": "این ربات فقط در چت خصوصی کار می‌کند.", "en": "This bot works only in private chats."},
    "error": {"fa": "خطا: {detail}", "en": "Error: {detail}"},
    "web_url": {"fa": "آدرس پنل وب: {url}", "en": "Web panel: {url}"},
}


def tr(lang: str, key: str, **kwargs: Any) -> str:
    entry = TEXTS.get(key) or ERRORS.get(key)
    if entry is None:
        return key
    text = entry.get(lang) or entry.get("en") or key
    try:
        return text.format(**kwargs) if kwargs else text
    except (KeyError, IndexError, ValueError):
        return text


def error_text(lang: str, code: str) -> str:
    key = code or "unknown_error"
    entry = ERRORS.get(key)
    if entry is None:
        for prefix in ("ffmpeg_failed", "openrgb_apply_failed", "openrgb_effect_failed", "upload_failed", "windows_error"):
            if key.startswith(prefix):
                entry = ERRORS.get("coming_soon" if False else prefix, None)
                break
    if entry is not None:
        return tr(lang, key)
    return tr(lang, "error", detail=key)


def _fmt(value: Any, suffix: str = "") -> str:
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    text = f"{number:.1f}".rstrip("0").rstrip(".")
    return f"{text}{suffix}"


def format_metrics(lang: str, data: dict[str, Any] | None, name: str = "") -> str:
    data = data or {}
    na = tr(lang, "unavailable")
    label = {
        "cpu_temp": "CPU Temp" if lang == "en" else "دمای CPU",
        "gpu_temp": "GPU Temp" if lang == "en" else "دمای GPU",
        "cpu_usage": "CPU Usage" if lang == "en" else "مصرف CPU",
        "gpu_usage": "GPU Usage" if lang == "en" else "مصرف GPU",
        "ram": "RAM" if lang == "en" else "حافظه RAM",
        "disk": "SSD" if lang == "en" else "دیسک SSD",
        "fan": "Fan" if lang == "en" else "فن",
        "net": "Network" if lang == "en" else "شبکه",
        "ping": "Ping" if lang == "en" else "پینگ",
        "uptime": "Uptime" if lang == "en" else "زمان روشن‌بودن",
        "rec": "Recording" if lang == "en" else "ضبط صفحه",
        "fps": "FPS" if lang == "en" else "نرخ فریم",
    }

    def val(key: str, suffix: str, digits_key: str | None = None) -> str:
        raw = data.get(digits_key or key)
        return _fmt(raw, suffix) if raw is not None else na

    lines = [tr(lang, "status_title", name=name or "PCly")]
    lines.append(f"{label['cpu_temp']}: {val('cpu_temp', ' °C')}")
    lines.append(f"{label['gpu_temp']}: {val('gpu_temp', ' °C')}")
    lines.append(f"{label['cpu_usage']}: {val('cpu_usage', '%')}")
    lines.append(f"{label['gpu_usage']}: {val('gpu_usage', '%')}")
    ram = f"{_fmt(data.get('ram_used'), ' GB')} / {_fmt(data.get('ram_total'), ' GB')}" if data.get("ram_used") is not None else na
    lines.append(f"{label['ram']}: {ram} ({val('ram_usage', '%')})")
    lines.append(f"{label['disk']}: {val('disk_usage', '%')}")
    lines.append(f"{label['fan']}: {val('fan_rpm', ' RPM')}")
    if data.get("net_down") is not None or data.get("net_up") is not None:
        net = f"↓ {_fmt(data.get('net_down'), ' Kbit/s')} · ↑ {_fmt(data.get('net_up'), ' Kbit/s')}"
    else:
        net = na
    lines.append(f"{label['net']}: {net}")
    lines.append(f"{label['ping']}: {val('ping_ms', ' ms')}")
    uptime = data.get("uptime_s")
    if uptime is not None:
        hours = int(float(uptime) // 3600)
        minutes = int((float(uptime) % 3600) // 60)
        lines.append(f"{label['uptime']}: {hours}h {minutes}m")
    else:
        lines.append(f"{label['uptime']}: {na}")
    rec = data.get("recording")
    lines.append(f"{label['rec']}: " + (("● " if lang == "fa" else "● ") + ("در حال ضبط" if lang == "fa" else "Recording") if rec else ("خیر" if lang == "fa" else "No")))
    lines.append(f"{label['fps']}: {val('fps', '')}")
    return "\n".join(lines)
