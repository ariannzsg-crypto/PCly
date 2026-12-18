"""Theme Engine for PCly Desktop: shared catalog, live stylesheet and import/export."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

CATALOG_PATH = Path(__file__).resolve().parents[2] / "shared" / "themes.json"
DEFAULT_THEME_ID = "midnight-glass"

FALLBACK_THEME = {
    "id": DEFAULT_THEME_ID,
    "name": {"en": "Midnight Glass", "fa": "شیشه نیمه‌شب"},
    "mode": "dark",
    "colors": {
        "bg": "#060608",
        "bgAlt": "#0f0f14",
        "surface": "rgba(26, 26, 34, 0.58)",
        "surfaceStrong": "rgba(18, 18, 24, 0.82)",
        "text": "#f6f1e9",
        "muted": "#a8a29a",
        "primary": "#ff7a1a",
        "secondary": "#2c2c35",
        "accent": "#ffb347",
        "border": "rgba(255, 138, 48, 0.26)",
        "glow": "rgba(255, 122, 26, 0.55)",
        "success": "#3ddc97",
        "warning": "#ffc857",
        "danger": "#ff4d5a",
        "gradient": ["#ff7a1a", "#ff3d00", "#ffb347"],
    },
}

_cache: dict[str, Any] | None = None


def load_catalog() -> dict[str, Any]:
    global _cache
    if _cache is None:
        try:
            _cache = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _cache = {"default": DEFAULT_THEME_ID, "themes": [FALLBACK_THEME]}
    return _cache


def all_themes() -> list[dict[str, Any]]:
    return copy.deepcopy(load_catalog().get("themes", [FALLBACK_THEME]))


def theme_names(custom_themes: list[dict[str, Any]] | None = None) -> dict[str, dict[str, str]]:
    result = {}
    for theme in all_themes() + list(custom_themes or []):
        result[theme["id"]] = theme.get("name", {"en": theme["id"], "fa": theme["id"]})
    return result


def theme_by_id(theme_id: str, custom_themes: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    for theme in all_themes() + list(custom_themes or []):
        if theme.get("id") == theme_id:
            return copy.deepcopy(theme)
    return copy.deepcopy(load_catalog().get("themes", [FALLBACK_THEME])[0])


LIGHT_PALETTE = {
    "bg": "#eef2f8",
    "bgAlt": "#dfe7f2",
    "surface": "rgba(255, 255, 255, 0.62)",
    "surfaceStrong": "rgba(255, 255, 255, 0.86)",
    "text": "#172033",
    "muted": "#5d6b82",
}

DARK_PALETTE = {
    "bg": "#07070b",
    "bgAlt": "#101019",
    "surface": "rgba(22, 24, 34, 0.6)",
    "surfaceStrong": "rgba(12, 14, 20, 0.86)",
    "text": "#f4f4f7",
    "muted": "#a6a9b5",
}


def effective_theme(settings: dict[str, Any]) -> dict[str, Any]:
    theme = theme_by_id(settings.get("theme_id", DEFAULT_THEME_ID), settings.get("custom_themes"))
    colors = theme.setdefault("colors", {})
    if settings.get("primary"):
        colors["primary"] = settings["primary"]
    if settings.get("accent"):
        colors["accent"] = settings["accent"]
    gradient = list(colors.get("gradient") or [colors["primary"], colors["accent"]])
    gradient[0] = colors["primary"]
    if len(gradient) > 1:
        gradient[-1] = colors["accent"]
    colors["gradient"] = gradient
    mode = settings.get("mode", "auto")
    if mode == "auto":
        mode = theme.get("mode", "dark")
    if mode == "light" and theme.get("mode") != "light":
        colors.update(LIGHT_PALETTE)
        colors["border"] = _rgba(colors["primary"], 0.3)
    elif mode == "dark" and theme.get("mode") == "light":
        colors.update(DARK_PALETTE)
        colors["border"] = _rgba(colors["primary"], 0.3)
    theme["mode"] = mode
    return theme


def _rgba(hex_or_rgba: str, alpha: float) -> str:
    """Return a CSS rgba() string with the given alpha for a hex color or rgba() value."""
    text = hex_or_rgba.strip()
    if text.startswith("rgba(") or text.startswith("rgb("):
        parts = text[text.find("(") + 1 : text.rfind(")")].split(",")
        r, g, b = (int(float(p)) for p in parts[:3])
        return f"rgba({r}, {g}, {b}, {alpha:.2f})"
    text = text.lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    try:
        r, g, b = int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)
    except (ValueError, IndexError):
        r, g, b = 255, 122, 26
    return f"rgba({r}, {g}, {b}, {alpha:.2f})"


def build_qss(theme: dict[str, Any], settings: dict[str, Any]) -> str:
    colors = theme["colors"]
    opacity = max(0.25, min(1.0, float(settings.get("opacity", 0.58) or 0.58)))
    surface = _rgba(colors["surface"], opacity)
    surface_hi = _rgba(colors["surfaceStrong"], min(1.0, opacity + 0.22))
    primary = colors["primary"]
    accent = colors["accent"]
    glow = colors["glow"]
    text = colors["text"]
    muted = colors["muted"]
    border = colors["border"]
    bg = colors["bg"]
    bg_alt = colors["bgAlt"]
    radius = 18
    return f"""
