"""In-app update support for PCly Desktop: version checks, download and safe self-install."""
from __future__ import annotations

import base64
import hashlib
import os
import re
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import httpx

from .config import APP_VERSION, config_dir

REPO_SLUG = "ariannzsg-crypto/PCly"
RELEASES_API_URL = f"https://api.github.com/repos/{REPO_SLUG}/releases/latest"
RELEASES_PAGE_URL = f"https://github.com/{REPO_SLUG}/releases/latest"
ASSET_NAME = "PCly.exe"
DEFAULT_TIMEOUT = 8.0
USER_AGENT = f"PCly-Desktop/{APP_VERSION}"

CHECKSUM_NAMES = {
    "checksums.txt",
    "checksum.txt",
    "sha256sums.txt",
    "sha256sums",
    "sha256.txt",
    "sha256sum.txt",
}

ERROR_CODES = {
    "timeout",
    "offline",
    "rate_limited",
    "no_release",
    "malformed_release",
    "http_error",
    "no_asset",
    "download_failed",
    "size_mismatch",
    "checksum_failed",
    "checksum_invalid",
    "checksum_mismatch",
    "cancelled",
    "missing_download",
    "not_packaged",
    "invalid_target",
}


class UpdateError(Exception):
    """Structured update failure carrying a stable machine-readable code."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail

    def __str__(self) -> str:
        return self.code


# ---------- version parsing ----------
_VERSION_RE = re.compile(r"^\s*[vV]?(\d+(?:\.\d+)*)(?:[-+_].*)?\s*$")


def parse_version(text: str) -> tuple[int, ...]:
    """Parse tags like ``v1.2.3`` or ``1.2`` into a comparable integer tuple."""
    if not isinstance(text, str):
        raise ValueError("invalid_version")
    match = _VERSION_RE.match(text)
    if not match:
        raise ValueError(f"invalid_version: {text!r}")
    parts = [int(part) for part in match.group(1).split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def normalize_version(text: str) -> str:
    return ".".join(str(part) for part in parse_version(text))


def compare_versions(left: str, right: str) -> int:
    """Return -1, 0 or 1 comparing two version strings."""
    a = parse_version(left)
    b = parse_version(right)
    width = max(len(a), len(b))
    a += (0,) * (width - len(a))
    b += (0,) * (width - len(b))
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def is_newer(latest: str, current: str) -> bool:
    return compare_versions(latest, current) > 0


# ---------- release parsing ----------
@dataclass(frozen=True)
class ReleaseAsset:
    name: str
    url: str
    size: int | None = None


@dataclass(frozen=True)
class ReleaseInfo:
    tag: str
    version: str
    title: str
    notes: str
    page_url: str
    published_at: str
    asset: ReleaseAsset | None = None
    checksum_asset: ReleaseAsset | None = None


@dataclass(frozen=True)
class UpdateCheck:
    current_version: str
    release: ReleaseInfo | None
    update_available: bool

    @property
    def latest_version(self) -> str | None:
        return self.release.version if self.release else None


def _clean_url(value: Any) -> str:
    text = str(value or "").strip()
    parsed = urlparse(text)
    if parsed.scheme not in {"https", "http"} or not parsed.netloc:
        return ""
    return text


def _asset_size(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        size = int(value)
    except (TypeError, ValueError):
        return None
    return size if size > 0 else None


def _is_checksum_asset(name: str) -> bool:
    lowered = name.lower()
    if lowered in CHECKSUM_NAMES:
        return True
    if lowered.startswith("pcly.exe") and ("sha" in lowered or "checksum" in lowered):
        return True
    return False


def parse_release(data: Any) -> ReleaseInfo:
    """Turn a GitHub release payload into a ReleaseInfo, raising UpdateError when malformed."""
    if not isinstance(data, dict):
        raise UpdateError("malformed_release", "payload is not an object")
    tag = str(data.get("tag_name") or "").strip()
    if not tag:
        raise UpdateError("malformed_release", "missing tag_name")
    try:
        parse_version(tag)
    except ValueError:
        raise UpdateError("malformed_release", f"bad tag {tag!r}") from None
    version = tag.lstrip("vV").strip()

    assets_raw = data.get("assets")
    assets = assets_raw if isinstance(assets_raw, list) else []
    asset: ReleaseAsset | None = None
    checksum_asset: ReleaseAsset | None = None
    for item in assets:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        url = _clean_url(item.get("browser_download_url"))
        if not name or not url:
            continue
        candidate = ReleaseAsset(name=name, url=url, size=_asset_size(item.get("size")))
        if name.lower() == ASSET_NAME.lower() and asset is None:
            asset = candidate
        elif _is_checksum_asset(name) and checksum_asset is None:
            checksum_asset = candidate

    return ReleaseInfo(
        tag=tag,
        version=version,
        title=str(data.get("name") or f"PCly {tag}").strip(),
        notes=str(data.get("body") or ""),
        page_url=_clean_url(data.get("html_url")) or RELEASES_PAGE_URL,
        published_at=str(data.get("published_at") or ""),
        asset=asset,
        checksum_asset=checksum_asset,
    )


def _auth_headers(token: str | None = None) -> dict[str, str]:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    resolved = token if token is not None else os.environ.get("GITHUB_TOKEN")
    if resolved:
        headers["Authorization"] = f"Bearer {resolved}"
    return headers


def _make_client(timeout: float) -> httpx.Client:
    return httpx.Client(timeout=timeout, follow_redirects=True)


def check_for_update(
    current_version: str = APP_VERSION,
    *,
    client: httpx.Client | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    token: str | None = None,
) -> UpdateCheck:
    """Ask GitHub for the latest release and compare it with the running version."""
    headers = _auth_headers(token)
    owns_client = client is None
    http = client if client is not None else _make_client(timeout)
    try:
        try:
            response = http.get(RELEASES_API_URL, headers=headers, timeout=timeout)
        except httpx.TimeoutException as exc:
            raise UpdateError("timeout", str(exc)) from None
        except httpx.RequestError as exc:
            raise UpdateError("offline", str(exc)) from None
        status = int(getattr(response, "status_code", 0) or 0)
        if status == 404:
            raise UpdateError("no_release", "404")
        if status in (403, 429):
            remaining = str((getattr(response, "headers", {}) or {}).get("X-RateLimit-Remaining", ""))
            text = str(getattr(response, "text", "") or "").lower()
            if remaining == "0" or "rate limit" in text or status == 429:
                raise UpdateError("rate_limited", f"http_{status}")
            raise UpdateError("http_error", f"http_{status}")
        if status >= 400 or status == 0:
            raise UpdateError("http_error", f"http_{status}")
        try:
            payload = response.json()
        except ValueError:
            raise UpdateError("malformed_release", "invalid json") from None
    finally:
        if owns_client:
            http.close()

    release = parse_release(payload)
    try:
        newer = is_newer(release.version, current_version)
    except ValueError:
        raise UpdateError("malformed_release", "invalid current version") from None
    return UpdateCheck(current_version=current_version, release=release, update_available=newer)


# ---------- download & verification ----------
def updates_dir(base_dir: Path | None = None) -> Path:
    directory = (Path(base_dir) if base_dir is not None else config_dir()) / "updates"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def update_file_name(version: str) -> str:
    return f"PCly-{normalize_version(version)}.exe"


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


_CHECKSUM_LINE_RE = re.compile(r"^\s*([0-9a-fA-F]{64})\s+[*]?(.+?)\s*$")
_HEX64_RE = re.compile(r"\b([0-9a-fA-F]{64})\b")


def parse_checksum_text(text: str, asset_name: str = ASSET_NAME) -> str | None:
    """Extract the sha256 for ``asset_name`` from a checksum file, or None if not found."""
    wanted = Path(asset_name).name.lower()
    fallback: set[str] = set()
    for line in str(text or "").splitlines():
        match = _CHECKSUM_LINE_RE.match(line)
        if match:
            digest = match.group(1).lower()
            name = Path(match.group(2).strip().strip('"')).name.lower()
            if name == wanted:
                return digest
            fallback.add(digest)
            continue
        for token in _HEX64_RE.findall(line):
            fallback.add(token.lower())
    if len(fallback) == 1:
        return next(iter(fallback))
    return None


def _download_headers() -> dict[str, str]:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/octet-stream"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def fetch_checksum(
    url: str,
    asset_name: str = ASSET_NAME,
    *,
    client: httpx.Client | None = None,
    timeout: float = 30.0,
) -> str:
    owns_client = client is None
    http = client if client is not None else _make_client(timeout)
    try:
        try:
            response = http.get(url, headers=_download_headers(), follow_redirects=True, timeout=timeout)
        except httpx.TimeoutException:
            raise UpdateError("checksum_failed", "timeout") from None
        except httpx.RequestError:
            raise UpdateError("checksum_failed", "offline") from None
        status = int(getattr(response, "status_code", 0) or 0)
        if status >= 400 or status == 0:
            raise UpdateError("checksum_failed", f"http_{status}")
        digest = parse_checksum_text(getattr(response, "text", ""), asset_name)
        if not digest:
            raise UpdateError("checksum_invalid", "no matching checksum")
        return digest
    finally:
        if owns_client:
            http.close()


def download_update(
    release: ReleaseInfo,
    *,
    dest_dir: Path | None = None,
    client: httpx.Client | None = None,
    progress: Callable[[int, int | None], None] | None = None,
    timeout: float = 30.0,
    cancel_event: threading.Event | None = None,
) -> Path:
    """Download the release's PCly.exe into the updates folder and verify it."""
    asset = release.asset
    if asset is None or not _clean_url(asset.url):
        raise UpdateError("no_asset", "release has no PCly.exe asset")
    directory = Path(dest_dir) if dest_dir is not None else updates_dir()
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / update_file_name(release.version)
    part = target.with_name(target.name + ".part")
    headers = _download_headers()
    expected_total = asset.size
    downloaded = 0

    owns_client = client is None
    http = client if client is not None else _make_client(timeout)
    try:
        try:
            with http.stream("GET", asset.url, headers=headers, follow_redirects=True, timeout=timeout) as response:
                status = int(getattr(response, "status_code", 0) or 0)
                if status >= 400 or status == 0:
                    raise UpdateError("download_failed", f"http_{status}")
                content_length = str((getattr(response, "headers", {}) or {}).get("content-length", "") or "")
                total = int(content_length) if content_length.isdigit() and int(content_length) > 0 else expected_total
                with part.open("wb") as handle:
                    for chunk in response.iter_bytes(chunk_size=65536):
                        if cancel_event is not None and cancel_event.is_set():
                            raise UpdateError("cancelled")
                        if not chunk:
                            continue
                        handle.write(chunk)
                        downloaded += len(chunk)
                        if progress is not None:
                            progress(downloaded, total)
        except UpdateError:
            _safe_unlink(part)
            raise
        except httpx.TimeoutException:
            _safe_unlink(part)
            raise UpdateError("download_failed", "timeout") from None
        except (httpx.RequestError, httpx.HTTPError) as exc:
            _safe_unlink(part)
            raise UpdateError("download_failed", str(exc)) from None
        except OSError as exc:
            _safe_unlink(part)
            raise UpdateError("download_failed", str(exc)) from None

        if downloaded <= 0:
            _safe_unlink(part)
            raise UpdateError("download_failed", "empty file")
        if expected_total is not None and downloaded != expected_total:
            _safe_unlink(part)
            raise UpdateError("size_mismatch", f"expected {expected_total}, got {downloaded}")
        if release.checksum_asset is not None:
            expected_hash = fetch_checksum(
                release.checksum_asset.url, asset.name, client=http, timeout=timeout
            )
            actual_hash = sha256_file(part)
            if actual_hash.lower() != expected_hash.lower():
                _safe_unlink(part)
                raise UpdateError("checksum_mismatch", "sha256 mismatch")
        try:
            part.replace(target)
        except OSError as exc:
            _safe_unlink(part)
            raise UpdateError("download_failed", str(exc)) from None
        return target
    finally:
        if owns_client:
            http.close()


