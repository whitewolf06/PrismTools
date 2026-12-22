"""WhiteKit Dark-First design system (ShiftApp / WhiteVPN / Fono vibe) + Legato Sans."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFontDatabase,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPalette,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .config import get_assets_dir

# Base surface palettes: Dark-First obsidian atmosphere & clean daylight Light sibling
_BASE_THEMES: dict[str, dict[str, Any]] = {
    "dark": {
        "name": "dark",
        "is_dark": True,
        "bg": "#0c1016",
        "bg_page": "#0c1016",
        "sidebar_bg": "#0f141b",
        "bg_raised": "#131922",
        "bg_soft": "#18202b",
        "bg_hover": "#1f2937",
        "input_bg": "#0d1219",
        "disabled_bg": "#151b24",
        "border": "#222b38",
        "border_2": "#374355",
        "text": "#edf2f7",
        "text_2": "#94a3b8",
        "text_3": "#64748b",
        "success": "#34d399",
        "success_soft": "#102822",
        "success_soft_hover": "#15362d",
        "success_border": "#1f5a47",
        "ok_text": "#6ee7b7",
        "warn": "#fbbf24",
        "warn_soft": "#2c2313",
        "warn_border": "#6b501d",
        "warn_text": "#fcd34d",
        "danger": "#fb7185",
        "danger_hover": "#fda4af",
        "danger_soft": "#2d161f",
        "danger_soft_hover": "#3d1d29",
        "danger_border": "#722d40",
        "err_text": "#fda4af",
        "log_bg": "#080b10",
        "log_border": "#1d2530",
        "log_text": "#dbe4f0",
        "wave_bg": "#0d1219",
        "wave_outer": "#131922",
        "wave_muted": "#334155",
        "wave_dim_fill": (6, 9, 14, 130),
        "wave_playhead": "#f8fafc",
        "wave_start": "#34d399",
        "wave_end": "#fb7185",
        "hero_bg_1": "#111a26",
        "hero_bg_2": "#142230",
        "chevron_color": "#94a3b8",
        # Tactile skeuomorphic depth tokens (Dark-First anodized slate)
        "card_top": "#1a2331",
        "card_bottom": "#10161f",
        "card_hover_top": "#212c3d",
        "card_hover_bottom": "#141c28",
        "bevel_hi": "#334257",
        "bevel_lo": "#06090e",
        "inset_top": "#06090e",
        "inset_bottom": "#253143",
        "btn_top": "#243042",
        "btn_bottom": "#161e2b",
        "btn_hover_top": "#2d3b50",
        "btn_hover_bottom": "#1c2636",
        "btn_press_top": "#111721",
        "btn_press_bottom": "#1b2433",
        "sidebar_top": "#141b26",
        "sidebar_bottom": "#0b1017",
        "header_top": "#131924",
        "header_bottom": "#0b0f16",
        "input_top": "#080c12",
        "input_bottom": "#101620",
    },
    "light": {
        "name": "light",
        "is_dark": False,
        "bg": "#ffffff",
        "bg_page": "#f4f7fb",
        "sidebar_bg": "#ffffff",
        "bg_raised": "#ffffff",
        "bg_soft": "#eef2f7",
        "bg_hover": "#e2e8f0",
        "input_bg": "#ffffff",
        "disabled_bg": "#f1f5f9",
        "border": "#dce3ec",
        "border_2": "#94a3b8",
        "text": "#0f172a",
        "text_2": "#475569",
        "text_3": "#64748b",
        "success": "#10b981",
        "success_soft": "#ecfdf5",
        "success_soft_hover": "#d1fae5",
        "success_border": "#a7f3d0",
        "ok_text": "#047857",
        "warn": "#d97706",
        "warn_soft": "#fffbeb",
        "warn_border": "#fde68a",
        "warn_text": "#b45309",
        "danger": "#e11d48",
        "danger_hover": "#be123c",
        "danger_soft": "#fff1f2",
        "danger_soft_hover": "#ffe4e6",
        "danger_border": "#fecdd3",
        "err_text": "#be123c",
        "log_bg": "#11161f",
        "log_border": "#1e293b",
        "log_text": "#e2e8f0",
        "wave_bg": "#ffffff",
        "wave_outer": "#f4f7fb",
        "wave_muted": "#cbd5e1",
        "wave_dim_fill": (15, 23, 42, 16),
        "wave_playhead": "#0f172a",
        "wave_start": "#10b981",
        "wave_end": "#e11d48",
        "hero_bg_1": "#ffffff",
        "hero_bg_2": "#eef6fa",
        "chevron_color": "#475569",
        # Tactile skeuomorphic depth tokens (Light sculpted porcelain/aluminum)
        "card_top": "#ffffff",
        "card_bottom": "#f1f5fb",
        "card_hover_top": "#ffffff",
        "card_hover_bottom": "#e7eef8",
        "bevel_hi": "#ffffff",
        "bevel_lo": "#b8c5d6",
        "inset_top": "#becad9",
        "inset_bottom": "#ffffff",
        "btn_top": "#ffffff",
        "btn_bottom": "#e5edf6",
        "btn_hover_top": "#ffffff",
        "btn_hover_bottom": "#dae4f2",
        "btn_press_top": "#d8e2ef",
        "btn_press_bottom": "#edf2f8",
        "sidebar_top": "#ffffff",
        "sidebar_bottom": "#f0f5fb",
        "header_top": "#ffffff",
        "header_bottom": "#ecf2f9",
        "input_top": "#eaf0f7",
        "input_bottom": "#ffffff",
    },
}

# Signature WhiteWolf suite accent presets
_ACCENT_PALETTES: dict[str, dict[str, dict[str, Any]]] = {
    "mint": {
        "dark": {
            "accent": "#34d399",
            "accent_2": "#38bdf8",
            "accent_hover": "#4adeaa",
            "accent_active": "#24b882",
            "accent_soft": "#102825",
            "accent_soft_hover": "#153632",
            "accent_border": "#226756",
            "accent_border_hover": "#34d399",
            "on_accent": "#061b14",
            "accent_disabled_bg": "#1e3d35",
            "accent_disabled_text": "#5e8f81",
            "wave_sel_fill": (52, 211, 153, 34),
            "wave_active": "#34d399",
        },
        "light": {
            "accent": "#0d9488",
            "accent_2": "#0284c7",
            "accent_hover": "#0f766e",
            "accent_active": "#115e59",
            "accent_soft": "#edfbfa",
            "accent_soft_hover": "#d7f5f2",
            "accent_border": "#99ddd6",
            "accent_border_hover": "#0d9488",
            "on_accent": "#ffffff",
            "accent_disabled_bg": "#99d1cc",
            "accent_disabled_text": "#ffffff",
            "wave_sel_fill": (13, 148, 136, 28),
            "wave_active": "#0d9488",
        },
    },
    "cyan": {
        "dark": {
            "accent": "#38bdf8",
            "accent_2": "#818cf8",
            "accent_hover": "#5ccbfa",
            "accent_active": "#22a7e3",
            "accent_soft": "#102333",
            "accent_soft_hover": "#153147",
            "accent_border": "#245778",
            "accent_border_hover": "#38bdf8",
            "on_accent": "#061826",
            "accent_disabled_bg": "#1e374a",
            "accent_disabled_text": "#6389a6",
            "wave_sel_fill": (56, 189, 248, 34),
            "wave_active": "#38bdf8",
        },
        "light": {
            "accent": "#0284c7",
            "accent_2": "#4f46e5",
            "accent_hover": "#0369a1",
            "accent_active": "#075985",
            "accent_soft": "#eef7fd",
            "accent_soft_hover": "#dceefa",
            "accent_border": "#a4d4f2",
            "accent_border_hover": "#0284c7",
            "on_accent": "#ffffff",
            "accent_disabled_bg": "#9bc8e3",
            "accent_disabled_text": "#ffffff",
            "wave_sel_fill": (2, 132, 199, 26),
            "wave_active": "#0284c7",
        },
    },
    "blue": {
        "dark": {
            "accent": "#4f8cff",
            "accent_2": "#34d399",
            "accent_hover": "#6aa0ff",
            "accent_active": "#3b76eb",
            "accent_soft": "#15223a",
            "accent_soft_hover": "#1c2e4f",
            "accent_border": "#2e4e85",
            "accent_border_hover": "#4f8cff",
            "on_accent": "#ffffff",
            "accent_disabled_bg": "#243554",
            "accent_disabled_text": "#6e84ad",
            "wave_sel_fill": (79, 140, 255, 36),
            "wave_active": "#4f8cff",
        },
        "light": {
            "accent": "#2563eb",
            "accent_2": "#10b981",
            "accent_hover": "#1d4ed8",
            "accent_active": "#1e40af",
            "accent_soft": "#eff6ff",
            "accent_soft_hover": "#dbeafe",
            "accent_border": "#bfdbfe",
            "accent_border_hover": "#2563eb",
            "on_accent": "#ffffff",
            "accent_disabled_bg": "#93c5fd",
            "accent_disabled_text": "#ffffff",
            "wave_sel_fill": (37, 99, 235, 26),
            "wave_active": "#2563eb",
        },
    },
    "indigo": {
        "dark": {
            "accent": "#b9b4ff",
            "accent_2": "#f09bb7",
            "accent_hover": "#cfcaff",
            "accent_active": "#a29ce9",
            "accent_soft": "#24223c",
            "accent_soft_hover": "#2f2c4c",
            "accent_border": "#605a8c",
            "accent_border_hover": "#b9b4ff",
            "on_accent": "#1e1b3a",
            "accent_disabled_bg": "#363354",
            "accent_disabled_text": "#7c7999",
            "wave_sel_fill": (185, 180, 255, 34),
            "wave_active": "#b9b4ff",
        },
        "light": {
            "accent": "#343289",
            "accent_2": "#941747",
            "accent_hover": "#2b2970",
            "accent_active": "#211f61",
            "accent_soft": "#f0efff",
            "accent_soft_hover": "#dedcf5",
            "accent_border": "#b0afd7",
            "accent_border_hover": "#343289",
            "on_accent": "#ffffff",
            "accent_disabled_bg": "#b0afd7",
            "accent_disabled_text": "#ffffff",
            "wave_sel_fill": (52, 50, 137, 26),
            "wave_active": "#343289",
        },
    },
}

_LOADED_FONT_FAMILY: str = ""
_CURRENT_THEME: str = "dark"
_CURRENT_ACCENT: str = "mint"


def get_theme(theme_name: str | None = None, accent_name: str | None = None) -> dict[str, Any]:
    """Return merged surface + accent tokens for ('dark'|'light', 'mint'|'cyan'|'blue'|'indigo')."""
    tn = theme_name or _CURRENT_THEME
    if tn in ("legato-dark", "graphite"):
        tn = "dark"
    elif tn in ("legato", "white"):
        tn = "light"
    if tn not in ("dark", "light"):
        tn = "dark"

    an = accent_name or _CURRENT_ACCENT
    if an not in _ACCENT_PALETTES:
        an = "mint"

    merged = dict(_BASE_THEMES[tn])
    merged.update(_ACCENT_PALETTES[an][tn])
    merged["accent_name"] = an
    return merged


def set_active_theme_state(theme_name: str, accent_name: str) -> None:
    global _CURRENT_THEME, _CURRENT_ACCENT
    _CURRENT_THEME = "light" if theme_name == "light" else "dark"
    _CURRENT_ACCENT = accent_name if accent_name in _ACCENT_PALETTES else "mint"


def load_legato_fonts() -> str:
    """Register bundled Legato Sans (Gavia Sans) desktop TTF weights in Qt."""
    global _LOADED_FONT_FAMILY
    if _LOADED_FONT_FAMILY:
        return _LOADED_FONT_FAMILY

    fonts_dir = get_assets_dir() / "fonts"
    detected_family = ""
    if fonts_dir.is_dir():
        for ttf in sorted(fonts_dir.glob("*.ttf")):
            fid = QFontDatabase.addApplicationFont(str(ttf))
            if fid >= 0:
                families = QFontDatabase.applicationFontFamilies(fid)
                if families and not detected_family:
                    detected_family = families[0]

    _LOADED_FONT_FAMILY = detected_family or "Segoe UI"
    return _LOADED_FONT_FAMILY


def _ensure_chevron_icon(theme_name: str) -> Path:
    t = get_theme(theme_name)
    out = get_assets_dir() / f"chevron_wk_{t['name']}.png"
    if not out.is_file():
        size = 24
        img = QImage(size, size, QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor(t["chevron_color"]))
        pen.setWidthF(2.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPolyline([QPointF(5.5, 9.0), QPointF(12.0, 15.5), QPointF(18.5, 9.0)])
        p.end()
        out.parent.mkdir(parents=True, exist_ok=True)
        img.save(str(out), "PNG")
    return out


def _ensure_check_icon(theme_name: str, accent_name: str) -> Path:
    t = get_theme(theme_name, accent_name)
    out = get_assets_dir() / f"check_wk_{t['name']}_{t['accent_name']}.png"
    if not out.is_file():
        size = 24
        img = QImage(size, size, QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor(t["on_accent"]))
        pen.setWidthF(2.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPolyline([QPointF(5.5, 12.5), QPointF(10.0, 17.0), QPointF(18.5, 7.5)])
        p.end()
        out.parent.mkdir(parents=True, exist_ok=True)
        img.save(str(out), "PNG")
    return out


def apply_windows_titlebar_theme(window: QWidget, is_dark: bool) -> None:
    """Sync Windows 10/11 native titlebar to dark/light mode."""
    if sys.platform != "win32":
        return
    try:
        hwnd = int(window.winId())
        value = ctypes.c_int(1 if is_dark else 0)
        dwmapi = ctypes.windll.dwmapi
        res = dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
        if res != 0:
            dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


def build_app_palette(theme_name: str = "dark", accent_name: str = "mint") -> QPalette:
    """Build a matching Qt QPalette so Fusion popups (QComboBox, QToolTip, menus) never flash white."""
    t = get_theme(theme_name, accent_name)
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(t["bg_page"]))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.Base, QColor(t["bg_raised"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(t["bg_soft"]))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(t["sidebar_bg"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.Text, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.Button, QColor(t["bg_soft"]))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.BrightText, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(t["accent_soft"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(t["accent"]))
    pal.setColor(QPalette.ColorRole.Link, QColor(t["accent"]))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(t["text_3"]))

    # Disabled group
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, QColor(t["text_3"]))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(t["text_3"]))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(t["text_3"]))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Base, QColor(t["disabled_bg"]))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Button, QColor(t["disabled_bg"]))
    return pal


def _mix_hex(hex_a: str, hex_b: str, weight_b: float) -> str:
    """Blend two #rrggbb colors linearly (weight_b in 0..1) for tactile skeuomorphic bevels."""
    a = hex_a.lstrip("#")
    b = hex_b.lstrip("#")
    if len(a) != 6 or len(b) != 6:
        return hex_a
    t = max(0.0, min(1.0, weight_b))
    r = int(round(int(a[0:2], 16) * (1.0 - t) + int(b[0:2], 16) * t))
    g = int(round(int(a[2:4], 16) * (1.0 - t) + int(b[2:4], 16) * t))
    bl = int(round(int(a[4:6], 16) * (1.0 - t) + int(b[4:6], 16) * t))
    return f"#{r:02x}{g:02x}{bl:02x}"


