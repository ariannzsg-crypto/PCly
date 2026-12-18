"""Shared pytest fixtures for PCly tests."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server.config import Settings  # noqa: E402
from server.main import create_app  # noqa: E402

BOT_SECRET = "test-bot-secret-0123456789"


@pytest.fixture()
def settings(tmp_path) -> Settings:
    return Settings(
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}",
        jwt_secret="test-jwt-secret-0123456789",
        bot_api_secret=BOT_SECRET,
        storage_dir=str(tmp_path / "storage"),
        connect_code_ttl_seconds=600,
        connect_code_max_attempts=5,
        command_timeout_seconds=5.0,
        email_enabled=True,
        resend_api_key="test-resend-key",
        resend_from_email="onboarding@resend.dev",
        public_web_url="http://localhost:3000",
    )


@pytest.fixture()
def app(settings):
    return create_app(settings)


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def bot_headers():
    return {"X-Bot-Secret": BOT_SECRET}
