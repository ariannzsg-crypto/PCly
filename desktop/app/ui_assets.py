"""Small SVG assets generated at runtime for the Qt stylesheet (theme-aware)."""
from __future__ import annotations

import hashlib
from pathlib import Path

from ..core.config import config_dir


def _write(directory: Path, name: str, content: str) -> str:
    path = directory / name
    try:
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            path.write_text(content, encoding="utf-8")
    except OSError:
        pass
    return path.as_posix()


def _rgba(hex_color: str, alpha: float) -> str:
    text = (hex_color or "#7c5cff").strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    try:
        r, g, b = int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)
    except (ValueError, IndexError):
        r, g, b = 124, 92, 255
    return f"rgba({r},{g},{b},{alpha:.2f})"


def ensure_ui_assets(colors: dict) -> dict[str, str]:
    """Return filesystem paths for stylesheet images, regenerated when theme colors change."""
    primary = str(colors.get("primary") or "#7c5cff")
    accent = str(colors.get("accent") or "#a78bfa")
    muted = str(colors.get("muted") or "#a8a29a")
    bg = str(colors.get("bg") or "#060608")
    signature = hashlib.sha1(f"{primary}|{accent}|{muted}|{bg}".encode("utf-8")).hexdigest()[:8]
    directory = config_dir() / "ui-assets"
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError:
        return {}

    def chevron(color: str, up: bool = False) -> str:
        points = "6 14 12 8 18 14" if up else "6 9 12 15 18 9"
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" '
            'fill="none" stroke="' + color + '" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">'
            f'<polyline points="{points}"/></svg>'
        )

    toggle_track = _rgba(muted, 0.28)
    check_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" '
        'fill="none" stroke="' + bg + '" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="5 12.5 10 17.5 19 7"/></svg>'
    )
    toggle_off = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="38" height="22" viewBox="0 0 38 22">'
        f'<rect x="1" y="1" width="36" height="20" rx="10" fill="{toggle_track}" stroke="{_rgba(muted, 0.45)}" stroke-width="1"/>'
        f'<circle cx="11" cy="11" r="7" fill="{muted}"/></svg>'
    )
    toggle_on = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="38" height="22" viewBox="0 0 38 22">'
        f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0" stop-color="{primary}"/><stop offset="1" stop-color="{accent}"/></linearGradient></defs>'
        '<rect x="1" y="1" width="36" height="20" rx="10" fill="url(#g)"/>'
        '<circle cx="27" cy="11" r="7" fill="#ffffff"/></svg>'
    )
    assets = {
        "chevron_down": _write(directory, f"chevron-down-{signature}.svg", chevron(muted)),
        "chevron_up": _write(directory, f"chevron-up-{signature}.svg", chevron(muted, up=True)),
        "check": _write(directory, f"check-{signature}.svg", check_svg),
        "toggle_off": _write(directory, f"toggle-off-{signature}.svg", toggle_off),
        "toggle_on": _write(directory, f"toggle-on-{signature}.svg", toggle_on),
    }
    _prune(directory, keep_prefixes={Path(value).name for value in assets.values()})
    return assets


def _prune(directory: Path, keep_prefixes: set[str]) -> None:
    try:
        for path in directory.iterdir():
            if path.is_file() and path.name not in keep_prefixes and path.suffix == ".svg":
                path.unlink()
    except OSError:
        pass