_QSS_CACHE: dict[tuple[str, str], str] = {}


def get_app_stylesheet(theme_name: str = "dark", accent_name: str = "mint") -> str:
    """Build (and cache) complete PrismTools QSS stylesheet for instant scoped theme switching."""
    set_active_theme_state(theme_name, accent_name)
    t = get_theme(theme_name, accent_name)
    cache_key = (t["name"], t["accent_name"])
    cached = _QSS_CACHE.get(cache_key)
    if cached is not None:
        return cached
    font = load_legato_fonts()
    chevron_url = _ensure_chevron_icon(t["name"]).as_posix()
    check_url = _ensure_check_icon(t["name"], t["accent_name"]).as_posix()

    violet = "#c19af8" if t["is_dark"] else "#7444bd"
    violet_bg = "#2b233d" if t["is_dark"] else "#f5efff"
    violet_edge = "#60517b" if t["is_dark"] else "#d6c5ef"
    qss = f"""
QMainWindow, QWidget {{
    background-color: {t["bg_page"]};
    color: {t["text"]};
    font-family: "{font}", "Segoe UI", Arial, sans-serif;
    font-size: 13.5px;
}}

QLabel {{
    background-color: transparent;
}}

QScrollArea, QScrollArea > QWidget > QWidget {{
    background-color: {t["bg_page"]};
}}

QFrame#Card .QWidget,
QFrame#TactileCard .QWidget,
QFrame#HeroBanner .QWidget,
QWidget#SubRowWrap {{
    background-color: transparent;
}}

/* ---------- Top Workspace Header ---------- */
QFrame#AppHeader {{
    background-color: {t["bg_page"]};
    border-bottom: 1px solid {t["border"]};
}}

QLabel#PageTitle {{
    font-size: 19px;
    font-weight: 700;
    color: {t["text"]};
    background-color: transparent;
}}

QLabel#ThemeBadge {{
    font-size: 11.5px;
    font-weight: 600;
    color: {t["accent"]};
    background-color: {t["accent_soft"]};
    border: 1px solid {t["accent_border"]};
    border-radius: 7px;
    padding: 3px 9px;
}}

QLabel#TagOk {{
    font-size: 11.5px;
    font-weight: 600;
    color: {t["ok_text"]};
    background-color: {t["success_soft"]};
    border: 1px solid {t["success_border"]};
    border-radius: 7px;
    padding: 2px 8px;
}}

QLabel#TagNeutral {{
    font-size: 11.5px;
    font-weight: 500;
    color: {t["text_2"]};
    background-color: {t["bg_soft"]};
    border: 1px solid {t["border"]};
    border-radius: 7px;
    padding: 2px 8px;
}}

/* ---------- Segmented Pill Control (Clean Flat Recessed Track) ---------- */
QFrame#WlSegmented {{
    background-color: {t["input_bg"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
}}

QPushButton#CaptureAction {{
    background: transparent; color: {t["text"]}; font-size: 13px; font-weight: 550;
    padding: 5px 8px; min-height: 22px; border: 1px solid transparent; border-radius: 7px;
}}
QPushButton#CaptureAction:hover, QPushButton#CaptureAction:focus {{
    background: {t["accent_soft"]}; border-color: {t["accent_border"]}; color: {t["accent"]};
}}
QPushButton#RemoveItem {{
    padding: 0; min-height: 0; border: none; border-radius: 6px;
    background: transparent; color: {t["err_text"]}; font-size: 15px;
}}
QPushButton#RemoveItem:hover, QPushButton#RemoveItem:focus {{ background: rgba(232, 63, 78, 0.15); }}
QPushButton#WlSegmentedItem {{
    background-color: transparent;
    color: {t["text_2"]};
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 4px 12px;
    font-size: 12.5px;
    font-weight: 500;
    min-height: 22px;
}}

QPushButton#WlSegmentedItem:hover {{
    color: {t["text"]};
}}

QPushButton#WlSegmentedItem[active="true"] {{
    background-color: {t["accent_soft"]};
    color: {t["accent"]};
    border: 1px solid {t["accent_border"]};
    font-weight: 600;
}}

QPushButton#WlSegmentedItem:disabled {{
    color: {t["text_3"]};
}}

/* ---------- Cards & Containers ---------- */
QFrame#Card {{
    background-color: {t["bg_raised"]};
    border: 1px solid {t["border"]};
    border-radius: 12px;
}}

QFrame#InteractiveCard {{
    background-color: {t["bg_raised"]};
    border: 1px solid {t["border"]};
    border-radius: 12px;
}}

QFrame#InteractiveCard:hover {{
    background-color: {t["bg_soft"]};
    border: 1px solid {t["accent_border"]};
}}

QFrame#WlAccordion {{
    background-color: {t["bg_raised"]};
    border: 1px solid {t["border"]};
    border-radius: 11px;
}}

QFrame#DropZone {{
    background-color: {t["bg_raised"]};
    border: 1.5px dashed {t["border_2"]};
    border-radius: 12px;
}}

QFrame#DropZone:hover {{
    border-color: {t["accent_border_hover"]};
    background-color: {t["accent_soft"]};
}}

QFrame#DropZone[dragActive="true"] {{
    background-color: {t["accent_soft"]};
    border: 1.5px dashed {t["accent"]};
}}

/* ---------- Typography ---------- */
QLabel#SectionTitle {{
    font-size: 13.5px;
    font-weight: 600;
    color: {t["text"]};
    background-color: transparent;
}}

QLabel#DropTitle {{
    font-size: 14.5px;
    font-weight: 600;
    color: {t["text"]};
    background-color: transparent;
}}

QLabel#MutedLabel {{
    color: {t["text_2"]};
    font-size: 12px;
    background-color: transparent;
}}

QLabel#VideoTitle {{
    font-size: 14.5px;
    font-weight: 600;
    color: {t["text"]};
    background-color: transparent;
}}

QLabel#PercentLabel {{
    color: {t["accent"]};
    font-size: 12.5px;
    font-weight: 700;
    background-color: transparent;
}}

QLabel#KbdPill {{
    background-color: {t["input_bg"]};
    color: {t["text_2"]};
    border: 1px solid {t["border_2"]};
    border-radius: 6px;
    padding: 2px 7px;
    font-family: "Cascadia Mono", Consolas, monospace;
    font-size: 11px;
}}

/* ---------- Banners / Alerts ---------- */
QLabel#BannerNormal {{
    color: {t["text_2"]};
    background-color: transparent;
    padding: 3px 0;
    font-size: 13px;
}}

QLabel#BannerSuccess, QLabel#BannerError, QLabel#BannerWarning {{
    border-radius: 9px;
    padding: 8px 12px;
    font-size: 13px;
    font-weight: 500;
}}

QLabel#BannerSuccess {{
    color: {t["ok_text"]};
    background-color: {t["success_soft"]};
    border: 1px solid {t["success_border"]};
}}

QLabel#BannerError {{
    color: {t["err_text"]};
    background-color: {t["danger_soft"]};
    border: 1px solid {t["danger_border"]};
}}

QLabel#BannerWarning {{
    color: {t["warn_text"]};
    background-color: {t["warn_soft"]};
    border: 1px solid {t["warn_border"]};
}}

/* ---------- Inputs & Selects (Crisp Matte Wells) ---------- */
QLineEdit, QComboBox {{
    background-color: {t["input_bg"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    border-radius: 9px;
    padding: 6px 12px;
    min-height: 22px;
    font-size: 13.5px;
    selection-background-color: {t["accent_soft"]};
    selection-color: {t["accent"]};
}}

QLineEdit:hover, QComboBox:hover {{
    border: 1px solid {t["border_2"]};
}}

QLineEdit:focus, QComboBox:focus {{
    border: 1.5px solid {t["accent"]};
}}

QLineEdit:disabled, QComboBox:disabled {{
    background-color: {t["disabled_bg"]};
    color: {t["text_3"]};
    border: 1px solid {t["border"]};
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 28px;
    border: none;
    border-top-right-radius: 9px;
    border-bottom-right-radius: 9px;
    background-color: transparent;
}}

QComboBox::down-arrow {{
    image: url("{chevron_url}");
    width: 12px;
    height: 12px;
}}

QComboBox QAbstractItemView {{
    background-color: {t["sidebar_bg"]};
    color: {t["text"]};
    border: 1px solid {t["border_2"]};
    border-radius: 9px;
    padding: 4px;
    selection-background-color: {t["accent_soft"]};
    selection-color: {t["accent"]};
    outline: 0;
}}

QComboBox QAbstractItemView::item {{
    background-color: {t["sidebar_bg"]};
    color: {t["text"]};
    padding: 6px 10px;
    border-radius: 6px;
    min-height: 22px;
}}

QComboBox QAbstractItemView::item:hover,
QComboBox QAbstractItemView::item:selected {{
    background-color: {t["accent_soft"]};
    color: {t["accent"]};
}}

QToolTip {{
    background-color: {t["sidebar_bg"]};
    color: {t["text"]};
    border: 1px solid {t["border_2"]};
    border-radius: 7px;
    padding: 5px 8px;
    font-size: 12px;
}}

/* ---------- Radio & Checkbox ---------- */
QRadioButton {{
    spacing: 9px;
    background-color: transparent;
    color: {t["text"]};
    font-size: 13.5px;
}}

QRadioButton::indicator {{
    width: 14px;
    height: 14px;
    border-radius: 9px;
    border: 1.5px solid {t["border_2"]};
    background-color: {t["input_bg"]};
}}

QRadioButton::indicator:hover {{
    border-color: {t["accent"]};
}}

QRadioButton::indicator:checked {{
    width: 8px;
    height: 8px;
    border-radius: 9px;
    border: 5px solid {t["accent"]};
    background-color: {t["on_accent"]};
}}

QRadioButton:disabled {{
    color: {t["text_3"]};
}}

QCheckBox {{
    spacing: 9px;
    background-color: transparent;
    color: {t["text"]};
    font-size: 13.5px;
}}

QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 5px;
    border: 1.5px solid {t["border_2"]};
    background-color: {t["input_bg"]};
}}

QCheckBox::indicator:hover {{
    border-color: {t["accent"]};
}}

QCheckBox::indicator:checked {{
    background-color: {t["accent"]};
    border-color: {t["accent"]};
    image: url("{check_url}");
}}

QCheckBox:disabled {{
    color: {t["text_3"]};
}}

/* ---------- Clean Modern Flat Buttons ---------- */
QPushButton {{
    background-color: {t["bg_soft"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    border-radius: 9px;
    padding: 7px 14px;
    font-size: 13px;
    font-weight: 500;
    min-height: 22px;
}}

QPushButton:hover {{
    background-color: {t["bg_hover"]};
    border: 1px solid {t["border_2"]};
}}

QPushButton:pressed {{
    background-color: {t["bg_raised"]};
}}

QPushButton:disabled {{
    background-color: {t["disabled_bg"]};
    color: {t["text_3"]};
    border: 1px solid {t["border"]};
}}

QPushButton#PrimaryButton {{
    background-color: {t["accent"]};
    color: {t["on_accent"]};
    border: 1px solid {t["accent"]};
    font-weight: 600;
    padding: 8px 18px;
}}

QPushButton#PrimaryButton:hover {{
    background-color: {t["accent_hover"]};
    border: 1px solid {t["accent_hover"]};
    color: {t["on_accent"]};
}}

QPushButton#PrimaryButton:pressed {{
    background-color: {t["accent_active"]};
    border: 1px solid {t["accent_active"]};
    color: {t["on_accent"]};
}}

QPushButton#PrimaryButton:disabled {{
    background-color: {t["accent_disabled_bg"]};
    border: 1px solid {t["accent_disabled_bg"]};
    color: {t["accent_disabled_text"]};
}}

QPushButton#SoftButton {{
    background-color: {t["accent_soft"]};
    color: {t["accent"]};
    border: 1px solid {t["accent_border"]};
    font-weight: 600;
}}

QPushButton#SoftButton:hover {{
    background-color: {t["accent_soft_hover"]};
    border: 1px solid {t["accent_border_hover"]};
}}

QPushButton#SoftButton:pressed {{
    background-color: {t["accent_soft"]};
}}

QPushButton#SoftButton:disabled {{
    background-color: {t["disabled_bg"]};
    color: {t["text_3"]};
    border: 1px solid {t["border"]};
}}

QPushButton#GhostButton {{
    background-color: transparent;
    color: {t["accent"]};
    border: 1px solid transparent;
    font-weight: 500;
    padding: 6px 10px;
}}

QPushButton#GhostButton:hover {{
    background-color: {t["accent_soft"]};
    border: 1px solid transparent;
}}

QPushButton#IconButton {{
    background-color: {t["bg_raised"]};
    color: {t["text_2"]};
    border: 1px solid {t["border"]};
    border-radius: 9px;
    padding: 0px;
    min-height: 0px;
    font-size: 15px;
}}

QPushButton#IconButton:hover {{
    background-color: {t["bg_soft"]};
    border: 1px solid {t["border_2"]};
    color: {t["text"]};
}}

QPushButton#SuccessButton {{
    background-color: {t["success_soft"]};
    color: {t["ok_text"]};
    border: 1px solid {t["success_border"]};
    font-weight: 600;
}}

QPushButton#SuccessButton:hover {{
    background-color: {t["success_soft_hover"]};
    border: 1px solid {t["success"]};
}}

QPushButton#SuccessButton:disabled {{
    background-color: {t["disabled_bg"]};
    color: {t["text_3"]};
    border: 1px solid {t["border"]};
}}

QPushButton#DangerButton {{
    background-color: {t["danger_soft"]};
    color: {t["err_text"]};
    border: 1px solid {t["danger_border"]};
    font-weight: 600;
    padding: 8px 16px;
}}

QPushButton#DangerButton:hover {{
    background-color: {t["danger_soft_hover"]};
    border: 1px solid {t["danger"]};
}}

QPushButton#DangerButton:disabled {{
    background-color: {t["disabled_bg"]};
    color: {t["text_3"]};
    border: 1px solid {t["border"]};
}}

QPushButton#ToggleButton {{
    background-color: transparent;
    border: none;
    border-radius: 7px;
    color: {t["text"]};
    font-size: 13px;
    font-weight: 600;
    text-align: left;
    padding: 5px 6px;
}}

QPushButton#ToggleButton:hover {{
    background-color: {t["bg_soft"]};
    color: {t["accent"]};
}}

QPushButton#SmallButton {{
    padding: 4px 11px;
    font-size: 12.5px;
    border-radius: 8px;
    min-height: 22px;
}}

QPushButton#SoftSmallButton {{
    background-color: {t["accent_soft"]};
    color: {t["accent"]};
    border: 1px solid {t["accent_border"]};
    font-weight: 600;
    padding: 4px 11px;
    font-size: 12.5px;
    border-radius: 8px;
    min-height: 22px;
}}

QPushButton#SoftSmallButton:hover {{
    background-color: {t["accent_soft_hover"]};
    border: 1px solid {t["accent_border_hover"]};
}}

/* ---------- Progress Bar (Sleek 6px Flat) ---------- */
QProgressBar {{
    border: none;
    border-radius: 3px;
    background-color: {t["bg_hover"]};
    min-height: 6px;
    max-height: 6px;
}}

QProgressBar::chunk {{
    background-color: {t["accent"]};
    border-radius: 3px;
}}

/* ---------- Table ---------- */
QTableWidget {{
    background-color: {t["bg_raised"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
    gridline-color: {t["bg_soft"]};
    selection-background-color: {t["accent_soft"]};
    selection-color: {t["text"]};
    outline: 0;
}}

QTableWidget::item {{
    padding: 5px 10px;
}}

QHeaderView::section {{
    background-color: {t["bg_raised"]};
    color: {t["text_3"]};
    border: none;
    border-bottom: 1px solid {t["border"]};
    padding: 7px 10px;
    font-weight: 600;
    font-size: 11.5px;
}}

QTableCornerButton::section {{
    background-color: {t["bg_raised"]};
    border: none;
}}

/* ---------- Tech Log & Dev Code Editors ---------- */
QPlainTextEdit#TechLog {{
    background-color: {t["log_bg"]};
    color: {t["log_text"]};
    border: 1px solid {t["log_border"]};
    border-radius: 8px;
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 12px;
    padding: 8px;
}}

QPlainTextEdit#CodeEdit, QTextEdit#DiffView {{
    background-color: {t["input_bg"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    border-radius: 9px;
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 12.5px;
    padding: 8px;
    selection-background-color: {t["accent_soft"]};
    selection-color: {t["accent"]};
}}

QPlainTextEdit#CodeEdit:focus, QTextEdit#DiffView:focus {{
    border: 1.5px solid {t["accent"]};
}}

/* ---------- Scrollbars ---------- */
QScrollBar:vertical {{
    border: none;
    background: transparent;
    width: 8px;
    margin: 2px 0;
}}

QScrollBar::handle:vertical {{
    background: {t["border_2"]};
    min-height: 28px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical:hover {{
    background: {t["text_3"]};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar:horizontal {{
    border: none;
    background: transparent;
    height: 8px;
    margin: 0 2px;
}}

QScrollBar::handle:horizontal {{
    background: {t["border_2"]};
    min-width: 28px;
    border-radius: 4px;
}}

QScrollBar::handle:horizontal:hover {{
    background: {t["text_3"]};
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}

/* ---------- Slider ---------- */
QSlider::groove:horizontal {{
    border: none;
    height: 6px;
    background: {t["bg_hover"]};
    border-radius: 3px;
}}

QSlider::sub-page:horizontal {{
    background: {t["accent"]};
    border-radius: 3px;
}}

QSlider::handle:horizontal {{
    background: {t["bg_raised"]};
    border: 2px solid {t["accent"]};
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 9px;
}}

QSlider::handle:horizontal:hover {{
    background: {t["accent_soft"]};
}}

/* ---------- Dividers ---------- */
QFrame#Divider {{
    background-color: {t["border"]};
    border: none;
    max-height: 1px;
    min-height: 1px;
}}

/* ---------- Dialogs & Menus ---------- */
QMessageBox {{
    background-color: {t["bg_raised"]};
}}

QMenu {{
    background-color: {t["sidebar_bg"]};
    color: {t["text"]};
    border: 1px solid {t["border_2"]};
    border-radius: 10px;
    padding: 5px;
}}

QMenu::item {{
    padding: 7px 14px;
    border-radius: 6px;
}}

QMenu::item:selected {{
    background-color: {t["accent_soft"]};
    color: {t["accent"]};
}}

QMenu::separator {{
    height: 1px;
    background: {t["border"]};
    margin: 4px 6px;
}}
/* Quick start and compact tray share the same controls and palette. */
QFrame#AppHeader, QFrame#QuickSection {{
    background: {t["bg_raised"]}; border: 1px solid {t["border"]}; border-radius: 13px;
}}
QFrame#AppHeader {{ border: none; border-radius: 0; border-bottom: 1px solid {t["border"]}; }}
QWidget#QuickStart, QFrame#ClearFrame, QScrollArea#ActivityScroll,
QScrollArea#ActivityScroll > QWidget, QWidget#ActivityBody, QFrame#HeroBanner {{
    background: transparent; border: none;
}}
QFrame#SourceBadge {{ background: {t["bg_soft"]}; border-radius: 7px; border: 1px solid {t["border"]}; }}
QFrame#UpdatePanel {{
    background: {t["bg_page"]}; border: 1px solid {t["border"]}; border-radius: 10px;
}}
QPushButton#UpdateAction {{
    background: {t["bg_raised"]}; color: {t["text"]}; border: 1px solid {t["border_2"]};
    min-height: 26px; padding: 0 5px; font-size: 12px; border-radius: 6px;
}}
QPushButton#UpdateAction[available="true"], QPushButton#UpdateAction:hover {{
    background: {t["accent_soft"]}; color: {t["accent"]}; border-color: {t["accent_border"]};
}}
QPushButton#UpdateAction:disabled {{ color: {t["text_2"]}; }}
QFrame#SourceBadge[active="true"] {{ background: {t["accent_soft"]}; border-color: {t["accent"]}; }}
QFrame#SourceBadge QLabel {{font-size: 12px; font-weight: 500;}}
QFrame#QuickDivider {{ background: {t["border"]}; border: none; }}
QLabel#CaptureTitle {{ font-size: 20px; font-weight: 650; }}
QLabel#QuickSectionTitle {{ font-size: 17px; font-weight: 600; }}
QLabel#ToolTitle {{ font-size: 15px; font-weight: 600; }}
QLabel#ToolTitle[compact="true"] {{ font-size: 14px; }}
QLabel#FolderName, QLabel#TrayTitle, QLabel#PathLabel {{ font-size: 13px; font-weight: 500; }}
QLabel#QuickHint, QLabel#ToolHint {{ color: {t["text_2"]}; font-size: 12px; }}
QLabel#Keycap, QLabel#KeyConflict {{
    padding: 1px 6px; font-size: 11.5px; font-weight: 500; border-radius: 5px;
    color: {t["text_2"]}; border: 1px solid {t["border"]}; background: {t["bg_soft"]};
}}
QLabel#KeyConflict {{
    color: {t["warn_text"]}; border-color: {t["warn_border"]}; background: {t["warn_soft"]};
}}
QPushButton#QuickRow, QPushButton#QuickIcon, QPushButton#QuickLink, QPushButton#TrayLink,
QPushButton#HistoryRow, QPushButton#FolderRow, QPushButton#TrayRow,
QPushButton#BrandButton, QPushButton#TrayShot, QPushButton#TrayRecord {{
    background: transparent; padding: 0; min-height: 0; border: 1px solid transparent;
    border-radius: 8px; color: {t["text_2"]};
}}
QPushButton#HistoryRow {{ min-height: 36px; }}
QPushButton#FolderRow {{ min-height: 30px; }}
QPushButton#TrayRow, QPushButton#TrayLink {{ min-height: 30px; }}
QPushButton#TrayShot, QPushButton#TrayRecord {{ min-height: 38px; }}
QPushButton#QuickIcon, QPushButton#QuickLink {{ min-height: 22px; }}
QPushButton#BrandButton {{ font-size: 19px; font-weight: 700; color: {t["text"]}; }}
QPushButton#QuickLink {{ padding: 0 6px; }}
QPushButton#QuickIcon[connected="true"] {{ background: {t["accent_soft"]}; border-color: {t["accent_border"]}; }}
QPushButton#TrayLink {{ text-align: left; color: {t["text"]}; }}
QPushButton#TrayShot {{ background: {t["accent_soft"]}; border-color: {t["accent_border"]}; }}
QPushButton#TrayRecord {{ background: {violet_bg}; border-color: {violet_edge}; }}
QFrame#MiniTray {{
    background: {t["bg_page"]}; border-radius: 13px; border: 1px solid {t["border"]};
}}
QFrame#TrayShortcuts {{
    background: {t["bg_raised"]}; border-radius: 10px; border: 1px solid {t["border"]};
}}
QLabel#TrayReady {{ background: {t["success"]}; border-radius: 3px; }}
QLabel#TraySection {{ font-size: 12px; color: {t["text_2"]}; font-weight: 600; }}
QLabel#TrayShortcutTitle {{ font-size: 13px; color: {t["text"]}; }}
QLabel#TrayFolderName {{ font-size: 12px; color: {t["text"]}; font-weight: 500; }}
QFrame#TrayShortcuts QLabel#Keycap {{
    color: {t["text"]}; background: {t["bg_page"]}; border: 1px solid {t["border_2"]}; font-size: 12px;
}}
QPushButton#TrayRow, QPushButton#TrayShot, QPushButton#TrayRecord {{
    color: {t["text"]}; font-weight: 600; font-size: 13px;
}}
QPushButton#TrayRow:hover {{ background: {t["bg_soft"]}; }}
QPushButton#TrayOpen {{
    padding: 0; min-height: 52px; background: {t["accent_soft"]}; border: 1px solid {t["accent_border"]}; border-radius: 10px;
}}
QPushButton#TrayOpen:hover, QPushButton#TrayOpen:focus {{ border-color: {t["accent"]}; }}
QLabel#TrayOpenTitle {{ font-size: 15px; font-weight: 650; }}
QPushButton#TrayLink QLabel#TrayTitle:disabled {{ color: {t["text_3"]}; }}
QPushButton#TrayQuit {{
    text-align: left; color: {t["err_text"]}; background: transparent; padding: 0 8px;
    min-height: 32px; border: 1px solid transparent; border-radius: 8px;
}}
QPushButton#TrayQuit:hover, QPushButton#TrayQuit:focus {{
    background: {t["danger_soft"]}; border-color: {t["danger_border"]};
}}
QPushButton#QuickRow:hover, QPushButton#QuickIcon:hover, QPushButton#QuickLink:hover,
QPushButton#HistoryRow:hover, QPushButton#FolderRow:hover, QPushButton#TrayRow:hover,
QPushButton#TrayLink:hover, QPushButton#BrandButton:hover {{
    background: {t["bg_soft"]}; color: {t["text"]}; border-color: {t["border"]};
}}
QPushButton#QuickRow:focus, QPushButton#QuickIcon:focus, QPushButton#QuickLink:focus,
QPushButton#HistoryRow:focus, QPushButton#FolderRow:focus, QPushButton#TrayRow:focus,
QPushButton#TrayShot:hover, QPushButton#TrayShot:focus, QPushButton#TrayLink:focus {{
    border-color: {t["accent"]};
}}
QPushButton#TrayRecord:hover, QPushButton#TrayRecord:focus {{ border-color: {violet}; }}
QPushButton#QuickButton, QPushButton#ShotQuick, QPushButton#RecordQuick {{
    font-size: 13px; font-weight: 500; padding: 0 3px; border-radius: 8px; min-height: 34px;
}}
QPushButton#ShotQuick, QPushButton#RecordQuick {{
    color: {t["on_accent"]}; background: {t["accent"]}; font-weight: 600; border: 1px solid transparent;
}}
QPushButton#RecordQuick {{ background: #693bad; color: #ffffff; }}
QPushButton#RecordQuick:hover, QPushButton#RecordQuick:focus {{ background: #7748bb; color: #ffffff; }}
QPushButton#RecordQuick:pressed {{ background: #532e91; }}
QPushButton#ShotQuick:hover, QPushButton#RecordQuick:hover, QPushButton#QuickButton:hover {{
    border-color: {t["text"]};
}}
QPushButton#TrayLink:disabled, QPushButton#QuickLink:disabled, QPushButton#QuickButton:disabled {{
    color: {t["text_3"]}; background: transparent; border-color: transparent;
}}
QFrame#AppHeader QPushButton#SmallButton {{
    min-height: 28px; padding: 0 10px; border-radius: 8px;
}}
QPushButton#EditorTool {{
    min-height: 32px; padding: 0 26px 0 5px; border-radius: 8px;
    font-size: 12px; font-weight: 500;
}}
QPushButton#EditorTool:checked {{
    background-color: {t["accent_soft"]}; color: {t["accent"]};
    border: 1px solid {t["accent_border"]};
}}
QLabel#EditorKey {{
    background-color: {t["input_bg"]}; color: {t["text_2"]};
    border: 1px solid {t["border_2"]}; border-radius: 4px;
    font-size: 11px; padding: 0;
}}
QPushButton#QuickRow[active="true"] {{
    background: {t["accent_soft"]}; border-color: {t["accent_border"]};
}}
QPushButton#QuickRow[active="true"]:focus {{ border-color: {t["accent"]}; }}
"""
    _QSS_CACHE[cache_key] = qss
    return qss


