"""Tests for desktop configuration defaults, env overrides and the v1.2 migration."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from desktop.core import config as config_module  # noqa: E402
from desktop.core.config import (  # noqa: E402
    APP_VERSION,
    CONFIG_VERSION,
    DEFAULT_RELAY_URL,
    DEFAULT_SERVER_URL,
    LEGACY_DEFAULT_RELAY_URL,
    LEGACY_DEFAULT_SERVER_URL,
    Config,
    default_config,
    migrate_config,
)


def test_version_and_hosted_defaults(monkeypatch):
    monkeypatch.delenv("PCLY_SERVER_URL", raising=False)
    monkeypatch.delenv("PCLY_RELAY_URL", raising=False)
    assert APP_VERSION == "1.2.0"
    assert CONFIG_VERSION == 2
    assert DEFAULT_SERVER_URL == "https://pcly-core.vercel.app"
    assert DEFAULT_RELAY_URL == "wss://pcly-core.vercel.app"
    defaults = default_config()
    assert defaults["server_url"] == DEFAULT_SERVER_URL
    assert defaults["relay_url"] == DEFAULT_RELAY_URL
    assert defaults["config_version"] == CONFIG_VERSION


def test_env_vars_override_defaults(monkeypatch):
    monkeypatch.setenv("PCLY_SERVER_URL", "https://core.example.test")
    monkeypatch.setenv("PCLY_RELAY_URL", "wss://core.example.test")
    defaults = default_config()
    assert defaults["server_url"] == "https://core.example.test"
    assert defaults["relay_url"] == "wss://core.example.test"


def test_fresh_config_uses_hosted_defaults(tmp_path, monkeypatch):
    monkeypatch.delenv("PCLY_SERVER_URL", raising=False)
    monkeypatch.delenv("PCLY_RELAY_URL", raising=False)
    path = tmp_path / "config.json"
    cfg = Config(path)
    assert cfg.get_path("server_url") == DEFAULT_SERVER_URL
    assert cfg.get_path("relay_url") == DEFAULT_RELAY_URL
    assert cfg.get_path("config_version") == CONFIG_VERSION
    assert not path.exists()


def test_legacy_localhost_defaults_are_migrated_and_saved(tmp_path, monkeypatch):
    monkeypatch.delenv("PCLY_SERVER_URL", raising=False)
    monkeypatch.delenv("PCLY_RELAY_URL", raising=False)
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({
            "server_url": LEGACY_DEFAULT_SERVER_URL,
            "relay_url": LEGACY_DEFAULT_RELAY_URL,
            "device_id": "dev-123",
            "device_token": "secret-token",
            "language": "fa",
        }),
        encoding="utf-8",
    )
    cfg = Config(path)
    assert cfg.get_path("server_url") == DEFAULT_SERVER_URL
    assert cfg.get_path("relay_url") == DEFAULT_RELAY_URL
    assert cfg.get_path("config_version") == CONFIG_VERSION
    assert cfg.get_path("device_id") == "dev-123"
    assert cfg.get_path("device_token") == "secret-token"
    assert cfg.get_path("language") == "fa"

    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored["server_url"] == DEFAULT_SERVER_URL
    assert stored["relay_url"] == DEFAULT_RELAY_URL
    assert stored["config_version"] == CONFIG_VERSION
    assert stored["device_token"] == "secret-token"


def test_custom_urls_are_preserved_during_migration(tmp_path, monkeypatch):
    monkeypatch.delenv("PCLY_SERVER_URL", raising=False)
    monkeypatch.delenv("PCLY_RELAY_URL", raising=False)
    path = tmp_path / "config.json"
    custom = {
        "server_url": "https://my-own-core.example",
        "relay_url": "wss://my-own-core.example/relay",
    }
    path.write_text(json.dumps(custom), encoding="utf-8")
    cfg = Config(path)
    assert cfg.get_path("server_url") == custom["server_url"]
    assert cfg.get_path("relay_url") == custom["relay_url"]
    assert cfg.get_path("config_version") == CONFIG_VERSION
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored["server_url"] == custom["server_url"]
    assert stored["relay_url"] == custom["relay_url"]


def test_migration_replaces_only_legacy_values(tmp_path, monkeypatch):
    monkeypatch.delenv("PCLY_SERVER_URL", raising=False)
    monkeypatch.delenv("PCLY_RELAY_URL", raising=False)
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({
            "server_url": LEGACY_DEFAULT_SERVER_URL,
            "relay_url": "wss://my-own-relay.example",
        }),
        encoding="utf-8",
    )
    cfg = Config(path)
    assert cfg.get_path("server_url") == DEFAULT_SERVER_URL
    assert cfg.get_path("relay_url") == "wss://my-own-relay.example"


def test_migrated_config_keeps_later_explicit_localhost(tmp_path, monkeypatch):
    monkeypatch.delenv("PCLY_SERVER_URL", raising=False)
    monkeypatch.delenv("PCLY_RELAY_URL", raising=False)
    path = tmp_path / "config.json"
    cfg = Config(path)
    cfg.update({
        "server_url": LEGACY_DEFAULT_SERVER_URL,
        "relay_url": LEGACY_DEFAULT_RELAY_URL,
    })
    reloaded = Config(path)
    assert reloaded.get_path("server_url") == LEGACY_DEFAULT_SERVER_URL
    assert reloaded.get_path("relay_url") == LEGACY_DEFAULT_RELAY_URL


def test_env_overrides_stored_config(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({
            "config_version": CONFIG_VERSION,
            "server_url": "https://stored.example",
            "relay_url": "wss://stored.example",
        }),
        encoding="utf-8",
    )
    monkeypatch.setenv("PCLY_SERVER_URL", "https://env.example")
    monkeypatch.setenv("PCLY_RELAY_URL", "wss://env.example")
    cfg = Config(path)
    assert cfg.get_path("server_url") == "https://env.example"
    assert cfg.get_path("relay_url") == "wss://env.example"


def test_migrate_config_is_idempotent():
    stored = {
        "server_url": LEGACY_DEFAULT_SERVER_URL,
        "relay_url": LEGACY_DEFAULT_RELAY_URL,
    }
    assert migrate_config(stored) is True
    assert stored["server_url"] == DEFAULT_SERVER_URL
    assert stored["relay_url"] == DEFAULT_RELAY_URL
    assert migrate_config(stored) is False
    assert stored["server_url"] == DEFAULT_SERVER_URL


def test_invalid_config_file_falls_back_to_hosted_defaults(tmp_path, monkeypatch):
    monkeypatch.delenv("PCLY_SERVER_URL", raising=False)
    monkeypatch.delenv("PCLY_RELAY_URL", raising=False)
    path = tmp_path / "config.json"
    path.write_text("{not json", encoding="utf-8")
    cfg = Config(path)
    assert cfg.get_path("server_url") == config_module.DEFAULT_SERVER_URL
    assert cfg.get_path("relay_url") == config_module.DEFAULT_RELAY_URL