def _safe_unlink(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


# ---------- install (portable exe swap on restart) ----------
@dataclass(frozen=True)
class InstallPaths:
    current_exe: Path
    new_exe: Path
    backup_exe: Path
    updates_dir: Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def running_executable() -> Path:
    return Path(sys.executable)


def can_self_install() -> bool:
    """True only for a packaged Windows executable that can swap itself on disk."""
    if not is_frozen():
        return False
    if sys.platform != "win32":
        return False
    return str(sys.executable).lower().endswith(".exe")


def plan_install(
    new_exe: Path | str,
    current_exe: Path | str | None = None,
    base_dir: Path | None = None,
) -> InstallPaths:
    """Validate inputs and compute the paths involved in swapping the executable."""
    target = Path(current_exe) if current_exe is not None else running_executable()
    source = Path(new_exe)
    if not source.exists() or not source.is_file() or source.stat().st_size <= 0:
        raise UpdateError("missing_download", str(source))
    if target.suffix.lower() != ".exe" or not target.parent.exists():
        raise UpdateError("invalid_target", str(target))
    try:
        if source.resolve() == target.resolve():
            raise UpdateError("invalid_target", "source equals target")
    except OSError:
        pass
    backup = target.with_name(f"{target.stem}.old{target.suffix}")
    return InstallPaths(
        current_exe=target,
        new_exe=source,
        backup_exe=backup,
        updates_dir=updates_dir(base_dir),
    )


def _ps_quote(value: str | Path) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def build_install_script(paths: InstallPaths, pid: int | None = None) -> str:
    """PowerShell helper that waits for PCly to exit, swaps the exe and relaunches it."""
    wait_block = ""
    if pid:
        wait_block = (
            f"try {{ Wait-Process -Id {int(pid)} -Timeout 90 -ErrorAction SilentlyContinue }} catch {{}}\n"
            "Start-Sleep -Milliseconds 800\n"
        )
    return (
        "$ErrorActionPreference = 'Stop'\n"
        f"$target = {_ps_quote(paths.current_exe)}\n"
        f"$new = {_ps_quote(paths.new_exe)}\n"
        f"$old = {_ps_quote(paths.backup_exe)}\n"
        "try {\n"
        + wait_block
        + "  if (Test-Path -LiteralPath $old) { Remove-Item -LiteralPath $old -Force -ErrorAction SilentlyContinue }\n"
        "  if (Test-Path -LiteralPath $target) { Move-Item -LiteralPath $target -Destination $old -Force }\n"
        "  Move-Item -LiteralPath $new -Destination $target -Force\n"
        "  Start-Process -FilePath $target\n"
        "  Start-Sleep -Milliseconds 1500\n"
        "  Remove-Item -LiteralPath $old -Force -ErrorAction SilentlyContinue\n"
        "} catch {\n"
        "  if ((Test-Path -LiteralPath $old) -and -not (Test-Path -LiteralPath $target)) {\n"
        "    Move-Item -LiteralPath $old -Destination $target -Force -ErrorAction SilentlyContinue\n"
        "  }\n"
        "}\n"
    )


def encode_powershell_command(script: str) -> str:
    return base64.b64encode(script.encode("utf-16-le")).decode("ascii")


def _creation_flags() -> int:
    flags = 0
    if sys.platform == "win32":
        # CREATE_NO_WINDOW hides the console; DETACHED_PROCESS must not be combined with it,
        # because PowerShell exits immediately without running the encoded command.
        flags |= getattr(subprocess, "CREATE_NO_WINDOW", 0)
        flags |= getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    return flags


def launch_installer(encoded_command: str, powershell: str = "powershell.exe") -> subprocess.Popen:
    command = [
        powershell,
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-WindowStyle",
        "Hidden",
        "-EncodedCommand",
        encoded_command,
    ]
    return subprocess.Popen(
        command,
        creationflags=_creation_flags(),
        close_fds=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def install_update(
    new_exe: Path | str,
    *,
    current_exe: Path | str | None = None,
    base_dir: Path | None = None,
    pid: int | None = None,
    launcher: Callable[[str], Any] | None = None,
) -> InstallPaths:
    """Prepare and launch the detached swap helper. Never call without user confirmation."""
    if current_exe is None and not can_self_install():
        raise UpdateError("not_packaged")
    paths = plan_install(new_exe, current_exe=current_exe, base_dir=base_dir)
    script = build_install_script(paths, pid=pid if pid is not None else os.getpid())
    encoded = encode_powershell_command(script)
    (launcher or launch_installer)(encoded)
    return paths


def cleanup_old_versions(
    base_dir: Path | None = None,
    current_exe: Path | str | None = None,
    keep_newest: int = 1,
) -> list[Path]:
    """Remove leftover backups and partial downloads; keep the newest installer(s)."""
    removed: list[Path] = []
    directory = (Path(base_dir) if base_dir is not None else config_dir()) / "updates"
    if directory.exists():
        for part in directory.glob("*.part"):
            _safe_unlink(part)
            removed.append(part)
        installers = sorted(
            (p for p in directory.glob("PCly-*.exe") if p.is_file()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for stale in installers[max(0, keep_newest):]:
            _safe_unlink(stale)
            removed.append(stale)
    exe = Path(current_exe) if current_exe is not None else running_executable()
    backup = exe.with_name(f"{exe.stem}.old{exe.suffix}")
    if backup.exists() and backup.resolve() != exe.resolve():
        try:
            backup.unlink()
            removed.append(backup)
        except OSError:
            pass
    return removed
