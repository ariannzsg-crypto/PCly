"""Bundled Persian typography: Vazirmatn (SIL Open Font License 1.1)."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtGui import QFontDatabase

log = logging.getLogger("pcly.desktop")

FONT_FAMILY = "Vazirmatn"
FONT_FILES = (
    "Vazirmatn-Regular.ttf",
    "Vazirmatn-Medium.ttf",
    "Vazirmatn-SemiBold.ttf",
    "Vazirmatn-Bold.ttf",
    "Vazirmatn-ExtraBold.ttf",
)

_loaded_families: list[str] = []


def fonts_dir() -> Path:
    """Locate the bundled font folder in source runs and PyInstaller builds."""
    candidates: list[Path] = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidates.append(Path(sys._MEIPASS) / "desktop" / "assets" / "fonts")
    candidates.append(Path(__file__).resolve().parents[1] / "assets" / "fonts")
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return candidates[-1]


def load_fonts() -> list[str]:
    """Register every bundled weight with Qt; safe to call more than once."""
    global _loaded_families
    if _loaded_families:
        return list(_loaded_families)
    families: list[str] = []
    for name in FONT_FILES:
        path = fonts_dir() / name
        if not path.exists():
            continue
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id < 0:
            log.warning("failed to load font: %s", path)
            continue
        for family in QFontDatabase.applicationFontFamilies(font_id):
            if family not in families:
                families.append(family)
    _loaded_families = families
    return list(families)


def loaded_families() -> list[str]:
    return list(_loaded_families)


def font_families(rtl: bool = False) -> list[str]:
    """Font family fallback chain: Vazirmatn leads for Persian, Segoe UI for Latin."""
    if rtl:
        return [FONT_FAMILY, "Segoe UI", "Tahoma"]
    return ["Segoe UI", FONT_FAMILY, "Tahoma"]