QWidget {{
    color: {text};
    font-family: "Segoe UI", "Vazirmatn", "Tahoma", sans-serif;
    font-size: 13px;
}}
QMainWindow {{ background: transparent; }}
QDialog, QMessageBox, QInputDialog {{ background: {bg_alt}; }}
QWidget#Root, QScrollArea, QStackedWidget, QWidget#PageInner {{ background: transparent; border: none; }}
QFrame#Sidebar {{
    background: {surface_hi};
    border: 1px solid {border};
    border-radius: 22px;
}}
QFrame#GlassCard, QFrame#Panel {{
    background: {surface};
    border: 1px solid {border};
    border-radius: {radius}px;
}}
QFrame#HeroCard {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {_rgba(primary, 0.30)}, stop:0.55 {surface}, stop:1 {_rgba(accent, 0.20)});
    border: 1px solid {border};
    border-radius: 24px;
}}
QLabel#Brand {{ font-size: 24px; font-weight: 800; color: {primary}; letter-spacing: 1px; }}
QLabel#Tagline {{ color: {muted}; font-size: 11px; }}
QLabel#PageTitle {{ font-size: 26px; font-weight: 800; }}
QLabel#SectionTitle {{ font-size: 15px; font-weight: 700; }}
QLabel#Muted {{ color: {muted}; }}
QLabel#MetricValue {{ font-size: 22px; font-weight: 800; }}
QLabel#MetricUnit {{ color: {muted}; font-size: 11px; }}
QLabel#MetricValue[state="unavailable"] {{ font-size: 14px; font-weight: 600; color: {muted}; }}
QLabel#Badge {{
    background: {_rgba(primary, 0.18)};
    color: {accent};
    border: 1px solid {border};
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}}
QLabel#BadgeSoon {{
    background: {_rgba(colors['warning'], 0.18)};
    color: {colors['warning']};
    border: 1px solid {_rgba(colors['warning'], 0.5)};
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}}
QPushButton {{
    background: {surface};
    color: {text};
    border: 1px solid {border};
    border-radius: 12px;
    padding: 8px 16px;
    font-weight: 600;
}}
QPushButton:hover {{ border-color: {primary}; background: {_rgba(primary, 0.18)}; }}
QPushButton:pressed {{ background: {_rgba(primary, 0.3)}; }}
QPushButton:disabled {{ color: {muted}; border-color: {_rgba(muted, 0.2)}; }}
QPushButton#Primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {primary}, stop:1 {accent});
    color: {bg};
    border: none;
    padding: 10px 20px;
    font-weight: 800;
}}
QPushButton#Primary:hover {{ border: 1px solid {accent}; }}
QPushButton#Danger {{ border-color: {_rgba(colors['danger'], 0.6)}; color: {colors['danger']}; }}
QPushButton#Danger:hover {{ background: {_rgba(colors['danger'], 0.2)}; }}
QPushButton#NavButton {{
    text-align: left;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 12px;
    padding: 10px 14px;
    color: {muted};
    font-weight: 600;
}}
QPushButton#NavButton:hover {{ background: {_rgba(primary, 0.10)}; color: {text}; }}
QPushButton#NavButton:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {_rgba(primary, 0.38)}, stop:1 {_rgba(accent, 0.10)});
    color: {text};
    border: 1px solid {border};
}}
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QSlider {{
    background: {_rgba(bg_alt, 0.75)};
    border: 1px solid {border};
    border-radius: 10px;
    padding: 6px 10px;
    color: {text};
    selection-background-color: {_rgba(primary, 0.5)};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{ border-color: {primary}; }}
QComboBox QAbstractItemView {{
    background: {colors['surfaceStrong']};
    color: {text};
    selection-background-color: {_rgba(primary, 0.4)};
    border: 1px solid {border};
}}
QListWidget, QTreeWidget, QTableWidget, QTextBrowser {{
    background: {_rgba(bg_alt, 0.55)};
    border: 1px solid {border};
    border-radius: 14px;
    padding: 6px;
    alternate-background-color: {_rgba(primary, 0.05)};
}}
QListWidget::item, QTreeWidget::item {{ padding: 7px 8px; border-radius: 8px; }}
QListWidget::item:selected, QTreeWidget::item:selected {{ background: {_rgba(primary, 0.32)}; color: {text}; }}
QTableWidget::item:selected {{ background: {_rgba(primary, 0.32)}; }}
QHeaderView::section {{ background: transparent; color: {muted}; border: none; padding: 6px; font-weight: 700; }}
QProgressBar {{
    background: {_rgba(bg_alt, 0.8)};
    border: 1px solid {border};
    border-radius: 7px;
    height: 12px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    border-radius: 7px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {primary}, stop:1 {accent});
}}
QCheckBox {{ spacing: 8px; color: {text}; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {border}; background: {_rgba(bg_alt, 0.8)}; }}
QCheckBox::indicator:checked {{ background: {primary}; border-color: {accent}; }}
QTabWidget::pane {{ border: 1px solid {border}; border-radius: 14px; background: {surface}; }}
QTabBar::tab {{ background: transparent; color: {muted}; padding: 8px 16px; border-radius: 10px; }}
QTabBar::tab:selected {{ background: {_rgba(primary, 0.25)}; color: {text}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px; }}
QScrollBar::handle:vertical {{ background: {_rgba(primary, 0.5)}; border-radius: 5px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 4px; }}
QScrollBar::handle:horizontal {{ background: {_rgba(primary, 0.5)}; border-radius: 5px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0px; width: 0px; }}
QToolTip {{ background: {colors['surfaceStrong']}; color: {text}; border: 1px solid {border}; padding: 6px; }}
QLabel#Toast {{
    background: {colors['surfaceStrong']};
    border: 1px solid {primary};
    border-radius: 14px;
    padding: 12px 18px;
}}
"""


def export_theme(theme: dict[str, Any]) -> str:
    return json.dumps(theme, indent=2, ensure_ascii=False)


def import_theme(text: str) -> dict[str, Any]:
    data = json.loads(text)
    if not isinstance(data, dict) or "colors" not in data or not isinstance(data["colors"], dict):
        raise ValueError("invalid_theme_file")
    required = {"bg", "text", "primary", "accent"}
    missing = required - set(data["colors"].keys())
    if missing:
        raise ValueError("invalid_theme_file")
    theme = copy.deepcopy(data)
    theme_id = str(theme.get("id") or "custom").strip().lower().replace(" ", "-")
    theme["id"] = f"custom-{theme_id}" if not theme_id.startswith("custom-") else theme_id
    theme.setdefault("name", {"en": "Custom Theme", "fa": "تم شخصی"})
    theme.setdefault("mode", "dark")
    colors = theme["colors"]
    colors.setdefault("bgAlt", colors["bg"])
    colors.setdefault("surface", "rgba(26, 26, 34, 0.58)")
    colors.setdefault("surfaceStrong", "rgba(18, 18, 24, 0.82)")
    colors.setdefault("muted", "#a8a29a")
    colors.setdefault("secondary", colors["primary"])
    colors.setdefault("border", colors["primary"])
    colors.setdefault("glow", colors["primary"])
    colors.setdefault("success", "#3ddc97")
    colors.setdefault("warning", "#ffc857")
    colors.setdefault("danger", "#ff4d5a")
    colors.setdefault("gradient", [colors["primary"], colors["accent"]])
    return theme


def make_custom_theme(theme_id: str, base: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    theme = effective_theme({**settings, "theme_id": base["id"], "custom_themes": []})
    theme["id"] = theme_id
    theme["name"] = {"en": theme_id, "fa": theme_id}
    theme["custom"] = True
    return theme
