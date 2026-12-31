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


def build_qss(
    theme: dict[str, Any],
    settings: dict[str, Any],
    rtl: bool = False,
    assets: dict[str, str] | None = None,
) -> str:
    colors = theme["colors"]
    opacity = max(0.25, min(1.0, float(settings.get("opacity", 0.58) or 0.58)))
    surface = _rgba(colors["surface"], opacity)
    surface_top = _rgba(colors["surface"], min(1.0, opacity + 0.07))
    surface_hi = _rgba(colors["surfaceStrong"], min(1.0, opacity + 0.24))
    surface_mid = _rgba(colors["surfaceStrong"], min(1.0, opacity + 0.10))
    primary = colors["primary"]
    accent = colors["accent"]
    text = colors["text"]
    muted = colors["muted"]
    border = colors["border"]
    border_soft = _rgba(primary, 0.16)
    border_strong = _rgba(primary, 0.45)
    success = colors["success"]
    warning = colors["warning"]
    danger = colors["danger"]
    bg = colors["bg"]
    bg_alt = colors["bgAlt"]
    input_bg = _rgba(bg_alt, 0.72)
    input_bg_focus = _rgba(bg_alt, 0.92)
    side = "right" if rtl else "left"
    end_side = "left" if rtl else "right"
    text_align = "right" if rtl else "left"
    assets = assets or {}

    def asset(name: str) -> str:
        return (assets.get(name) or "").replace("\\", "/")

    chevron_down = asset("chevron_down")
    chevron_up = asset("chevron_up")
    toggle_off = asset("toggle_off")
    toggle_on = asset("toggle_on")

    combo_extra = ""
    spin_extra = ""
    if chevron_down:
        combo_extra = f"""
QComboBox {{ padding-{end_side}: 32px; }}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 28px;
    border: none;
    background: transparent;
}}
QComboBox::down-arrow {{ image: url({chevron_down}); width: 12px; height: 12px; }}
"""
    if chevron_down and chevron_up:
        spin_extra = f"""
QSpinBox, QDoubleSpinBox {{ padding-{end_side}: 28px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{
    subcontrol-origin: border; subcontrol-position: top right;
    width: 22px; border: none; background: transparent; margin-{end_side}: 4px;
}}
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border; subcontrol-position: bottom right;
    width: 22px; border: none; background: transparent; margin-{end_side}: 4px;
}}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({chevron_up}); width: 9px; height: 9px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({chevron_down}); width: 9px; height: 9px; }}
"""
    checkbox_extra = ""
    if toggle_off and toggle_on:
        checkbox_extra = f"""
QCheckBox::indicator {{ width: 38px; height: 22px; border: none; background: transparent; image: url({toggle_off}); }}
QCheckBox::indicator:checked {{ image: url({toggle_on}); }}
QCheckBox::indicator:disabled {{ image: url({toggle_off}); }}
"""
    else:
        checkbox_extra = f"""
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {border}; background: {input_bg}; }}
QCheckBox::indicator:checked {{ background: {primary}; border-color: {accent}; }}
"""

    return f"""
QWidget {{
    color: {text};
    font-family: "Segoe UI", "Vazirmatn", "Tahoma", sans-serif;
    font-size: 13px;
}}
QMainWindow {{ background: transparent; }}
QDialog, QMessageBox, QInputDialog {{ background: {bg_alt}; }}
QWidget#Root, QScrollArea, QScrollArea#PageScroll, QStackedWidget, QWidget#PageInner {{
    background: transparent;
    border: none;
}}

/* ---------- shell ---------- */
QFrame#Sidebar {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {surface_hi}, stop:1 {surface_mid});
    border: 1px solid {border};
    border-radius: 22px;
}}
QFrame#SidebarFooter, QFrame#StatusCard {{
    background: {_rgba(bg_alt, 0.55)};
    border: 1px solid {border_soft};
    border-radius: 14px;
}}
QLabel#Brand {{ font-size: 22px; font-weight: 800; letter-spacing: 0.4px; color: {text}; }}
QLabel#Tagline {{ color: {muted}; font-size: 11px; }}
QLabel#SidebarSection {{ color: {muted}; font-size: 10px; font-weight: 700; letter-spacing: 1.2px; }}
QScrollArea#NavScroll, QWidget#NavInner {{ background: transparent; border: none; }}
QLabel#StatusDot {{
    min-width: 10px; max-width: 10px; min-height: 10px; max-height: 10px;
    border-radius: 5px; background: {muted};
}}
QLabel#StatusDot[state="online"] {{ background: {success}; }}
QLabel#StatusDot[state="offline"] {{ background: {warning}; }}
QLabel#StatusDot[state="unlinked"] {{ background: {muted}; }}
QLabel#StatusTitle {{ font-size: 12px; font-weight: 700; }}
QLabel#StatusDetail {{ color: {muted}; font-size: 11px; }}

/* ---------- cards ---------- */
QFrame#GlassCard, QFrame#Panel {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {surface_top}, stop:1 {surface});
    border: 1px solid {border};
    border-radius: 18px;
}}
QFrame#HeroCard {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {_rgba(primary, 0.30)}, stop:0.55 {surface}, stop:1 {_rgba(accent, 0.20)});
    border: 1px solid {border};
    border-radius: 22px;
}}
QFrame#InsetPanel {{
    background: {_rgba(bg_alt, 0.45)};
    border: 1px solid {border_soft};
    border-radius: 12px;
}}
QFrame#UpdateBanner {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {_rgba(primary, 0.26)}, stop:1 {_rgba(accent, 0.08)});
    border: 1px solid {border_strong};
    border-radius: 14px;
}}
QFrame#UpdateBanner QLabel#SectionTitle {{ font-size: 13px; }}

/* ---------- typography ---------- */
QLabel#PageTitle {{ font-size: 26px; font-weight: 800; }}
QLabel#PageSubtitle {{ color: {muted}; font-size: 13px; }}
QLabel#SectionTitle {{ font-size: 15px; font-weight: 700; }}
QLabel#CardSubtitle {{ color: {muted}; font-size: 12px; }}
QLabel#SectionLabel {{ color: {muted}; font-size: 11px; font-weight: 700; letter-spacing: 0.8px; }}
QLabel#Muted {{ color: {muted}; }}
QLabel#KeyLabel {{ color: {muted}; font-size: 12px; }}
QLabel#ValueLabel {{ font-size: 13px; font-weight: 600; }}
QLabel#MetricTitle {{ color: {muted}; font-size: 12px; font-weight: 600; }}
QLabel#MetricValue {{ font-size: 24px; font-weight: 800; }}
QLabel#MetricValue[state="unavailable"] {{ font-size: 13px; font-weight: 600; color: {muted}; }}
QLabel#MetricSub {{ color: {muted}; font-size: 11px; }}
QLabel#CodeDisplay {{
    font-family: "Consolas", "Cascadia Mono", "Courier New", monospace;
    font-size: 28px; font-weight: 800; letter-spacing: 4px;
    color: {accent}; background: {_rgba(bg_alt, 0.7)};
    border: 1px solid {border}; border-radius: 14px; padding: 14px 18px;
}}
QLabel[tone="error"] {{ color: {danger}; }}
QLabel[tone="success"] {{ color: {success}; }}
QLabel[tone="warning"] {{ color: {warning}; }}
QLabel[tone="muted"] {{ color: {muted}; }}

/* ---------- badges ---------- */
QLabel#Badge, QLabel#BadgeSuccess, QLabel#BadgeSoon, QLabel#BadgeWarning, QLabel#BadgeDanger, QLabel#BadgeMuted {{
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}}
QLabel#Badge {{ background: {_rgba(primary, 0.16)}; color: {accent}; border: 1px solid {border}; }}
QLabel#BadgeSuccess {{ background: {_rgba(success, 0.14)}; color: {success}; border: 1px solid {_rgba(success, 0.42)}; }}
QLabel#BadgeSoon, QLabel#BadgeWarning {{ background: {_rgba(warning, 0.14)}; color: {warning}; border: 1px solid {_rgba(warning, 0.42)}; }}
QLabel#BadgeDanger {{ background: {_rgba(danger, 0.14)}; color: {danger}; border: 1px solid {_rgba(danger, 0.42)}; }}
QLabel#BadgeMuted {{ background: {_rgba(muted, 0.12)}; color: {muted}; border: 1px solid {_rgba(muted, 0.28)}; }}

/* ---------- buttons ---------- */
QPushButton {{
    background: {_rgba(colors["surface"], min(1.0, opacity + 0.05))};
    color: {text};
    border: 1px solid {border};
    border-radius: 10px;
    padding: 8px 16px;
    font-weight: 600;
}}
QPushButton:hover {{ border-color: {primary}; background: {_rgba(primary, 0.16)}; }}
QPushButton:pressed {{ background: {_rgba(primary, 0.28)}; }}
QPushButton:disabled {{ color: {_rgba(muted, 0.6)}; border-color: {_rgba(muted, 0.18)}; background: {_rgba(bg_alt, 0.4)}; }}
QPushButton#Primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {primary}, stop:1 {accent});
    color: {bg};
    border: 1px solid transparent;
    padding: 9px 20px;
    font-weight: 800;
}}
QPushButton#Primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {accent}, stop:1 {primary});
    border: 1px solid {accent};
}}
QPushButton#Primary:pressed {{ background: {primary}; border: 1px solid {primary}; }}
QPushButton#Primary:disabled {{
    background: {_rgba(muted, 0.22)};
    color: {_rgba(bg, 0.65)};
    border: 1px solid transparent;
}}
QPushButton#Danger {{ border-color: {_rgba(danger, 0.55)}; color: {danger}; background: transparent; }}
QPushButton#Danger:hover {{ background: {_rgba(danger, 0.16)}; border-color: {danger}; }}
QPushButton#Danger:disabled {{ color: {_rgba(muted, 0.55)}; border-color: {_rgba(muted, 0.2)}; background: transparent; }}
QPushButton#Ghost {{ background: transparent; border-color: transparent; color: {muted}; padding: 6px 10px; }}
QPushButton#Ghost:hover {{ background: {_rgba(primary, 0.12)}; color: {text}; border-color: transparent; }}
QPushButton#Small, QPushButton[variant="small"] {{ padding: 5px 11px; font-size: 12px; border-radius: 8px; }}
QFrame#TitleBar {{ background: {primary}; border-radius: 2px; min-width: 3px; max-width: 3px; min-height: 15px; max-height: 15px; }}
QFrame#Divider {{ background: {border_soft}; border: none; min-height: 1px; max-height: 1px; }}
QPushButton#NavButton {{
    text-align: {text_align};
    background: transparent;
    border: 1px solid transparent;
    border-radius: 11px;
    padding: 8px 12px;
    color: {muted};
    font-weight: 600;
    font-size: 13px;
}}
QPushButton#NavButton:hover {{ background: {_rgba(primary, 0.10)}; color: {text}; }}
QPushButton#NavButton:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {_rgba(primary, 0.30)}, stop:1 {_rgba(accent, 0.06)});
    color: {text};
    border: 1px solid {border_strong};
    border-{side}: 3px solid {primary};
    padding-{side}: 10px;
}}

/* ---------- inputs ---------- */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: {input_bg};
    border: 1px solid {border_soft};
    border-radius: 10px;
    padding: 7px 12px;
    color: {text};
    selection-background-color: {_rgba(primary, 0.45)};
    selection-color: {text};
}}
QLineEdit:hover, QTextEdit:hover, QPlainTextEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{
    border-color: {border_strong};
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {primary};
    background: {input_bg_focus};
}}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
    color: {muted};
    background: {_rgba(bg_alt, 0.4)};
}}
{combo_extra}
{spin_extra}
QComboBox QAbstractItemView {{
    background: {surface_hi};
    color: {text};
    border: 1px solid {border};
    border-radius: 10px;
    padding: 6px;
    outline: 0;
    selection-background-color: {_rgba(primary, 0.28)};
    selection-color: {text};
}}
QSlider {{ min-height: 20px; }}
QSlider::groove:horizontal {{
    height: 6px;
    background: {_rgba(bg_alt, 0.9)};
    border: 1px solid {border_soft};
    border-radius: 3px;
}}
QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {primary}, stop:1 {accent});
    border: none;
    border-radius: 3px;
}}
QSlider::add-page:horizontal {{ background: transparent; border: none; }}
QSlider::handle:horizontal {{
    width: 12px; height: 12px;
    margin: -5px 0;
    border-radius: 8px;
    background: {text};
    border: 2px solid {primary};
}}
QSlider::handle:horizontal:hover {{ background: {accent}; border-color: {accent}; }}
QSlider::handle:horizontal:disabled {{ background: {muted}; border-color: {_rgba(muted, 0.4)}; }}
QCheckBox {{ spacing: 10px; color: {text}; }}
{checkbox_extra}

/* ---------- lists, tables, trees ---------- */
QListWidget, QTreeWidget, QTableWidget, QTextBrowser {{
    background: {_rgba(bg_alt, 0.5)};
    border: 1px solid {border_soft};
    border-radius: 14px;
    padding: 4px;
    alternate-background-color: {_rgba(primary, 0.04)};
    outline: 0;
}}
QTextBrowser#ReleaseNotes {{ background: {_rgba(bg_alt, 0.45)}; border: 1px solid {border_soft}; border-radius: 12px; padding: 6px 8px; }}
QListWidget::item {{ padding: 9px 10px; border-radius: 9px; margin: 1px 2px; }}
QListWidget::item:hover, QTreeWidget::item:hover {{ background: {_rgba(primary, 0.09)}; }}
QListWidget::item:selected, QTreeWidget::item:selected {{ background: {_rgba(primary, 0.24)}; color: {text}; }}
QTableWidget::item {{ padding: 7px 9px; border: none; }}
QTableWidget::item:selected {{ background: {_rgba(primary, 0.24)}; color: {text}; }}
QTreeWidget::branch {{ background: transparent; }}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{
    background-color: {_rgba(bg_alt, 0.92)};
    color: {muted};
    border: none;
    border-bottom: 1px solid {border_soft};
    padding: 8px 10px;
    font-weight: 700;
    font-size: 11px;
}}
QTableCornerButton::section {{ background-color: {_rgba(bg_alt, 0.92)}; border: none; }}

/* ---------- progress, tabs, menus ---------- */
QProgressBar {{
    background: {_rgba(bg_alt, 0.88)};
    border: none;
    border-radius: 5px;
    min-height: 8px;
    max-height: 8px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    border-radius: 5px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {primary}, stop:1 {accent});
}}
QProgressBar#UpdateProgress {{ min-height: 10px; max-height: 10px; border-radius: 5px; }}
QProgressBar#UpdateProgress::chunk {{ border-radius: 5px; }}
QTabWidget::pane {{ border: 1px solid {border}; border-radius: 14px; background: {surface}; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {muted}; padding: 8px 14px; border-radius: 9px; margin-{end_side}: 4px; font-weight: 600; }}
QTabBar::tab:selected {{ background: {_rgba(primary, 0.22)}; color: {text}; }}
QMenu {{ background: {surface_hi}; border: 1px solid {border}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 14px; border-radius: 7px; }}
QMenu::item:selected {{ background: {_rgba(primary, 0.24)}; }}

/* ---------- scrollbars ---------- */
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {_rgba(muted, 0.26)}; border-radius: 3px; min-height: 36px; }}
QScrollBar::handle:vertical:hover {{ background: {_rgba(primary, 0.55)}; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {_rgba(muted, 0.26)}; border-radius: 3px; min-width: 36px; }}
QScrollBar::handle:horizontal:hover {{ background: {_rgba(primary, 0.55)}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0px; width: 0px; border: none; background: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolTip {{ background: {surface_hi}; color: {text}; border: 1px solid {border}; padding: 6px 8px; }}
QLabel#Toast {{
    background: {surface_hi};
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
