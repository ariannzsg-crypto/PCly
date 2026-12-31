"""Database URL normalization for managed Postgres providers."""
from __future__ import annotations

from server.database import normalize_database_url


def test_neon_pooled_url_becomes_asyncpg_compatible():
    url, args = normalize_database_url(
        "postgresql://user:pass@ep-demo-pooler.eu-central-1.aws.neon.tech/neondb?channel_binding=require&sslmode=require"
    )
    assert url.startswith("postgresql+asyncpg://user:pass@ep-demo-pooler.eu-central-1.aws.neon.tech/neondb?")
    assert "channel_binding" not in url
    assert "sslmode" not in url
    assert "prepared_statement_cache_size=0" in url
    assert args == {"ssl": "require"}


def test_unpooled_url_keeps_statement_cache():
    url, args = normalize_database_url("postgres://u:p@db.example.com/app?sslmode=verify-full")
    assert url == "postgresql+asyncpg://u:p@db.example.com/app"
    assert args == {"ssl": "verify-full"}


def test_sslmode_disable_and_sqlite_untouched():
    _, args = normalize_database_url("postgresql://u:p@localhost/db?sslmode=disable")
    assert args == {"ssl": False}
    url, args = normalize_database_url("sqlite+aiosqlite:///./pcly.db")
    assert url == "sqlite+aiosqlite:///./pcly.db"
    assert args == {}
