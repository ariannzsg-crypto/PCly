"""Unit tests for the in-app updater (version checks, download, install planning)."""
from __future__ import annotations

import base64
import hashlib
import os
import subprocess
import sys
import threading
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from desktop.core import updater  # noqa: E402
from desktop.core.updater import (  # noqa: E402
    ReleaseAsset,
    ReleaseInfo,
    UpdateError,
    build_install_script,
    check_for_update,
    cleanup_old_versions,
    compare_versions,
    download_update,
    encode_powershell_command,
    install_update,
    is_newer,
    normalize_version,
    parse_checksum_text,
    parse_release,
    parse_version,
    plan_install,
    update_file_name,
)


def release_payload(tag: str = "v1.2.0", size: int = 11, body: str = "## What's new\n- Faster UI") -> dict:
    return {
        "tag_name": tag,
        "name": f"PCly {tag}",
        "body": body,
        "html_url": "https://github.com/ariannzsg-crypto/PCly/releases/tag/v1.2.0",
        "published_at": "2026-12-30T10:00:00Z",
        "assets": [
            {
                "name": "PCly.exe",
                "browser_download_url": "https://github.com/ariannzsg-crypto/PCly/releases/download/v1.2.0/PCly.exe",
                "size": size,
            }
        ],
    }


def make_release(tag: str = "v1.2.0", size: int | None = 11, checksum: ReleaseAsset | None = None) -> ReleaseInfo:
    return ReleaseInfo(
        tag=tag,
        version=normalize_version(tag),
        title=f"PCly {tag}",
        notes="Notes",
        page_url="https://github.com/ariannzsg-crypto/PCly/releases/tag/v1.2.0",
        published_at="2026-12-30T10:00:00Z",
        asset=ReleaseAsset(
            name="PCly.exe",
            url="https://github.com/ariannzsg-crypto/PCly/releases/download/v1.2.0/PCly.exe",
            size=size,
        ),
        checksum_asset=checksum,
    )


def mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


# ---------- version parsing and comparison ----------
@pytest.mark.parametrize(
    "text,expected",
    [
        ("1.0.0", (1,)),
        ("v1.0.0", (1,)),
        ("V2.3.1", (2, 3, 1)),
        (" 1.2 ", (1, 2)),
        ("1.2.0", (1, 2)),
        ("v1.2.3-beta.1", (1, 2, 3)),
        ("1.2.3+meta", (1, 2, 3)),
        ("0.0.1", (0, 0, 1)),
    ],
)
def test_parse_version_accepts_tags_and_numbers(text, expected):
    assert parse_version(text) == expected


@pytest.mark.parametrize("text", ["", "abc", "v", "1..2", "release-1.0", None, "1.0.0.0.0.x"])
def test_parse_version_rejects_garbage(text):
    with pytest.raises(ValueError):
        parse_version(text)


def test_version_comparison_and_normalization():
    assert normalize_version("v1.2.0") == "1.2"
    assert compare_versions("1.0.0", "1.0.0") == 0
    assert compare_versions("v1.0.0", "1.0") == 0
    assert compare_versions("1.0.1", "1.0.0") == 1
    assert compare_versions("1.10", "1.9") == 1
    assert compare_versions("0.9.9", "1.0.0") == -1
    assert is_newer("v1.1.0", "1.0.0") is True
    assert is_newer("1.0.0", "1.0.0") is False
    assert is_newer("1.0.0", "1.0.1") is False


# ---------- release parsing ----------
def test_parse_release_extracts_asset_notes_and_checksum():
    payload = release_payload()
    payload["assets"].append({
        "name": "PCly.exe.sha256",
        "browser_download_url": "https://github.com/ariannzsg-crypto/PCly/releases/download/v1.2.0/PCly.exe.sha256",
        "size": 80,
    })
    release = parse_release(payload)
    assert release.tag == "v1.2.0"
    assert release.version == "1.2.0"
    assert release.title == "PCly v1.2.0"
    assert "Faster UI" in release.notes
    assert release.asset is not None
    assert release.asset.name == "PCly.exe"
    assert release.asset.size == 11
    assert release.checksum_asset is not None
    assert release.checksum_asset.name == "PCly.exe.sha256"


