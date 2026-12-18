"""Request and response schemas for the PCly Core API."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(default="PCly user", max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RefreshIn(BaseModel):
    refresh_token: str


class BotLoginIn(BaseModel):
    code: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(BaseModel):
    id: str
    email: str | None
    display_name: str
    telegram_linked: bool
    telegram_username: str | None
    notify_telegram: bool
    notify_email: bool
    locale: str
    created_at: datetime


class AccountPatch(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    locale: str | None = Field(default=None, pattern="^(en|fa)$")
    notify_telegram: bool | None = None
    notify_email: bool | None = None


class PasswordChangeIn(BaseModel):
    current_password: str | None = None
    new_password: str = Field(min_length=8, max_length=128)


class SessionOut(BaseModel):
    id: str
    user_agent: str | None
    ip: str | None
    created_at: datetime
    expires_at: datetime
    current: bool = False


class ConnectRequestIn(BaseModel):
    machine_code: str = Field(min_length=4, max_length=128)
    machine_name: str = Field(default="Windows PC", max_length=120)
    os_info: str = Field(default="", max_length=300)


class ConnectRequestOut(BaseModel):
    request_id: str
    request_secret: str
    request_code: str
    expires_at: datetime


class ConnectRedeemIn(BaseModel):
    code: str
    request_id: str
    request_secret: str


class DeviceOut(BaseModel):
    id: str
    name: str
    machine_code: str
    os_info: str
    online: bool
    last_seen_at: datetime | None
    created_at: datetime
    revoked: bool


class DeviceRenameIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class CommandIn(BaseModel):
    action: str
    payload: dict[str, Any] = Field(default_factory=dict)


class NotificationOut(BaseModel):
    id: str
    device_id: str | None
    kind: str
    severity: str
    title: str
    body: str
    created_at: datetime
    read_at: datetime | None


class ActivityOut(BaseModel):
    id: int
    user_id: str | None
    device_id: str | None
    action: str
    detail: str
    created_at: datetime


# ---------- Internal bot API schemas ----------

class BotUserIn(BaseModel):
    telegram_id: int
    username: str | None = None
    first_name: str | None = None


class BotLinkIn(BaseModel):
    telegram_id: int
    code: str


class BotTelegramIdIn(BaseModel):
    telegram_id: int


class BotRequestApproveIn(BaseModel):
    telegram_id: int
    request_code: str


class BotDeviceIn(BaseModel):
    telegram_id: int
    device_id: str


class BotCommandIn(BaseModel):
    telegram_id: int
    device_id: str
    action: str
    payload: dict[str, Any] = Field(default_factory=dict)


class BotOutboxDoneIn(BaseModel):
    ok: bool = True
    error: str | None = None


class BotNotifyIn(BaseModel):
    telegram_id: int
    text: str
