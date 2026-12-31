"""Headless tests for desktop UI plumbing: translations, stylesheet, update controller."""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from desktop.app import ui_assets  # noqa: E402
from desktop.core import i18n, themes, updater  # noqa: E402
from desktop.core.config import Config  # noqa: E402
from desktop.core.updater import ReleaseAsset, ReleaseInfo, UpdateCheck, UpdateError  # noqa: E402


@pytest.fixture(scope="module")
def qt_app():
    from PySide6.QtCore import QCoreApplication

    app = QCoreApplication.instance() or QCoreApplication([])
    yield app
    from PySide6.QtCore import QThreadPool

    QThreadPool.globalInstance().waitForDone(3000)


def wait_until(predicate, timeout: float = 5.0) -> bool:
    from PySide6.QtCore import QCoreApplication

    deadline = time.time() + timeout
    while time.time() < deadline:
        QCoreApplication.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    QCoreApplication.processEvents()
    return bool(predicate())


def sample_release(tag: str = "v1.2.0", with_asset: bool = True) -> ReleaseInfo:
    asset = ReleaseAsset("PCly.exe", "https://github.com/ariannzsg-crypto/PCly/releases/download/v1.2.0/PCly.exe", 2048) if with_asset else None
    return ReleaseInfo(
        tag=tag,
        version=tag.lstrip("vV"),
        title=f"PCly {tag}",
        notes="## Notes\n- Shiny new UI",
        page_url="https://github.com/ariannzsg-crypto/PCly/releases/tag/v1.2.0",
        published_at="2026-12-30T10:00:00Z",
        asset=asset,
    )


# ---------- translations and stylesheet ----------
def test_update_error_translations_exist_for_every_error_code():
    for code in updater.ERROR_CODES:
        entry = i18n.STRINGS.get(f"update.err.{code}")
        assert entry, f"missing translation for update.err.{code}"
        assert entry.get("en") and entry.get("fa")
    for key in ("update.section", "update.check", "update.download", "update.install", "update.source_mode", "update.banner_title", "dash.ping", "nav.section"):
        entry = i18n.STRINGS.get(key)
        assert entry and entry.get("en") and entry.get("fa"), key


def test_stylesheet_is_rtl_aware_and_uses_assets(tmp_path, monkeypatch):
    monkeypatch.setenv("PCLY_CONFIG_DIR", str(tmp_path))
    theme = themes.effective_theme({})
    assets = ui_assets.ensure_ui_assets(theme["colors"])
    assert set(assets) == {"chevron_down", "chevron_up", "check", "toggle_off", "toggle_on"}
    for path in assets.values():
        assert Path(path).exists()
        assert Path(path).read_text(encoding="utf-8").startswith("<svg")
    ltr = themes.build_qss(theme, {}, rtl=False, assets=assets)
    rtl = themes.build_qss(theme, {}, rtl=True, assets=assets)
    assert "text-align: left;" in ltr and "text-align: right;" in rtl
    assert "padding-right: 32px;" in ltr and "padding-left: 32px;" in rtl
    assert "QFrame#UpdateBanner" in ltr and "QLabel#BadgeSuccess" in ltr
    assert "image: url(" in ltr and "toggle-on" in ltr
    # A theme change produces a fresh asset set and prunes the old files.
    changed = ui_assets.ensure_ui_assets({**theme["colors"], "primary": "#00aaff"})
    assert set(changed) == set(assets)
    assert all(changed[key] != assets[key] for key in ("chevron_down", "toggle_on"))
    assert len(list((tmp_path / "ui-assets").glob("*.svg"))) == 5


def test_all_translations_have_english_and_persian_text():
    missing = [key for key, entry in i18n.STRINGS.items() if not entry.get("en") or not entry.get("fa")]
    assert not missing
    used = set()
    for path in (ROOT / "desktop").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        used.update(re.findall(r'\bt\(\s*["\']([a-zA-Z0-9_.]+)["\']', text))
    assert not sorted(key for key in used if key not in i18n.STRINGS)