def test_parse_release_without_v_prefix_and_without_asset():
    payload = release_payload(tag="2.0.0")
    payload["assets"] = []
    release = parse_release(payload)
    assert release.version == "2.0.0"
    assert release.asset is None
    assert release.checksum_asset is None
    assert release.page_url.startswith("https://github.com/")


@pytest.mark.parametrize("payload", [None, [], {}, {"tag_name": ""}, {"tag_name": "not-a-version"}])
def test_parse_release_rejects_malformed(payload):
    with pytest.raises(UpdateError) as info:
        parse_release(payload)
    assert info.value.code == "malformed_release"


def test_parse_release_tolerates_bad_assets_field():
    release = parse_release({"tag_name": "v1.0.0", "assets": "bad"})
    assert release.asset is None
    assert release.checksum_asset is None


# ---------- update check over mocked HTTP ----------
def test_check_for_update_available():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["headers"] = dict(request.headers)
        return httpx.Response(200, json=release_payload("v1.2.0"))

    with mock_client(handler) as client:
        check = check_for_update("1.0.0", client=client, token="test-token")
    assert check.update_available is True
    assert check.latest_version == "1.2.0"
    assert check.current_version == "1.0.0"
    assert seen["url"] == updater.RELEASES_API_URL
    assert seen["headers"]["user-agent"].startswith("PCly-Desktop/")
    assert seen["headers"]["accept"] == "application/vnd.github+json"
    assert seen["headers"]["authorization"] == "Bearer test-token"


def test_check_for_update_accepts_plain_tag_and_detects_same_version():
    with mock_client(lambda request: httpx.Response(200, json=release_payload("1.0.0", size=11))) as client:
        check = check_for_update("1.0.0", client=client, token="")
    assert check.update_available is False
    assert check.latest_version == "1.0.0"


def test_check_for_update_older_release_is_not_an_update():
    with mock_client(lambda request: httpx.Response(200, json=release_payload("v0.9.0"))) as client:
        check = check_for_update("1.0.0", client=client, token="")
    assert check.update_available is False


@pytest.mark.parametrize(
    "response,code",
    [
        (httpx.Response(404, json={"message": "Not Found"}), "no_release"),
        (httpx.Response(403, headers={"X-RateLimit-Remaining": "0"}, text="API rate limit exceeded"), "rate_limited"),
        (httpx.Response(429, text="too many"), "rate_limited"),
        (httpx.Response(500, text="boom"), "http_error"),
        (httpx.Response(200, text="not json"), "malformed_release"),
        (httpx.Response(200, json={"tag_name": "nope"}), "malformed_release"),
    ],
)
def test_check_for_update_error_mapping(response, code):
    with mock_client(lambda request: response) as client:
        with pytest.raises(UpdateError) as info:
            check_for_update("1.0.0", client=client, token="")
    assert info.value.code == code


def test_check_for_update_network_errors():
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out", request=request)

    def offline_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    with mock_client(timeout_handler) as client:
        with pytest.raises(UpdateError) as info:
            check_for_update("1.0.0", client=client, token="")
    assert info.value.code == "timeout"

    with mock_client(offline_handler) as client:
        with pytest.raises(UpdateError) as info:
            check_for_update("1.0.0", client=client, token="")
    assert info.value.code == "offline"


# ---------- checksum parsing ----------
def test_parse_checksum_text_variants():
    digest = "a" * 64
    other = "b" * 64
    assert parse_checksum_text(f"{digest}  PCly.exe\n{other}  other.exe", "PCly.exe") == digest
    assert parse_checksum_text(f"{digest} *PCly.exe", "PCly.exe") == digest
    assert parse_checksum_text(f"{digest.upper()}\n", "PCly.exe") == digest
    assert parse_checksum_text(f"{digest}  other.exe\n{other}  second.exe", "PCly.exe") is None
    assert parse_checksum_text("", "PCly.exe") is None


