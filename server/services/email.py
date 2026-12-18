"""Email delivery through Resend. The API key is read from server environment only."""
from __future__ import annotations

import html
import logging

import httpx

from ..config import Settings

log = logging.getLogger("pcly.email")
RESEND_ENDPOINT = "https://api.resend.com/emails"


def _render_notification_html(title: str, body: str, device_name: str | None, web_url: str) -> str:
    safe_title = html.escape(title)
    safe_body = html.escape(body).replace("\n", "<br>")
    safe_device = html.escape(device_name or "")
    link = f'<p><a href="{html.escape(web_url)}">Open PCly panel</a></p>' if web_url else ""
    return (
        '<div style="font-family:Segoe UI,Arial,sans-serif;background:#0b0b0f;color:#f6f1e9;padding:24px;border-radius:16px">'
        f'<h2 style="color:#ff7a1a;margin:0 0 12px">PCly &middot; {safe_title}</h2>'
        f'<p style="line-height:1.6;margin:0 0 12px">{safe_body}</p>'
        + (f'<p style="color:#a8a29a;font-size:12px;margin:0 0 12px">Device: {safe_device}</p>' if safe_device else "")
        + link
        + '<p style="color:#a8a29a;font-size:12px;margin-top:16px">Control Everything. From Anywhere.</p>'
        "</div>"
    )


async def send_email(settings: Settings, to: str, subject: str, html_body: str) -> tuple[bool, str | None]:
    """Send one email. Returns (ok, error). Never raises."""
    if not settings.email_enabled:
        return False, "email_disabled"
    if not settings.resend_api_key:
        return False, "resend_api_key_missing"
    payload = {"from": settings.resend_from_email, "to": [to], "subject": subject, "html": html_body}
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                RESEND_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.resend_api_key}", "Content-Type": "application/json"},
                json=payload,
            )
        if response.status_code >= 400:
            log.warning("resend rejected email to %s: %s %s", to, response.status_code, response.text[:300])
            return False, f"resend_http_{response.status_code}"
        return True, None
    except Exception as exc:  # network errors must not break realtime handling
        log.warning("resend send failed: %s", exc)
        return False, f"resend_error: {type(exc).__name__}"


async def send_notification_email(
    settings: Settings, to: str, title: str, body: str, device_name: str | None = None
) -> tuple[bool, str | None]:
    subject = f"PCly alert: {title}"[:180]
    html_body = _render_notification_html(title, body, device_name, settings.public_web_url)
    return await send_email(settings, to, subject, html_body)