def test_default_theme_uses_violet_teal_palette_and_catalog_matches():
    theme = themes.effective_theme({})
    colors = theme["colors"]
    assert theme["id"] == "midnight-glass"
    assert colors["primary"] == "#7c5cff"
    assert colors["success"] == "#2dd4a8"
    assert colors["bg"] == "#08080d"
    catalog = json.loads((ROOT / "shared" / "themes.json").read_text(encoding="utf-8"))
    web = json.loads((ROOT / "web" / "lib" / "themes.json").read_text(encoding="utf-8"))
    entry = next(item for item in catalog["themes"] if item["id"] == "midnight-glass")
    assert entry["colors"]["primary"] == "#7c5cff" and entry["colors"]["success"] == "#2dd4a8"
    assert catalog == web
    light = themes.effective_theme({"mode": "light"})
    assert light["mode"] == "light" and light["colors"]["bg"].startswith("#f")
    assert light["colors"]["text"] in themes.build_qss(light, {})


def test_footer_status_covers_every_update_state(qt_app, tmp_path, monkeypatch):
    from desktop.app.updates_ui import footer_status

    controller, _cfg = make_controller(tmp_path, monkeypatch)
    controller.release = sample_release()
    titles = {}
    for state in ("idle", "checking", "up_to_date", "available", "downloading", "ready", "installing", "error"):
        controller.state = state
        for lang in ("en", "fa"):
            info = footer_status(controller, lang)
            assert info["title"] and info["detail"], (state, lang)
            assert "{" not in info["title"] and "{" not in info["detail"], (state, lang)
            titles[(state, lang)] = info["title"]
    assert titles[("available", "en")] != titles[("idle", "en")]
    assert titles[("ready", "fa")] != titles[("idle", "fa")]
    assert footer_status(controller, "en")["card_state"] == "error"


# ---------- update controller ----------
def make_controller(tmp_path, monkeypatch):
    from desktop.app.updates_ui import UpdateController

    monkeypatch.setenv("PCLY_CONFIG_DIR", str(tmp_path))
    cfg = Config(tmp_path / "config.json")
    return UpdateController(cfg), cfg


def test_controller_check_available_dismiss_and_banner_state(qt_app, tmp_path, monkeypatch):
    controller, cfg = make_controller(tmp_path, monkeypatch)
    release = sample_release()
    monkeypatch.setattr(updater, "check_for_update", lambda version=updater.APP_VERSION, **kw: UpdateCheck(version, release, True))
    controller.check()
    assert controller.state == "checking"
    assert wait_until(lambda: controller.state == "available")
    assert controller.release is release
    assert controller.is_dismissed is False
    controller.dismiss()
    assert controller.is_dismissed is True
    assert cfg.get_path("updates.dismissed_version") == "1.2.0"
    assert cfg.get_path("updates.last_checked")


def test_controller_check_up_to_date_and_error_states(qt_app, tmp_path, monkeypatch):
    controller, _cfg = make_controller(tmp_path, monkeypatch)
    monkeypatch.setattr(updater, "check_for_update", lambda version=updater.APP_VERSION, **kw: UpdateCheck(version, sample_release("v1.0.0"), False))
    controller.check()
    assert wait_until(lambda: controller.state == "up_to_date")

    def offline(version=updater.APP_VERSION, **kw):
        raise UpdateError("offline", "no route")

    monkeypatch.setattr(updater, "check_for_update", offline)
    controller.check()
    assert wait_until(lambda: controller.state == "error")
    assert controller.error_code == "offline"

    controller.check(auto=True)
    assert wait_until(lambda: controller.state == "idle")
    assert controller.error_code == "offline"


def test_controller_download_progress_ready_and_install_guard(qt_app, tmp_path, monkeypatch):
    controller, _cfg = make_controller(tmp_path, monkeypatch)
    release = sample_release()
    monkeypatch.setattr(updater, "check_for_update", lambda version=updater.APP_VERSION, **kw: UpdateCheck(version, release, True))
    controller.check()
    assert wait_until(lambda: controller.state == "available")

    target = tmp_path / "updates" / "PCly-1.2.exe"

    def fake_download(rel, progress=None, cancel_event=None, **kw):
        if progress:
            progress(1024, 2048)
            progress(2048, 2048)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"exe")
        return target

    monkeypatch.setattr(updater, "download_update", fake_download)
    controller.download()
    assert controller.state == "downloading"
    assert wait_until(lambda: controller.state == "ready")
    assert controller.downloaded_path == target
    assert controller.downloaded == 2048 and controller.total == 2048

    monkeypatch.setattr(updater, "can_self_install", lambda: False)
    with pytest.raises(UpdateError) as info:
        controller.install()
    assert info.value.code == "not_packaged"

    monkeypatch.setattr(updater, "can_self_install", lambda: True)
    monkeypatch.setattr(updater, "running_executable", lambda: tmp_path / "PCly.exe")
    launched = {}

    def fake_install(new_exe, current_exe=None, pid=None, **kw):
        launched.update(new_exe=new_exe, current_exe=current_exe, pid=pid)
        return updater.InstallPaths(current_exe, Path(new_exe), tmp_path / "PCly.old.exe", tmp_path / "updates")

    monkeypatch.setattr(updater, "install_update", fake_install)
    controller.install()
    assert controller.state == "installing"
    assert launched["new_exe"] == target
    assert launched["current_exe"] == tmp_path / "PCly.exe"
    assert isinstance(launched["pid"], int)