# ---------- download & verification ----------
def test_download_update_success_with_progress(tmp_path):
    body = b"new-pcly-exe"
    progress_calls: list[tuple[int, int | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "github.com"
        return httpx.Response(200, content=body, headers={"content-length": str(len(body))})

    release = make_release(size=len(body))
    with mock_client(handler) as client:
        path = download_update(release, dest_dir=tmp_path, client=client, progress=lambda done, total: progress_calls.append((done, total)))
    assert path == tmp_path / "PCly-1.2.exe"
    assert path.read_bytes() == body
    assert not list(tmp_path.glob("*.part"))
    assert progress_calls and progress_calls[-1] == (len(body), len(body))


def test_download_update_verifies_sha256_checksum(tmp_path):
    body = b"verified-payload"
    digest = hashlib.sha256(body).hexdigest()
    checksum_url = "https://github.com/ariannzsg-crypto/PCly/releases/download/v1.2.0/PCly.exe.sha256"

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == checksum_url:
            return httpx.Response(200, text=f"{digest}  PCly.exe\n")
        return httpx.Response(200, content=body)

    release = make_release(size=len(body), checksum=ReleaseAsset("PCly.exe.sha256", checksum_url, 80))
    with mock_client(handler) as client:
        path = download_update(release, dest_dir=tmp_path, client=client)
    assert path.read_bytes() == body

    bad = "0" * 64

    def bad_handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == checksum_url:
            return httpx.Response(200, text=f"{bad}  PCly.exe\n")
        return httpx.Response(200, content=body)

    bad_dir = tmp_path / "bad"
    with mock_client(bad_handler) as client:
        with pytest.raises(UpdateError) as info:
            download_update(release, dest_dir=bad_dir, client=client)
    assert info.value.code == "checksum_mismatch"
    assert not (bad_dir / "PCly-1.2.exe").exists()
    assert not list(bad_dir.glob("*.part"))


def test_download_update_size_mismatch_removes_partial_file(tmp_path):
    release = make_release(size=999)
    with mock_client(lambda request: httpx.Response(200, content=b"short")) as client:
        with pytest.raises(UpdateError) as info:
            download_update(release, dest_dir=tmp_path, client=client)
    assert info.value.code == "size_mismatch"
    assert not list(tmp_path.glob("PCly-*"))
    assert not list(tmp_path.glob("*.part"))


def test_download_update_cancel_removes_partial_file(tmp_path):
    cancel = threading.Event()
    cancel.set()
    release = make_release(size=5)
    with mock_client(lambda request: httpx.Response(200, content=b"hello")) as client:
        with pytest.raises(UpdateError) as info:
            download_update(release, dest_dir=tmp_path, client=client, cancel_event=cancel)
    assert info.value.code == "cancelled"
    assert not list(tmp_path.glob("PCly-*"))


def test_download_update_requires_asset_and_handles_http_errors(tmp_path):
    release = ReleaseInfo("v1.2.0", "1.2", "PCly", "", updater.RELEASES_PAGE_URL, "", None, None)
    with pytest.raises(UpdateError) as info:
        download_update(release, dest_dir=tmp_path)
    assert info.value.code == "no_asset"

    with mock_client(lambda request: httpx.Response(500)) as client:
        with pytest.raises(UpdateError) as info:
            download_update(make_release(), dest_dir=tmp_path, client=client)
    assert info.value.code == "download_failed"


def test_update_file_name_normalizes_tag():
    assert update_file_name("v1.2.0") == "PCly-1.2.exe"
    assert update_file_name("2.0.1") == "PCly-2.0.1.exe"


# ---------- install planning and swap helper ----------
def test_plan_install_builds_backup_path_and_validates(tmp_path):
    target = tmp_path / "PCly.exe"
    target.write_bytes(b"old")
    new = tmp_path / "updates" / "PCly-1.2.exe"
    new.parent.mkdir()
    new.write_bytes(b"new")
    paths = plan_install(new, current_exe=target, base_dir=tmp_path / "cfg")
    assert paths.current_exe == target
    assert paths.new_exe == new
    assert paths.backup_exe == tmp_path / "PCly.old.exe"
    assert paths.updates_dir == tmp_path / "cfg" / "updates"
    assert paths.updates_dir.exists()

    with pytest.raises(UpdateError) as info:
        plan_install(tmp_path / "missing.exe", current_exe=target, base_dir=tmp_path / "cfg")
    assert info.value.code == "missing_download"

    with pytest.raises(UpdateError) as info:
        plan_install(new, current_exe=tmp_path / "PCly.txt", base_dir=tmp_path / "cfg")
    assert info.value.code == "invalid_target"

    with pytest.raises(UpdateError) as info:
        plan_install(new, current_exe=new, base_dir=tmp_path / "cfg")
    assert info.value.code == "invalid_target"


def test_install_script_swaps_after_process_exit_and_rolls_back(tmp_path):
    target = tmp_path / "PCly.exe"
    target.write_bytes(b"old")
    new = tmp_path / "PCly-1.2.exe"
    new.write_bytes(b"new")
    paths = plan_install(new, current_exe=target, base_dir=tmp_path / "cfg")
    script = build_install_script(paths, pid=4321)
    assert "Wait-Process -Id 4321 -Timeout 90" in script
    assert f"$target = '{target}'" in script
    assert f"$new = '{new}'" in script
    assert f"$old = '{paths.backup_exe}'" in script
    assert "Move-Item -LiteralPath $target -Destination $old -Force" in script
    assert "Move-Item -LiteralPath $new -Destination $target -Force" in script
    assert "Start-Process -FilePath $target" in script
    assert "Move-Item -LiteralPath $old -Destination $target" in script  # rollback branch
    encoded = encode_powershell_command(script)
    assert base64.b64decode(encoded).decode("utf-16-le") == script

    odd = tmp_path / "O'Brien" / "PCly.exe"
    odd.parent.mkdir()
    odd.write_bytes(b"old")
    odd_paths = plan_install(new, current_exe=odd, base_dir=tmp_path / "cfg")
    odd_script = build_install_script(odd_paths, pid=None)
    assert "O''Brien" in odd_script
    assert "Wait-Process" not in odd_script


def test_install_update_launches_encoded_helper(tmp_path):
    target = tmp_path / "PCly.exe"
    target.write_bytes(b"old")
    new = tmp_path / "PCly-1.2.exe"
    new.write_bytes(b"new")
    captured: list[str] = []
    paths = install_update(new, current_exe=target, base_dir=tmp_path / "cfg", pid=99, launcher=captured.append)
    assert len(captured) == 1
    decoded = base64.b64decode(captured[0]).decode("utf-16-le")
    assert str(target) in decoded and str(new) in decoded and "Wait-Process -Id 99" in decoded
    assert paths.backup_exe.name == "PCly.old.exe"


def test_launch_flags_hide_console_without_detached_process(monkeypatch):
    monkeypatch.setattr(updater.sys, "platform", "win32")
    flags = updater._creation_flags()
    assert flags & getattr(subprocess, "CREATE_NO_WINDOW", 0)
    assert flags & getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    assert not flags & getattr(subprocess, "DETACHED_PROCESS", 0)


def test_install_update_refuses_when_running_from_source(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "is_frozen", lambda: False)
    new = tmp_path / "PCly-1.2.exe"
    new.write_bytes(b"new")
    with pytest.raises(UpdateError) as info:
        install_update(new, base_dir=tmp_path / "cfg")
    assert info.value.code == "not_packaged"
    assert updater.can_self_install() is False


def test_cleanup_old_versions_removes_backups_and_stale_installers(tmp_path):
    cfg = tmp_path / "cfg"
    updates = cfg / "updates"
    updates.mkdir(parents=True)
    old_installer = updates / "PCly-1.0.exe"
    new_installer = updates / "PCly-1.2.exe"
    old_installer.write_bytes(b"old")
    new_installer.write_bytes(b"new")
    os.utime(old_installer, (1000, 1000))
    os.utime(new_installer, (2000, 2000))
    part = updates / "PCly-2.0.exe.part"
    part.write_bytes(b"partial")
    exe = tmp_path / "PCly.exe"
    exe.write_bytes(b"running")
    backup = tmp_path / "PCly.old.exe"
    backup.write_bytes(b"old")
    removed = cleanup_old_versions(base_dir=cfg, current_exe=exe)
    assert new_installer.exists()
    assert not old_installer.exists()
    assert not part.exists()
    assert not backup.exists()
    assert exe.exists()
    assert set(removed) == {old_installer, part, backup}