class TactileCard(QFrame):
    """Modern Linear/ShiftApp flat-matte card with subtle ambient elevation and whisper-thin glass top edge."""

    def __init__(self, interactive: bool = False, radius: float = 12.0, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._interactive = interactive
        self._radius = radius
        self._hovered = False
        self.setObjectName("TactileInteractiveCard" if interactive else "TactileCard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        if interactive:
            self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def enterEvent(self, event) -> None:  # noqa: N802
        if self._interactive:
            self._hovered = True
            self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._interactive:
            self._hovered = False
            self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event: QPaintEvent) -> None:
        t = get_theme()
        is_dark = bool(t["is_dark"])
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = float(self.width()), float(self.height())
        if w < 4 or h < 4:
            p.end()
            return

        # Leave 2px at bottom for whisper-soft architectural elevation shadow
        body = QRectF(0.5, 0.5, w - 1.0, h - 2.5)
        r = min(self._radius, body.height() * 0.45, body.width() * 0.45)

        # 1. Delicate modern ambient shadow (no heavy bevel, just quiet floating separation)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 48 if is_dark else 14))
        p.drawRoundedRect(body.translated(0.0, 1.8), r, r)
        p.setBrush(QColor(0, 0, 0, 56 if is_dark else 18))
        p.drawRoundedRect(body.translated(0.0, 0.9), r, r)

        # 2. Clean flat matte surface (Linear / ShiftApp / Raycast)
        fill_col = QColor(t["bg_soft"] if (self._hovered and self._interactive) else t["bg_raised"])
        p.setBrush(fill_col)
        p.drawRoundedRect(body, r, r)

        # 3. Whisper-thin top-edge inner catch-light (subtle architectural depth, zero 2010 gloss)
        if is_dark:
            clip = QPainterPath()
            clip.addRoundedRect(body, r, r)
            p.save()
            p.setClipPath(clip)
            inner = body.adjusted(0.8, 0.8, -0.8, -0.8)
            edge_grad = QLinearGradient(0.0, inner.top(), 0.0, inner.top() + 18.0)
            if self._hovered and self._interactive:
                acc = QColor(t["accent"])
                acc.setAlpha(55)
                edge_grad.setColorAt(0.0, acc)
            else:
                edge_grad.setColorAt(0.0, QColor(255, 255, 255, 18))
            edge_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setPen(QPen(QBrush(edge_grad), 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(inner, max(1.0, r - 0.8), max(1.0, r - 0.8))
            p.restore()

        # 4. Crisp hairline border
        border_col = QColor(t["accent_border"] if (self._hovered and self._interactive) else t["border"])
        p.setPen(QPen(border_col, 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(body, r, r)
        p.end()


def set_banner(label: QLabel, text: str, kind: str = "normal") -> None:
    name = {"success": "BannerSuccess", "warning": "BannerWarning", "error": "BannerError"}.get(
        kind, "BannerNormal"
    )
    if label.objectName() != name:
        label.setObjectName(name)
        label.style().unpolish(label)
        label.style().polish(label)
        # Polishing alone updates the background but leaves QLabel's old content margins.
        QApplication.sendEvent(label, QEvent(QEvent.Type.StyleChange))
    label.setText(text)


def make_card(parent: QWidget | None = None, interactive: bool = False) -> QFrame:
    return TactileCard(interactive=interactive, parent=parent)


def make_divider(parent: QWidget | None = None) -> QFrame:
    line = QFrame(parent)
    line.setObjectName("Divider")
    line.setFrameShape(QFrame.Shape.HLine)
    return line


class WhiteKitBrandMark(QWidget):
    """Crisp ShiftApp/WhiteWolf geometric brand badge drawn with QPainter."""

    def __init__(self, size: int = 26, theme_name: str = "dark", accent_name: str = "mint", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self._theme = get_theme(theme_name, accent_name)
        self.setFixedSize(size, size)

    def set_theme(self, theme_name: str, accent_name: str | None = None) -> None:
        self._theme = get_theme(theme_name, accent_name)
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        s = float(self._size)
        grad = QLinearGradient(0, 0, s, s)
        grad.setColorAt(0.0, QColor(self._theme["accent"]))
        grad.setColorAt(1.0, QColor(self._theme["accent_2"]))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(grad))
        p.drawRoundedRect(QRectF(0, 0, s, s), s * 0.27, s * 0.27)

        # Clean dual-chevron / Shift-inspired geometric mark
        pen = QPen(QColor(self._theme["on_accent"]), max(1.8, s * 0.095))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPolyline(
            [
                QPointF(s * 0.25, s * 0.34),
                QPointF(s * 0.48, s * 0.50),
                QPointF(s * 0.25, s * 0.66),
            ]
        )
        p.drawLine(QPointF(s * 0.54, s * 0.66), QPointF(s * 0.77, s * 0.66))
        p.end()


# Keep alias for backwards compatibility if referenced
LegatoBrandMark = WhiteKitBrandMark


class ToggleSwitch(QAbstractButton):
    """Sleek WhiteVPN / Fono / ShiftApp pill toggle switch drawn with QPainter."""

    def __init__(self, checked: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(40, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _event: QPaintEvent) -> None:
        t = get_theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        radius = rect.height() / 2.0

        if self.isChecked():
            track_col = QColor(t["accent"])
            border_col = QColor(t["accent"])
            knob_col = QColor(t["on_accent"])
            knob_x = self.width() - self.height() + 3.0
        else:
            track_col = QColor(t["bg_hover"])
            border_col = QColor(t["border_2"])
            knob_col = QColor(t["text_2"])
            knob_x = 3.0

        p.setOpacity(0.5 if not self.isEnabled() else 1.0)
        p.setPen(QPen(border_col, 1.0))
        p.setBrush(track_col)
        p.drawRoundedRect(rect, radius, radius)

        knob_d = self.height() - 6.0
        knob_rect = QRectF(knob_x, 3.0, knob_d, knob_d)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 35))
        p.drawEllipse(knob_rect.translated(0.0, 0.7))
        p.setBrush(knob_col)
        p.drawEllipse(knob_rect)
        p.end()


class SilkHeroBanner(QFrame):
    """Atmospheric ShiftApp / Fono inspired hero banner with flowing silk Bezier waves."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("HeroBanner")
        self._theme = get_theme()
        self.setMinimumHeight(144)

    def set_theme(self, theme_name: str, accent_name: str | None = None) -> None:
        self._theme = get_theme(theme_name, accent_name)
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        t = self._theme
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)

        clip = QPainterPath()
        clip.addRoundedRect(rect, 14.0, 14.0)
        p.setClipPath(clip)

        # Base atmospheric gradient
        bg_grad = QLinearGradient(0, 0, w, h)
        bg_grad.setColorAt(0.0, QColor(t["hero_bg_1"]))
        bg_grad.setColorAt(1.0, QColor(t["hero_bg_2"]))
        p.fillRect(rect, bg_grad)

        # Soft radial accent aurora on the right half
        glow_col = QColor(t["accent"])
        glow_col.setAlpha(42 if t["is_dark"] else 28)
        glow_end = QColor(t["accent"])
        glow_end.setAlpha(0)
        rad = QRadialGradient(QPointF(w * 0.76, h * 0.30), w * 0.42)
        rad.setColorAt(0.0, glow_col)
        rad.setColorAt(1.0, glow_end)
        p.fillRect(rect, rad)

        # Flowing silk mesh wave curves (ShiftApp aesthetic)
        c1 = QColor(t["accent"])
        c2 = QColor(t["accent_2"])
        lines = 16
        for i in range(lines):
            ratio = i / max(1, lines - 1)
            alpha = int((26 + ratio * 68) if t["is_dark"] else (20 + ratio * 52))
            line_grad = QLinearGradient(w * 0.18, 0, w, 0)
            s_col = QColor(c1)
            s_col.setAlpha(0)
            m_col = QColor(c1)
            m_col.setAlpha(alpha)
            e_col = QColor(c2)
            e_col.setAlpha(int(alpha * 1.15))
            line_grad.setColorAt(0.0, s_col)
            line_grad.setColorAt(0.45, m_col)
            line_grad.setColorAt(0.85, e_col)
            line_grad.setColorAt(1.0, s_col)

            path = QPainterPath()
            y0 = h * (0.35 - ratio * 0.19)
            cy1 = h * (0.03 + ratio * 0.35)
            cy2 = h * (0.69 - ratio * 0.39)
            y1 = h * (0.14 + ratio * 0.21)
            path.moveTo(w * 0.18, y0)
            path.cubicTo(w * 0.54, cy1, w * 0.74, cy2, w * 1.03, y1)

            p.setPen(QPen(QBrush(line_grad), 1.15))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)

        # Clean hairline border outline
        p.setClipping(False)
        p.setPen(QPen(QColor(t["border"]), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, 14.0, 14.0)
        p.end()


class FlowLayout(QLayout):
    """Responsive CSS flex-wrap layout for Qt: keeps items on one row when wide, wraps cleanly when narrow."""

    def __init__(
        self,
        parent: QWidget | None = None,
        h_spacing: int = 8,
        v_spacing: int = 8,
    ) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._h_space = h_spacing
        self._v_space = v_spacing
        self.setContentsMargins(0, 0, 0, 0)

    def __del__(self) -> None:
        while self._items:
            self.takeAt(0)

    def addItem(self, item: QLayoutItem) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self) -> Qt.Orientation:  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        # Preferred single-row width so FlowLayout doesn't collapse unnecessarily when space exists
        margins = self.contentsMargins()
        w = 0
        h = 0
        visible = 0
        for item in self._items:
            wd = item.widget()
            if wd is not None and wd.isHidden():
                continue
            sh = item.sizeHint()
            if visible > 0:
                w += self._h_space
            w += sh.width()
            h = max(h, sh.height())
            visible += 1
        return QSize(w + margins.left() + margins.right(), h + margins.top() + margins.bottom())

    def minimumSize(self) -> QSize:  # noqa: N802
        # Minimum width is only the widest single item (allows wrapping at any container width)
        margins = self.contentsMargins()
        max_w = 0
        max_h = 0
        for item in self._items:
            wd = item.widget()
            if wd is not None and wd.isHidden():
                continue
            ms = item.minimumSize()
            max_w = max(max_w, ms.width())
            max_h = max(max_h, ms.height())
        return QSize(max_w + margins.left() + margins.right(), max_h + margins.top() + margins.bottom())

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        margins = self.contentsMargins()
        eff = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x = eff.x()
        y = eff.y()
        line_items: list[tuple[QLayoutItem, QSize]] = []
        line_h = 0

        def flush_line(cur_y: int, lh: int, entries: list[tuple[QLayoutItem, QSize]]) -> None:
            if test_only or not entries:
                return
            cx = eff.x()
            for it, sz in entries:
                iy = cur_y + max(0, (lh - sz.height()) // 2)
                it.setGeometry(QRect(QPoint(cx, iy), sz))
                cx += sz.width() + self._h_space

        for item in self._items:
            wd = item.widget()
            if wd is not None and wd.isHidden():
                continue
            sz = item.sizeHint()
            if eff.width() > 0:
                sz = QSize(min(sz.width(), eff.width()), sz.height())
            next_x = x + sz.width()
            if line_items and eff.width() > 0 and next_x > eff.right() + 1:
                flush_line(y, line_h, line_items)
                y += line_h + self._v_space
                x = eff.x()
                line_items = []
                line_h = 0
            line_items.append((item, sz))
            x += sz.width() + self._h_space
            line_h = max(line_h, sz.height())

        flush_line(y, line_h, line_items)
        return (y + line_h) - rect.y() + margins.bottom()


class SegmentedControl(QFrame):
    """Segmented pill switcher (supports optional responsive wrapping via wrap=True)."""

    changed = Signal(str)

    def __init__(
        self,
        options: list[tuple[str, str]],
        parent: QWidget | None = None,
        wrap: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("WlSegmented")
        self._buttons: dict[str, QPushButton] = {}
        self._value: str = options[0][0] if options else ""

        if wrap:
            layout: QLayout = FlowLayout(self, h_spacing=2, v_spacing=3)
            layout.setContentsMargins(3, 3, 3, 3)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        else:
            layout = QHBoxLayout(self)
            layout.setContentsMargins(3, 3, 3, 3)
            layout.setSpacing(2)

        for key, label in options:
            btn = QPushButton(label)
            btn.setObjectName("WlSegmentedItem")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setProperty("active", key == self._value)
            btn.clicked.connect(lambda _checked=False, k=key: self.set_value(k, emit=True))
            layout.addWidget(btn)
            self._buttons[key] = btn

    def set_button_icon(self, key: str, name: str) -> None:
        from .icons import bind_icon
        btn = self._buttons[key]
        btn.setText("  " + btn.text().lstrip())
        bind_icon(btn, name, 18)

    def value(self) -> str:
        return self._value

    def set_value(self, key: str, emit: bool = False) -> None:
        if key not in self._buttons:
            return
        changed = key != self._value
        self._value = key
        for k, btn in self._buttons.items():
            active = k == key
            if btn.property("active") != active:
                btn.setProperty("active", active)
                btn.style().unpolish(btn)
                btn.style().polish(btn)
        if emit and changed:
            self.changed.emit(key)

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802
        super().setEnabled(enabled)
        for btn in self._buttons.values():
            btn.setEnabled(enabled)


class CollapsibleSection(QFrame):
    """Expandable/collapsible section card."""

    toggled = Signal(bool)

    def __init__(self, title: str, expanded: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("WlAccordion")
        self._title = title
        self._expanded = expanded

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 6, 10, 8)
        outer.setSpacing(8)

        self.toggle_btn = QPushButton()
        self.toggle_btn.setObjectName("ToggleButton")
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.clicked.connect(self.toggle)
        outer.addWidget(self.toggle_btn)

        self.content_widget = QWidget()
        self.content_widget.setStyleSheet("background-color: transparent;")
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setContentsMargins(4, 2, 4, 4)
        self.content_layout.setSpacing(8)
        outer.addWidget(self.content_widget)

        self.set_expanded(expanded)

    def toggle(self) -> None:
        self.set_expanded(not self._expanded)

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = expanded
        from .icons import bind_icon
        bind_icon(self.toggle_btn, "minus" if expanded else "plus", 16)
        self.toggle_btn.setText(self._title)
        self.content_widget.setVisible(expanded)
        self.toggled.emit(expanded)

    def is_expanded(self) -> bool:
        return self._expanded


class TechnicalLogSection(QWidget):
    """Expandable monospace technical log panel."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._expanded = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)

        from .icons import bind_icon
        self.toggle_btn = QPushButton("Показать технический лог")
        bind_icon(self.toggle_btn, "plus", 16)
        self.toggle_btn.setObjectName("ToggleButton")
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.clicked.connect(self.toggle)
        header.addWidget(self.toggle_btn)

        header.addStretch()

        self.copy_btn = QPushButton("Копировать")
        self.copy_btn.setObjectName("SmallButton")
        self.copy_btn.clicked.connect(self._copy_log)
        self.copy_btn.setVisible(False)
        header.addWidget(self.copy_btn)

        self.clear_btn = QPushButton("Очистить")
        self.clear_btn.setObjectName("SmallButton")
        self.clear_btn.clicked.connect(self.clear)
        self.clear_btn.setVisible(False)
        header.addWidget(self.clear_btn)

        layout.addLayout(header)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("TechLog")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(1500)
        self.log_view.setFixedHeight(124)
        self.log_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.log_view.setVisible(False)
        layout.addWidget(self.log_view)

    def toggle(self) -> None:
        self.set_expanded(not self._expanded)

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = expanded
        from .icons import bind_icon
        bind_icon(self.toggle_btn, "minus" if expanded else "plus", 16)
        self.toggle_btn.setText("Скрыть технический лог" if expanded else "Показать технический лог")
        self.log_view.setVisible(expanded)
        self.copy_btn.setVisible(expanded)
        self.clear_btn.setVisible(expanded)

    def append_line(self, text: str) -> None:
        self.log_view.appendPlainText(text)
        sb = self.log_view.verticalScrollBar()
        sb.setValue(sb.maximum())

    def clear(self) -> None:
        self.log_view.clear()

    def _copy_log(self) -> None:
        QApplication.clipboard().setText(self.log_view.toPlainText())