def test_controller_download_failure_and_missing_asset(qt_app, tmp_path, monkeypatch):
    controller, _cfg = make_controller(tmp_path, monkeypatch)
    no_asset = sample_release(with_asset=False)
    monkeypatch.setattr(updater, "check_for_update", lambda version=updater.APP_VERSION, **kw: UpdateCheck(version, no_asset, True))
    controller.check()
    assert wait_until(lambda: controller.state == "available")
    controller.download()
    assert controller.state == "error"
    assert controller.error_code == "no_asset"

    release = sample_release()
    monkeypatch.setattr(updater, "check_for_update", lambda version=updater.APP_VERSION, **kw: UpdateCheck(version, release, True))
    controller.check()
    assert wait_until(lambda: controller.state == "available")

    def failing_download(rel, progress=None, cancel_event=None, **kw):
        raise UpdateError("checksum_mismatch", "bad hash")

    monkeypatch.setattr(updater, "download_update", failing_download)
    controller.download()
    assert wait_until(lambda: controller.state == "error")
    assert controller.error_code == "checksum_mismatch"


# ---------- bundled Persian typography ----------
def test_bundled_vazirmatn_fonts_and_rtl_stylesheet(tmp_path, monkeypatch):
    from desktop.app import fonts

    monkeypatch.setenv("PCLY_CONFIG_DIR", str(tmp_path))
    folder = ROOT / "desktop" / "assets" / "fonts"
    for name in ("Regular", "Medium", "SemiBold", "Bold", "ExtraBold"):
        assert name in "".join(fonts.FONT_FILES) or f"Vazirmatn-{name}.ttf" in fonts.FONT_FILES
        path = folder / f"Vazirmatn-{name}.ttf"
        assert path.exists() and path.stat().st_size > 50_000
    license_text = (folder / "OFL.txt").read_text(encoding="utf-8")
    assert "SIL Open Font License" in license_text and "Vazirmatn" in license_text
    assert fonts.font_families(rtl=True)[0] == "Vazirmatn"
    assert fonts.font_families(rtl=False)[0] == "Segoe UI"

    theme = themes.effective_theme({})
    ltr = themes.build_qss(theme, {}, rtl=False)
    rtl = themes.build_qss(theme, {}, rtl=True)
    assert 'font-family: "Vazirmatn", "Segoe UI", "Tahoma", sans-serif;' in rtl
    assert 'font-family: "Segoe UI", "Vazirmatn", "Tahoma", sans-serif;' in ltr
    assert "font-size: 13.5px;" in rtl and "font-size: 13px;" in ltr
    assert "QLabel#PageTitle { font-size: 25px; font-weight: 800; }" in rtl
    assert "letter-spacing: 1.2px;" in ltr and "letter-spacing: 1.2px;" not in rtl


def test_bundled_font_registers_with_qt(tmp_path):
    import subprocess

    script = (
        "import os, sys; os.environ['QT_QPA_PLATFORM']='offscreen';"
        "from PySide6.QtWidgets import QApplication;"
        "app = QApplication([]);"
        "from desktop.app.fonts import load_fonts;"
        "families = load_fonts();"
        "print('FAMILIES:' + ','.join(families))"
    )
    env = dict(os.environ)
    env["PCLY_CONFIG_DIR"] = str(tmp_path)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["PYTHONIOENCODING"] = "utf-8"
    completed = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert completed.returncode == 0, completed.stderr
    assert "FAMILIES:Vazirmatn" in completed.stdout
