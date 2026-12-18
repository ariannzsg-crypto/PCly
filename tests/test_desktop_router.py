"""Headless tests for the desktop command router and real services."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from desktop.core.config import Config  # noqa: E402
from desktop.core.router import CommandRouter  # noqa: E402
from desktop.services.fans import interpolate  # noqa: E402
from shared.protocol import METRIC_UNITS  # noqa: E402


def make_router(tmp_path):
    cfg = Config(tmp_path / "config.json")
    cfg.set_path("recording.output_dir", str(tmp_path / "out"))
    router = CommandRouter(cfg)
    events: list[tuple] = []
    router.set_notifier(lambda kind, severity, title, body: events.append((kind, severity, title, body)))
    return cfg, router, events


def test_metrics_are_real_or_none(tmp_path):
    cfg, router, events = make_router(tmp_path)
    res = router.handle("agent.ping")
    assert res["ok"] is True and res["data"]["pong"] is True

    res = router.handle("system.metrics")
    assert res["ok"] is True
    snap = res["data"]
    for key in METRIC_UNITS:
        assert key in snap, f"missing metric {key}"
    assert 0 <= snap["cpu_usage"] <= 100
    assert 0 <= snap["ram_usage"] <= 100
    assert snap["ram_used"] is not None and snap["ram_total"] is not None
    assert 0 <= snap["disk_usage"] <= 100
    assert snap["uptime_s"] is not None and snap["uptime_s"] >= 0
    assert snap["recording"] is False
    # FPS needs a capture backend; it must not be invented.
    assert snap["fps"] is None and snap["frame_time_ms"] is None

    detail = router.handle("hardware.snapshot")
    assert detail["ok"] is True
    data = detail["data"]
    assert data["sources"]["psutil"] is True
    assert isinstance(data["cpu"]["name"], str) and data["cpu"]["name"]
    assert data["gpu"]["control_available"] is False
    assert isinstance(data["disks"], list)
    assert isinstance(data["sensors"], list)
    # Without LibreHardwareMonitor every sensor is None, not a made-up number.
    if not data["sources"]["librehardwaremonitor"]:
        assert snap["cpu_temp"] is None and snap["gpu_usage"] is None and snap["fan_rpm"] is None


def test_gpu_tuning_is_coming_soon(tmp_path):
    _cfg, router, _events = make_router(tmp_path)
    res = router.handle("gpu.status")
    assert res["ok"] is True
    tuning = res["data"]["tuning"]
    assert tuning["enabled"] is False
    assert tuning["status"] == "coming_soon"
    assert "GPU Overclock" in tuning["features"]
    assert len(tuning["features"]) == 7
    # No tuning command exists at all.
    assert router.handle("gpu.overclock", {"confirm": True}) == {"ok": False, "error": "unknown_action"}


def test_fans_control_only_when_supported(tmp_path):
    _cfg, router, _events = make_router(tmp_path)
    res = router.handle("fan.status")
    assert res["ok"] is True
    status = res["data"]
    assert status["modes"] == ["silent", "balanced", "performance", "custom"]
    assert router.handle("fan.set_mode", {"mode": "turbo"}) == {"ok": False, "error": "invalid_mode"}
    if not status["controllable"]:
        assert router.handle("fan.set_mode", {"mode": "silent"}) == {"ok": False, "error": "fan_control_unavailable"}
    saved = router.handle("fan.set_profile", {"name": "Quiet", "curve": [[30, 20], [80, 90]]})
    assert saved["ok"] is True and "Quiet" in saved["data"]["profiles"]
    assert router.handle("fan.set_profile", {"name": "Bad", "curve": [[200, 50], [10, 20]]})["error"] == "invalid_curve"
    assert interpolate([[30, 20], [80, 90]], 30) == 20
    assert interpolate([[30, 20], [80, 90]], 80) == 90
    assert 20 < interpolate([[30, 20], [80, 90]], 55) < 90


def test_rgb_reports_backend_honestly(tmp_path):
    _cfg, router, _events = make_router(tmp_path)
    res = router.handle("rgb.devices")
    assert res["ok"] is True
    data = res["data"]
    assert data["backend"]["openrgb_available"] == (data["backend"]["openrgb_path"] is not None)
    if not data["available"]:
        assert data["devices"] == []
    # Invalid color is rejected before any backend call.
    assert router.handle("rgb.set_color", {"device_id": "openrgb:0", "color": "red"})["error"] == "invalid_color"


def test_file_manager_safety(tmp_path):
    _cfg, router, _events = make_router(tmp_path)
    out = tmp_path / "out"
    out.mkdir(parents=True, exist_ok=True)
    clip = out / "clip.mp4"
    clip.write_bytes(b"0123456789")
    shots = out / "screenshots"
    shots.mkdir(exist_ok=True)
    (shots / "shot.png").write_bytes(b"pngdata")

    listing = router.handle("files.list", {})
    assert listing["ok"] is True
    names = {f["name"] for f in listing["data"]["files"]}
    assert names == {"clip.mp4", "shot.png"}
    filtered = router.handle("files.list", {"kind": "screenshots", "query": "shot"})
    assert [f["name"] for f in filtered["data"]["files"]] == ["shot.png"]

    # Paths outside the PCly output folder are refused.
    outside = str(ROOT / "README.md")
    (tmp_path / "outside.txt").write_text("x")
    forbidden = router.handle("files.preview", {"path": str(tmp_path / "outside.txt")})
    assert forbidden == {"ok": False, "error": "path_not_allowed"}
    assert router.handle("files.list", {"kind": "recordings"})["data"]["count"] == 1
    assert outside  # keep the constant used

    # Delete and move need confirmation.
    assert router.handle("files.delete", {"path": str(clip)})["error"] == "confirmation_required"
    assert router.handle("files.move", {"path": str(clip), "destination_dir": "clips"})["error"] == "confirmation_required"
    moved = router.handle("files.move", {"path": str(clip), "destination_dir": "clips", "confirm": True})
    assert moved["ok"] is True and (out / "clips" / "clip.mp4").is_file()
    escape = router.handle("files.move", {"path": str(out / "clips" / "clip.mp4"), "destination_dir": "../escape", "confirm": True})
    assert escape["error"] == "path_not_allowed"
    deleted = router.handle("files.delete", {"path": str(out / "clips" / "clip.mp4"), "confirm": True})
    assert deleted["ok"] is True and not (out / "clips" / "clip.mp4").exists()

    preview = router.handle("files.preview", {"path": str(shots / "shot.png")})
    if router.recorder.ffmpeg_path():
        assert preview["data"]["inline"] is True
    assert router.handle("files.send_telegram", {"path": str(shots / "shot.png")})["error"] == "device_not_linked"


def test_windows_and_network_and_gaming(tmp_path):
    _cfg, router, events = make_router(tmp_path)
    assert router.handle("windows.power", {"action": "shutdown"})["error"] == "confirmation_required"
    assert router.handle("windows.power", {"action": "selfdestruct", "confirm": True})["error"] == "invalid_power_action"
    startup = router.handle("windows.startup.list")
    assert startup["ok"] is True and isinstance(startup["data"]["items"], list)

    net = router.handle("network.status")
    assert net["ok"] is True
    assert net["data"]["per_app"]["supported"] is False
    assert isinstance(net["data"]["interfaces"], list)

    gaming = router.handle("gaming.list")
    assert gaming["ok"] is True
    assert isinstance(gaming["data"]["games"], list)
    assert gaming["data"]["fps_available"] in (False, True)
    saved = router.handle("gaming.profile.save", {"game_id": "cs2", "profile_name": "Competitive",
                                                  "settings": {"resolution": "1440p", "fps_limit": 240, "notes": "low settings"}})
    assert saved["ok"] is True
    assert saved["data"]["profile"]["settings"]["fps_limit"] == 240
    history = router.handle("gaming.history")
    assert history["ok"] is True and isinstance(history["data"]["sessions"], list)


def test_monitor_alerts_and_cooldown(tmp_path):
    _cfg, router, events = make_router(tmp_path)
    fake = {"cpu_temp": 97.0, "gpu_temp": 92.0, "ping_ms": None, "cpu_usage": 40.0, "ram_usage": 50.0,
            "uptime_s": 7200.0, "disk_usage": 30.0, "fps": None, "frame_time_ms": None}
    router.telemetry = lambda: dict(fake)  # type: ignore[assignment]
    router.monitor.tick()
    kinds = [e[0] for e in events]
    assert "cpu_temp_high" in kinds and "gpu_temp_high" in kinds
    # Cooldown: a second tick does not repeat the same alert.
    router.monitor.tick()
    assert [e[0] for e in events].count("cpu_temp_high") == 1
    # Three failing ping samples raise internet_down once.
    for _ in range(3):
        router.monitor.tick()
    assert [e[0] for e in events].count("internet_down") == 1
    # Recovery alert.
    fake["ping_ms"] = 12.0
    router.monitor.tick()
    assert "internet_up" in [e[0] for e in events]
    notes = router.handle("notifications.list")["data"]["notifications"]
    assert notes and notes[0]["title"] == "Internet connection restored"
    assert router.monitor._summary(fake).startswith("Uptime: 2.0 h")
