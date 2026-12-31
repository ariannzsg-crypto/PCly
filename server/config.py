"""Server configuration loaded from environment variables."""
import os
import tempfile
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def default_storage_dir() -> str:
    """Vercel functions only get a writable /tmp directory."""
    if os.environ.get("VERCEL"):
        return os.path.join(tempfile.gettempdir(), "pcly-storage")
    return "./storage"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite+aiosqlite:///./pcly.db"
    jwt_secret: str = "dev-only-change-me"
    bot_api_secret: str = "dev-bot-secret-change-me"
    access_token_minutes: int = 60
    refresh_token_days: int = 30
    connect_code_ttl_seconds: int = 600
    connect_code_max_attempts: int = 5
    connect_request_ttl_seconds: int = 900
    bot_login_code_ttl_seconds: int = 300
    account_link_ttl_seconds: int = 600
    storage_dir: str = Field(default_factory=default_storage_dir)
    allowed_origins: str = "*"
    relay_public_url: str = "ws://127.0.0.1:8000"
    command_timeout_seconds: float = 25.0
    # Email delivery through Resend (server-side only).
    resend_api_key: str = ""
    resend_from_email: str = "onboarding@resend.dev"
    email_enabled: bool = False
    public_web_url: str = "http://localhost:3000"

    @property
    def cors_origins(self) -> list[str]:
        raw = self.allowed_origins.strip()
        if raw == "*":
            return ["*"]
        return [item.strip() for item in raw.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
