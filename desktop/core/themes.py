"""Theme Engine for PCly Desktop: shared catalog, live stylesheet and import/export."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any

DEFAULT_THEME_ID = "midnight-glass"


def _catalog_path() -> Path:
    """Locate shared/themes.json in source runs and PyInstaller onefile builds."""
    candidates: list[Path] = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidates.append(Path(sys._MEIPASS) / "shared" / "themes.json")
    candidates.append(Path(__file__).resolve().parents[2] / "shared" / "themes.json")
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[-1]


CATALOG_PATH = _catalog_path()

FALLBACK_THEME = {
    "id": DEFAULT_THEME_ID,
    "name": {"en": "Midnight Glass", "fa": "شیشه نیمه‌شب"},
    "mode": "dark",
    "colors": {
        "bg": "#08080d",
        "bgAlt": "#0e0e16",
        "surface": "rgba(19, 19, 28, 0.88)",
        "surfaceStrong": "rgba(14, 14, 22, 0.97)",
        "text": "#f3f3f9",
        "muted": "#8f93a6",
        "primary": "#7c5cff",
        "secondary": "#22c9a5",
        "accent": "#a78bfa",
        "border": "rgba(255, 255, 255, 0.075)",
        "glow": "rgba(124, 92, 255, 0.55)",
        "success": "#2dd4a8",
        "warning": "#f5b84a",
        "danger": "#ff5d6c",
        "gradient": ["#7c5cff", "#a78bfa", "#22c9a5"],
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
    "bg": "#f3f4fb",
    "bgAlt": "#e9ebf5",
    "surface": "rgba(255, 255, 255, 0.78)",
    "surfaceStrong": "rgba(255, 255, 255, 0.96)",
    "text": "#17182a",
    "muted": "#5f6478",
}

DARK_PALETTE = {
    "bg": "#08080d",
    "bgAlt": "#0e0e16",
    "surface": "rgba(19, 19, 28, 0.88)",
    "surfaceStrong": "rgba(14, 14, 22, 0.97)",
    "text": "#f3f3f9",
    "muted": "#8f93a6",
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
    colors.setdefault("secondary", colors["primary"])
    colors.setdefault("success", "#2dd4a8")
    colors.setdefault("warning", "#f5b84a")
    colors.setdefault("danger", "#ff5d6c")
    colors.setdefault("border", "rgba(255, 255, 255, 0.075)")
    colors.setdefault("glow", colors["primary"])
    mode = settings.get("mode", "auto")
    if mode == "auto":
        mode = theme.get("mode", "dark")
    if mode == "light" and theme.get("mode") != "light":
        colors.update(LIGHT_PALETTE)
        colors["border"] = "rgba(20, 24, 48, 0.10)"
        colors["secondary"] = colors["success"]
    elif mode == "dark" and theme.get("mode") == "light":
        colors.update(DARK_PALETTE)
        colors["border"] = "rgba(255, 255, 255, 0.075)"
        colors["secondary"] = colors["success"]
    theme["mode"] = mode
    return theme


def _rgba(hex_or_rgba: str, alpha: float) -> str:
    """Return a CSS rgba() string with the given alpha for a hex color or rgba() value."""
    text = str(hex_or_rgba or "#ffffff").strip()
    if text.startswith("rgba(") or text.startswith("rgb("):
        parts = text[text.find("(") + 1 : text.rfind(")")].split(",")
        try:
            r, g, b = (int(float(p)) for p in parts[:3])
        except (ValueError, IndexError):
            r, g, b = 255, 255, 255
        return f"rgba({r}, {g}, {b}, {alpha:.2f})"
    text = text.lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    try:
        r, g, b = int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)
    except (ValueError, IndexError):
        r, g, b = 255, 255, 255
    return f"rgba({r}, {g}, {b}, {alpha:.2f})"


def build_qss(
    theme: dict[str, Any],
    settings: dict[str, Any],
    rtl: bool = False,
    assets: dict[str, str] | None = None,
) -> str:
    colors = theme["colors"]
    opacity = max(0.25, min(1.0, float(settings.get("opacity", 0.85) or 0.85)))
    light = theme.get("mode") == "light"
    surface = _rgba(colors["surface"], opacity)
    surface_top = _rgba(colors["surface"], min(1.0, opacity + 0.05))
    surface_hi = _rgba(colors["surfaceStrong"], min(1.0, opacity + 0.12))
    primary = colors["primary"]
    accent = colors["accent"]
    secondary = colors.get("secondary") or colors.get("success") or primary
    text = colors["text"]
    muted = colors["muted"]
    border = colors["border"]
    border_soft = _rgba(primary, 0.18)
    border_strong = _rgba(primary, 0.48)
    success = colors["success"]
    warning = colors["warning"]
    danger = colors["danger"]
    bg = colors["bg"]
    bg_alt = colors["bgAlt"]
    input_bg = _rgba(bg_alt, 0.88)
    input_bg_focus = _rgba(bg_alt, 0.98)
    neutral_line = "rgba(20, 24, 48, 0.10)" if light else "rgba(255, 255, 255, 0.075)"
    neutral_hover = "rgba(20, 24, 48, 0.05)" if light else "rgba(255, 255, 255, 0.05)"
    neutral_fill = "rgba(20, 24, 48, 0.05)" if light else "rgba(255, 255, 255, 0.045)"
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
    width: 26px;
    border: none;
    background: transparent;
}}
QComboBox::down-arrow {{ image: url({chevron_down}); width: 11px; height: 11px; }}
"""
    if chevron_down and chevron_up:
        spin_extra = f"""
QSpinBox, QDoubleSpinBox {{ padding-{end_side}: 26px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{
    subcontrol-origin: border; subcontrol-position: top right;
    width: 20px; border: none; background: transparent; margin-{end_side}: 4px;
}}
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border; subcontrol-position: bottom right;
    width: 20px; border: none; background: transparent; margin-{end_side}: 4px;
}}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({chevron_up}); width: 8px; height: 8px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({chevron_down}); width: 8px; height: 8px; }}
"""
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

    font_stack = (
        '"Vazirmatn", "Segoe UI", "Tahoma", sans-serif'
        if rtl
        else '"Segoe UI", "Vazirmatn", "Tahoma", sans-serif'
    )
    base_font_size = "13.5px" if rtl else "13px"
    brand_size = "17px" if rtl else "16px"
    kicker_size = "10px" if rtl else "9px"
    kicker_spacing = "0.1px" if rtl else "1.4px"
    sidebar_section_size = "10px" if rtl else "9px"
    sidebar_section_spacing = "0.2px" if rtl else "1.3px"
    nav_size = "13px" if rtl else "12.5px"
    status_title_size = "12.5px" if rtl else "12px"
    status_detail_size = "11.5px" if rtl else "11px"
    page_title_size = "25px" if rtl else "23px"
    page_subtitle_size = "13px" if rtl else "12.5px"
    section_title_size = "15px" if rtl else "14px"
    card_subtitle_size = "12px" if rtl else "11.5px"
    section_label_spacing = "0.2px" if rtl else "1.2px"
    key_label_size = "12.5px" if rtl else "12px"
    value_label_size = "13.5px" if rtl else "13px"
    metric_title_size = "12.5px" if rtl else "12px"
    metric_value_size = "26px" if rtl else "25px"
    metric_unavailable_size = "13.5px" if rtl else "13px"
    metric_sub_size = "11.5px" if rtl else "11px"
    badge_size = "11px" if rtl else "10.5px"
    table_head_size = "11px" if rtl else "10.5px"
    small_button_size = "12px" if rtl else "11.5px"

    return f"""
QWidget {{
    color: {text};
    font-family: {font_stack};
    font-size: {base_font_size};
}}
QMainWindow {{ background: transparent; }}
QDialog, QMessageBox, QInputDialog {{ background: {bg_alt}; }}
QWidget#Root, QScrollArea, QScrollArea#PageScroll, QStackedWidget, QWidget#PageInner {{
    background: transparent;
    border: none;
}}

/* ---------- title bar ---------- */
QWidget#TitleBar {{ background: transparent; }}
QLabel#TitleBrand {{ font-size: {brand_size}; font-weight: 800; letter-spacing: 0.2px; color: {text}; }}
QLabel#TitleKicker {{ color: {muted}; font-size: {kicker_size}; font-weight: 700; letter-spacing: {kicker_spacing}; }}
QPushButton#WinButton, QPushButton#TitleIcon {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 0px;
    color: {muted};
}}
QPushButton#WinButton {{ min-width: 34px; max-width: 34px; min-height: 30px; max-height: 30px; }}
QPushButton#TitleIcon {{ min-width: 32px; max-width: 32px; min-height: 30px; max-height: 30px; }}
QPushButton#WinButton:hover, QPushButton#TitleIcon:hover {{ background: {neutral_hover}; color: {text}; border-color: {border}; }}
QPushButton#WinButton[role="close"]:hover {{ background: {_rgba(danger, 0.85)}; border-color: transparent; color: #ffffff; }}
QPushButton#TitleText {{
    background: transparent; border: 1px solid {border}; border-radius: 8px;
    padding: 4px 10px; color: {muted}; font-size: 11px; font-weight: 700; min-height: 22px;
}}
QPushButton#TitleText:hover {{ color: {text}; border-color: {border_strong}; background: {_rgba(primary, 0.10)}; }}

/* ---------- sidebar ---------- */
QFrame#Sidebar {{
    background: transparent;
    border: none;
    border-{end_side}: 1px solid {border};
}}
QLabel#SidebarSection {{ color: {muted}; font-size: {sidebar_section_size}; font-weight: 700; letter-spacing: {sidebar_section_spacing}; padding: 10px 10px 4px 10px; }}
QScrollArea#NavScroll, QWidget#NavInner {{ background: transparent; border: none; }}
QPushButton#NavButton {{
    text-align: {text_align};
    background: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
    padding: 8px 11px;
    color: {muted};
    font-weight: 600;
    font-size: {nav_size};
}}
QPushButton#NavButton:hover {{ background: {neutral_hover}; color: {text}; }}
QPushButton#NavButton:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {_rgba(primary, 0.32)}, stop:1 {_rgba(primary, 0.10)});
    color: {text};
    border: 1px solid {_rgba(primary, 0.45)};
    font-weight: 700;
}}
QFrame#StatusCard {{
    background: qlineargradient(x1:0, y1:1, x2:1, y2:0, stop:0 {_rgba(success, 0.20)}, stop:0.55 {surface}, stop:1 {_rgba(success, 0.06)});
    border: 1px solid {_rgba(success, 0.30)};
    border-radius: 14px;
}}
QFrame#StatusCard[state="available"] {{
    background: qlineargradient(x1:0, y1:1, x2:1, y2:0, stop:0 {_rgba(primary, 0.30)}, stop:0.6 {surface}, stop:1 {_rgba(accent, 0.08)});
    border: 1px solid {_rgba(primary, 0.50)};
}}
QFrame#StatusCard[state="error"] {{
    background: qlineargradient(x1:0, y1:1, x2:1, y2:0, stop:0 {_rgba(danger, 0.20)}, stop:0.6 {surface}, stop:1 {surface});
    border: 1px solid {_rgba(danger, 0.40)};
}}
QFrame#StatusCard:hover {{ border-color: {_rgba(primary, 0.55)}; }}
QLabel#StatusTitle {{ font-size: {status_title_size}; font-weight: 700; }}
QLabel#StatusDetail {{ color: {muted}; font-size: {status_detail_size}; }}
QLabel#StatusDot {{
    min-width: 8px; max-width: 8px; min-height: 8px; max-height: 8px;
    border-radius: 4px; background: {muted};
}}
QLabel#StatusDot[state="online"] {{ background: {success}; }}
QLabel#StatusDot[state="offline"] {{ background: {warning}; }}
QLabel#StatusDot[state="unlinked"] {{ background: {muted}; }}

/* ---------- cards ---------- */
QFrame#GlassCard, QFrame#Panel {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {surface_top}, stop:1 {surface});
    border: 1px solid {border};
    border-radius: 14px;
}}
QFrame#StatTile {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {surface_top}, stop:1 {surface});
    border: 1px solid {border};
    border-radius: 14px;
}}
QFrame#StatTile:hover {{ border-color: {_rgba(primary, 0.38)}; }}
QFrame#HeroCard {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {_rgba(primary, 0.30)}, stop:0.55 {surface}, stop:1 {_rgba(accent, 0.10)});
    border: 1px solid {_rgba(primary, 0.38)};
    border-radius: 16px;
}}
QFrame#InsetPanel {{
    background: {_rgba(bg_alt, 0.65)};
    border: 1px solid {border};
    border-radius: 12px;
}}
QFrame#UpdateBanner {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {_rgba(primary, 0.34)}, stop:1 {_rgba(accent, 0.08)});
    border: 1px solid {_rgba(primary, 0.50)};
    border-radius: 14px;
}}
QFrame#TitleBar {{ background: {primary}; border-radius: 2px; min-width: 3px; max-width: 3px; min-height: 14px; max-height: 14px; }}
QFrame#Divider {{ background: {border}; border: none; min-height: 1px; max-height: 1px; }}

/* ---------- segmented control & tiles ---------- */
QFrame#Segmented {{
    background: {_rgba(bg_alt, 0.85)};
    border: 1px solid {border};
    border-radius: 11px;
}}
QPushButton#SegButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 6px 14px;
    color: {muted};
    font-weight: 600;
    font-size: 12px;
}}
QPushButton#SegButton:hover {{ color: {text}; background: {neutral_hover}; }}
QPushButton#SegButton:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {primary}, stop:1 {accent});
    color: #ffffff;
    border: 1px solid {_rgba("#ffffff", 0.14)};
    font-weight: 700;
}}
QPushButton#SegButton:disabled {{ color: {_rgba(muted, 0.5)}; }}
QFrame#SelectableTile {{
    background: {_rgba(bg_alt, 0.65)};
    border: 1px solid {border};
    border-radius: 12px;
}}
QFrame#SelectableTile:hover {{ border-color: {_rgba(primary, 0.45)}; background: {_rgba(primary, 0.06)}; }}
QFrame#SelectableTile[selected="true"] {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {_rgba(primary, 0.26)}, stop:1 {_rgba(primary, 0.08)});
    border: 1px solid {primary};
}}
QFrame#SelectableTile[disabled="true"] {{ background: {_rgba(bg_alt, 0.35)}; border-color: {_rgba(muted, 0.18)}; }}
QFrame#ActionTile {{
    background: {_rgba(bg_alt, 0.65)};
    border: 1px solid {border};
    border-radius: 12px;
}}
QFrame#ActionTile:hover {{ border-color: {_rgba(primary, 0.55)}; background: {_rgba(primary, 0.10)}; }}
QFrame#ActionTile[danger="true"]:hover {{ border-color: {_rgba(danger, 0.65)}; background: {_rgba(danger, 0.12)}; }}
QFrame#ListRow {{
    background: {_rgba(bg_alt, 0.55)};
    border: 1px solid {border};
    border-radius: 12px;
}}
QFrame#ListRow:hover {{ border-color: {_rgba(primary, 0.42)}; background: {_rgba(primary, 0.06)}; }}
QFrame#ListRow[selected="true"] {{ border-color: {primary}; background: {_rgba(primary, 0.12)}; }}

/* ---------- typography ---------- */
QLabel#PageTitle {{ font-size: {page_title_size}; font-weight: 800; }}
QLabel#PageSubtitle {{ color: {muted}; font-size: {page_subtitle_size}; }}
QLabel#SectionTitle {{ font-size: {section_title_size}; font-weight: 700; }}
QLabel#CardSubtitle {{ color: {muted}; font-size: {card_subtitle_size}; }}
QLabel#SectionLabel {{ color: {muted}; font-size: 10px; font-weight: 700; letter-spacing: {section_label_spacing}; }}
QLabel#Muted {{ color: {muted}; }}
QLabel#KeyLabel {{ color: {muted}; font-size: {key_label_size}; }}
QLabel#ValueLabel {{ font-size: {value_label_size}; font-weight: 600; }}
QLabel#MetricTitle {{ color: {muted}; font-size: {metric_title_size}; font-weight: 600; }}
QLabel#MetricValue {{ font-size: {metric_value_size}; font-weight: 800; }}
QLabel#MetricValue[state="unavailable"] {{ font-size: {metric_unavailable_size}; font-weight: 600; color: {muted}; }}
QLabel#MetricSub {{ color: {muted}; font-size: {metric_sub_size}; }}
QLabel#Chip {{
    background: {neutral_fill};
    border: 1px solid {border};
    border-radius: 8px;
    padding: 4px 10px;
    color: {text};
    font-size: 11.5px;
    font-weight: 600;
}}
QLabel#Chip[tone="accent"] {{ color: {accent}; border-color: {_rgba(primary, 0.35)}; background: {_rgba(primary, 0.10)}; }}
QLabel#Chip[tone="success"] {{ color: {success}; border-color: {_rgba(success, 0.35)}; background: {_rgba(success, 0.10)}; }}
QLabel#Chip[tone="warning"] {{ color: {warning}; border-color: {_rgba(warning, 0.35)}; background: {_rgba(warning, 0.10)}; }}
QLabel#Chip[tone="danger"] {{ color: {danger}; border-color: {_rgba(danger, 0.35)}; background: {_rgba(danger, 0.10)}; }}
QLabel#Chip[tone="muted"] {{ color: {muted}; }}
QLabel#CodeDisplay {{
    font-family: "Consolas", "Cascadia Mono", "Courier New", monospace;
    font-size: 28px; font-weight: 800; letter-spacing: 4px;
    color: {accent}; background: {_rgba(primary, 0.08)};
    border: 1px solid {_rgba(primary, 0.35)}; border-radius: 12px; padding: 14px 18px;
}}
QLabel[tone="error"] {{ color: {danger}; }}
QLabel[tone="success"] {{ color: {success}; }}
QLabel[tone="warning"] {{ color: {warning}; }}
QLabel[tone="muted"] {{ color: {muted}; }}
QLabel[tone="accent"] {{ color: {accent}; }}

/* ---------- badges ---------- */
QLabel#Badge, QLabel#BadgeSuccess, QLabel#BadgeSoon, QLabel#BadgeWarning, QLabel#BadgeDanger, QLabel#BadgeMuted {{
    border-radius: 9px;
    padding: 3px 9px;
    font-size: {badge_size};
    font-weight: 700;
}}
QLabel#Badge {{ background: {_rgba(primary, 0.16)}; color: {accent}; border: 1px solid {_rgba(primary, 0.36)}; }}
QLabel#BadgeSuccess {{ background: {_rgba(success, 0.13)}; color: {success}; border: 1px solid {_rgba(success, 0.38)}; }}
QLabel#BadgeSoon, QLabel#BadgeWarning {{ background: {_rgba(warning, 0.12)}; color: {warning}; border: 1px solid {_rgba(warning, 0.36)}; }}
QLabel#BadgeDanger {{ background: {_rgba(danger, 0.13)}; color: {danger}; border: 1px solid {_rgba(danger, 0.38)}; }}
QLabel#BadgeMuted {{ background: {neutral_fill}; color: {muted}; border: 1px solid {border}; }}

/* ---------- buttons ---------- */
QPushButton {{
    background: {_rgba(bg_alt, 0.75)};
    color: {text};
    border: 1px solid {border};
    border-radius: 9px;
    padding: 7px 14px;
    font-weight: 600;
}}
QPushButton:hover {{ border-color: {_rgba(primary, 0.55)}; background: {_rgba(primary, 0.12)}; }}
QPushButton:pressed {{ background: {_rgba(primary, 0.22)}; }}
QPushButton:disabled {{ color: {_rgba(muted, 0.55)}; border-color: {_rgba(muted, 0.16)}; background: {_rgba(bg_alt, 0.35)}; }}
QPushButton#Primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {primary}, stop:1 {accent});
    color: #ffffff;
    border: 1px solid {_rgba("#ffffff", 0.14)};
    padding: 8px 18px;
    font-weight: 700;
}}
QPushButton#Primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {accent}, stop:1 {primary});
    border: 1px solid {_rgba("#ffffff", 0.28)};
}}
QPushButton#Primary:pressed {{ background: {primary}; border: 1px solid {primary}; }}
QPushButton#Primary:disabled {{
    background: {_rgba(muted, 0.18)};
    color: {_rgba(muted, 0.65)};
    border: 1px solid transparent;
}}
QPushButton#Soft {{
    background: {_rgba(primary, 0.14)};
    border: 1px solid {_rgba(primary, 0.34)};
    color: {accent};
}}
QPushButton#Soft:hover {{ background: {_rgba(primary, 0.24)}; border-color: {primary}; }}
QPushButton#Danger {{ border-color: {_rgba(danger, 0.45)}; color: {danger}; background: {_rgba(danger, 0.07)}; }}
QPushButton#Danger:hover {{ background: {_rgba(danger, 0.16)}; border-color: {danger}; }}
QPushButton#Danger:disabled {{ color: {_rgba(muted, 0.55)}; border-color: {_rgba(muted, 0.2)}; background: transparent; }}
QPushButton#Ghost {{ background: transparent; border-color: transparent; color: {muted}; padding: 6px 10px; }}
QPushButton#Ghost:hover {{ background: {neutral_hover}; color: {text}; border-color: transparent; }}
QPushButton#Small, QPushButton[variant="small"] {{ padding: 4px 10px; font-size: {small_button_size}; border-radius: 7px; }}

/* ---------- inputs ---------- */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: {input_bg};
    border: 1px solid {border};
    border-radius: 9px;
    padding: 7px 11px;
    color: {text};
    selection-background-color: {_rgba(primary, 0.5)};
    selection-color: #ffffff;
}}
QLineEdit:hover, QTextEdit:hover, QPlainTextEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{
    border-color: {_rgba(primary, 0.45)};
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
    height: 5px;
    background: {neutral_line if light else "rgba(255, 255, 255, 0.10)"};
    border: none;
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
    margin: -6px 0;
    border-radius: 8px;
    background: #ffffff;
    border: 2px solid {primary};
}}
QSlider::handle:horizontal:hover {{ background: {accent}; border-color: {accent}; }}
QSlider::handle:horizontal:disabled {{ background: {muted}; border-color: {_rgba(muted, 0.4)}; }}
QSlider#TealSlider::sub-page:horizontal {{ background: {success}; }}
QSlider#TealSlider::handle:horizontal {{ border-color: {success}; }}
QSlider#TealSlider::handle:horizontal:hover {{ background: {success}; border-color: {success}; }}
QCheckBox {{ spacing: 10px; color: {text}; }}
{checkbox_extra}

/* ---------- lists, tables, trees ---------- */
QListWidget, QTreeWidget, QTableWidget, QTextBrowser {{
    background: {_rgba(bg_alt, 0.55)};
    border: 1px solid {border};
    border-radius: 12px;
    padding: 4px;
    alternate-background-color: {neutral_fill};
    outline: 0;
}}
QTextBrowser#ReleaseNotes {{ background: {_rgba(bg_alt, 0.5)}; border: 1px solid {border}; border-radius: 10px; padding: 6px 8px; }}
QListWidget::item {{ padding: 8px 10px; border-radius: 8px; margin: 1px 2px; }}
QListWidget::item:hover, QTreeWidget::item:hover {{ background: {neutral_hover}; }}
QListWidget::item:selected, QTreeWidget::item:selected {{ background: {_rgba(primary, 0.22)}; color: {text}; }}
QTableWidget::item {{ padding: 7px 9px; border: none; }}
QTableWidget::item:hover {{ background: {neutral_hover}; }}
QTableWidget::item:selected {{ background: {_rgba(primary, 0.20)}; color: {text}; }}
QTreeWidget::branch {{ background: transparent; }}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{
    background-color: transparent;
    color: {muted};
    border: none;
    border-bottom: 1px solid {border};
    padding: 8px 10px;
    font-weight: 700;
    font-size: {table_head_size};
}}
QTableCornerButton::section {{ background: transparent; border: none; }}

/* ---------- progress, tabs, menus ---------- */
QProgressBar {{
    background: {neutral_line if light else "rgba(255, 255, 255, 0.09)"};
    border: none;
    border-radius: 4px;
    min-height: 7px;
    max-height: 7px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    border-radius: 4px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {primary}, stop:1 {accent});
}}
QProgressBar#TealProgress::chunk {{ background: {success}; }}
QProgressBar#UpdateProgress {{ min-height: 8px; max-height: 8px; border-radius: 4px; }}
QProgressBar#UpdateProgress::chunk {{ border-radius: 4px; }}
QTabWidget::pane {{ border: 1px solid {border}; border-radius: 12px; background: {surface}; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {muted}; padding: 8px 14px; border-radius: 8px; margin-{end_side}: 4px; font-weight: 600; }}
QTabBar::tab:selected {{ background: {_rgba(primary, 0.22)}; color: {text}; }}
QMenu {{ background: {surface_hi}; border: 1px solid {border}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 14px; border-radius: 7px; }}
QMenu::item:selected {{ background: {_rgba(primary, 0.24)}; }}

/* ---------- scrollbars ---------- */
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {_rgba(muted, 0.28)}; border-radius: 3px; min-height: 36px; }}
QScrollBar::handle:vertical:hover {{ background: {_rgba(primary, 0.65)}; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {_rgba(muted, 0.28)}; border-radius: 3px; min-width: 36px; }}
QScrollBar::handle:horizontal:hover {{ background: {_rgba(primary, 0.65)}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0px; width: 0px; border: none; background: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolTip {{ background: {surface_hi}; color: {text}; border: 1px solid {border}; padding: 6px 8px; }}
QLabel#Toast {{
    background: {surface_hi};
    border: 1px solid {primary};
    border-radius: 12px;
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
    colors.setdefault("surface", "rgba(19, 19, 28, 0.88)")
    colors.setdefault("surfaceStrong", "rgba(14, 14, 22, 0.97)")
    colors.setdefault("muted", "#8f93a6")
    colors.setdefault("secondary", colors["primary"])
    colors.setdefault("border", "rgba(255, 255, 255, 0.075)")
    colors.setdefault("glow", colors["primary"])
    colors.setdefault("success", "#2dd4a8")
    colors.setdefault("warning", "#f5b84a")
    colors.setdefault("danger", "#ff5d6c")
    colors.setdefault("gradient", [colors["primary"], colors["accent"]])
    return theme


def make_custom_theme(theme_id: str, base: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    theme = effective_theme({**settings, "theme_id": base["id"], "custom_themes": []})
    theme["id"] = theme_id
    theme["name"] = {"en": theme_id, "fa": theme_id}
    theme["custom"] = True
    return theme
