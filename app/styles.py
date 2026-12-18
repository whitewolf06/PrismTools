"""Legato UI design system tokens, QSS generator, font loader, and shared Qt widgets."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFontDatabase,
    QImage,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .config import get_assets_dir

# Exact tokens ported from Legato UI (packages/ui-kit/themes/legato.css & legato-dark.css)
LEGATO_THEMES: dict[str, dict[str, Any]] = {
    "legato": {
        "name": "legato",
        "label": "Legato",
        "is_dark": False,
        "bg": "#ffffff",
        "bg_page": "#f7f7f8",
        "bg_raised": "#ffffff",
        "bg_soft": "#f0efff",
        "bg_hover": "#d4d3ed",
        "disabled_bg": "#f1f1f3",
        "border": "#dce0e4",
        "border_2": "#79838d",
        "text": "#201e33",
        "text_2": "#4e5765",
        "text_3": "#5d626c",
        "accent": "#343289",
        "accent_hover": "#2b2970",
        "accent_active": "#211f61",
        "accent_soft": "#f0efff",
        "accent_soft_hover": "#d8d6f0",
        "accent_border": "#b0afd7",
        "accent_border_hover": "#343289",
        "on_accent": "#ffffff",
        "accent_disabled_bg": "#b0afd7",
        "accent_disabled_text": "#ffffff",
        "accent_warm": "#941747",
        "accent_warm_soft": "#faedf2",
        "success": "#2e9e68",
        "success_soft": "#eaf6f0",
        "success_soft_hover": "#d8efe3",
        "success_border": "#cdeadb",
        "ok_text": "#216044",
        "warn": "#99500d",
        "warn_soft": "#fff2df",
        "warn_border": "#e3b279",
        "warn_text": "#884506",
        "danger": "#b32149",
        "danger_hover": "#93193e",
        "danger_soft": "#fcecf2",
        "danger_soft_hover": "#f7dce6",
        "danger_border": "#dca3b6",
        "err_text": "#9e1d46",
        "info_soft": "#eaf2ff",
        "info_text": "#2160bd",
        "log_bg": "#181726",
        "log_border": "#2c2b3d",
        "log_text": "#ebe9ef",
        "wave_bg": "#ffffff",
        "wave_outer": "#f7f7f8",
        "wave_sel_fill": (52, 50, 137, 24),
        "wave_dim_fill": (32, 30, 51, 14),
        "wave_active": "#343289",
        "wave_muted": "#b9bdc6",
        "wave_playhead": "#201e33",
        "wave_start": "#2e9e68",
        "wave_end": "#b32149",
        "chevron_color": "#4e5765",
    },
    "legato-dark": {
        "name": "legato-dark",
        "label": "Legato Dark",
        "is_dark": True,
        "bg": "#14141c",
        "bg_page": "#14141c",
        "bg_raised": "#1c1c26",
        "bg_soft": "#22222e",
        "bg_hover": "#2b2b38",
        "disabled_bg": "#22222e",
        "border": "#3e3d4c",
        "border_2": "#7c798d",
        "text": "#ebe9ef",
        "text_2": "#bfbdca",
        "text_3": "#a5a2b3",
        "accent": "#b9b4ff",
        "accent_hover": "#cfcaff",
        "accent_active": "#a29ce9",
        "accent_soft": "#26243e",
        "accent_soft_hover": "#312d4c",
        "accent_border": "#736d9d",
        "accent_border_hover": "#aaa3e6",
        "on_accent": "#211e40",
        "accent_disabled_bg": "#3c395c",
        "accent_disabled_text": "#7c798d",
        "accent_warm": "#f09bb7",
        "accent_warm_soft": "#35212d",
        "success": "#8bd3af",
        "success_soft": "#1a2b25",
        "success_soft_hover": "#233a32",
        "success_border": "#4b7963",
        "ok_text": "#a2e4be",
        "warn": "#f39b50",
        "warn_soft": "#35261d",
        "warn_border": "#996940",
        "warn_text": "#ffc283",
        "danger": "#f7819e",
        "danger_hover": "#ffa1ba",
        "danger_soft": "#341d2b",
        "danger_soft_hover": "#462535",
        "danger_border": "#97556c",
        "err_text": "#ff9fbb",
        "info_soft": "#212e47",
        "info_text": "#82b4ff",
        "log_bg": "#0e0e14",
        "log_border": "#2b2b38",
        "log_text": "#ebe9ef",
        "wave_bg": "#14141c",
        "wave_outer": "#1c1c26",
        "wave_sel_fill": (185, 180, 255, 28),
        "wave_dim_fill": (10, 9, 18, 95),
        "wave_active": "#b9b4ff",
        "wave_muted": "#4b4a5e",
        "wave_playhead": "#ebe9ef",
        "wave_start": "#8bd3af",
        "wave_end": "#f7819e",
        "chevron_color": "#a5a2b3",
    },
}

_LOADED_FONT_FAMILY: str = ""


def get_theme(theme_name: str) -> dict[str, Any]:
    return LEGATO_THEMES.get(theme_name, LEGATO_THEMES["legato"])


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
    """Generate and cache a crisp theme-matched dropdown chevron PNG."""
    t = get_theme(theme_name)
    out = get_assets_dir() / f"chevron_down_{theme_name}.png"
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


def _ensure_check_icon(theme_name: str) -> Path:
    """Generate and cache a crisp Legato checkmark PNG for checked QCheckBox."""
    t = get_theme(theme_name)
    out = get_assets_dir() / f"check_{theme_name}.png"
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
    """Set Windows 10/11 immersive dark/light titlebar to match Legato / Legato Dark."""
    if sys.platform != "win32":
        return
    try:
        hwnd = int(window.winId())
        value = ctypes.c_int(1 if is_dark else 0)
        dwmapi = ctypes.windll.dwmapi
        # Attribute 20 (Windows 10 20H1+ / Windows 11), fallback 19 (older Windows 10)
        res = dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
        if res != 0:
            dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


def get_app_stylesheet(theme_name: str = "legato") -> str:
    """Build complete Legato UI QSS stylesheet for 'legato' or 'legato-dark'."""
    t = get_theme(theme_name)
    font = load_legato_fonts()
    chevron_url = _ensure_chevron_icon(theme_name).as_posix()
    check_url = _ensure_check_icon(theme_name).as_posix()

    return f"""
QMainWindow, QWidget {{
    background-color: {t["bg_page"]};
    color: {t["text"]};
    font-family: "{font}", "Segoe UI", Arial, sans-serif;
    font-size: 13.5px;
}}

QScrollArea, QScrollArea > QWidget > QWidget {{
    background-color: {t["bg_page"]};
}}

/* ---------- App Header ---------- */
QFrame#AppHeader {{
    background-color: {t["bg_raised"]};
    border-bottom: 1px solid {t["border"]};
}}

QLabel#AppTitle {{
    font-size: 17px;
    font-weight: 700;
    color: {t["text"]};
    background-color: transparent;
}}

QLabel#ThemeBadge {{
    font-size: 11.5px;
    font-weight: 500;
    color: {t["accent"]};
    background-color: {t["accent_soft"]};
    border: 1px solid {t["accent_border"]};
    border-radius: 6px;
    padding: 2px 8px;
}}

/* ---------- Legato WlTabs (minimalist underline tabs) ---------- */
QTabWidget {{
    background-color: {t["bg_raised"]};
}}

QTabWidget::pane {{
    border: none;
    border-top: 1px solid {t["border"]};
    background-color: {t["bg_page"]};
    top: -1px;
}}

QTabWidget::tab-bar {{
    left: 16px;
}}

QTabBar {{
    background-color: {t["bg_raised"]};
}}

QTabBar::tab {{
    background-color: transparent;
    color: {t["text_2"]};
    border: none;
    border-bottom: 2px solid transparent;
    padding: 9px 14px;
    margin-right: 4px;
    font-size: 13.5px;
    font-weight: 500;
}}

QTabBar::tab:hover:!selected {{
    color: {t["text"]};
}}

QTabBar::tab:selected {{
    color: {t["accent"]};
    border-bottom: 2px solid {t["accent"]};
    font-weight: 600;
}}

/* ---------- Legato WlSegmented ---------- */
QFrame#WlSegmented {{
    background-color: {t["bg_soft"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
}}

QPushButton#WlSegmentedItem {{
    background-color: transparent;
    color: {t["text_2"]};
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 4px 12px;
    font-size: 13px;
    font-weight: 500;
    min-height: 22px;
}}

QPushButton#WlSegmentedItem:hover {{
    color: {t["text"]};
}}

QPushButton#WlSegmentedItem[active="true"] {{
    background-color: {t["bg_raised"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    font-weight: 600;
}}

QPushButton#WlSegmentedItem:disabled {{
    color: {t["text_3"]};
}}

/* ---------- Legato WlCard & WlFileUpload ---------- */
QFrame#Card {{
    background-color: {t["bg_raised"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
}}

QFrame#WlAccordion {{
    background-color: {t["bg_raised"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
}}

QFrame#DropZone {{
    background-color: {t["bg_raised"]};
    border: 1.5px dashed {t["border_2"]};
    border-radius: 10px;
}}

QFrame#DropZone:hover {{
    border-color: {t["accent_border_hover"]};
    background-color: {t["bg_soft"]};
}}

QFrame#DropZone[dragActive="true"] {{
    background-color: {t["accent_soft"]};
    border: 1.5px dashed {t["accent"]};
}}

/* ---------- Typography Roles ---------- */
QLabel#SectionTitle {{
    font-size: 13px;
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
    font-weight: 600;
    background-color: transparent;
}}

/* ---------- Legato WlAlert ---------- */
QLabel#BannerNormal {{
    color: {t["text_2"]};
    background-color: transparent;
    font-size: 13px;
}}

QLabel#BannerSuccess {{
    color: {t["ok_text"]};
    background-color: {t["success_soft"]};
    border: 1px solid {t["success_border"]};
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 13px;
    font-weight: 500;
}}

QLabel#BannerError {{
    color: {t["err_text"]};
    background-color: {t["danger_soft"]};
    border: 1px solid {t["danger_border"]};
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 13px;
    font-weight: 500;
}}

QLabel#BannerWarning {{
    color: {t["warn_text"]};
    background-color: {t["warn_soft"]};
    border: 1px solid {t["warn_border"]};
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 13px;
    font-weight: 500;
}}

/* ---------- Legato WlInput & WlSelect ---------- */
QLineEdit, QComboBox {{
    background-color: {t["bg"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
    padding: 6px 12px;
    min-height: 22px;
    font-size: 13.5px;
    selection-background-color: {t["accent_soft"]};
    selection-color: {t["accent"]};
}}

QLineEdit:hover, QComboBox:hover {{
    border-color: {t["border_2"]};
}}

QLineEdit:focus, QComboBox:focus {{
    border: 1.5px solid {t["accent"]};
}}

QLineEdit:disabled, QComboBox:disabled {{
    background-color: {t["disabled_bg"]};
    color: {t["text_3"]};
    border-color: {t["border"]};
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 28px;
    border: none;
    border-top-right-radius: 8px;
    border-bottom-right-radius: 8px;
    background-color: transparent;
}}

QComboBox::down-arrow {{
    image: url("{chevron_url}");
    width: 12px;
    height: 12px;
}}

QComboBox QAbstractItemView {{
    background-color: {t["bg_raised"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
    padding: 4px;
    selection-background-color: {t["accent_soft"]};
    selection-color: {t["accent"]};
    outline: 0;
}}

/* ---------- Legato WlRadio ---------- */
QRadioButton {{
    spacing: 9px;
    background-color: transparent;
    color: {t["text"]};
    font-size: 13.5px;
    font-weight: 400;
}}

QRadioButton::indicator {{
    width: 14px;
    height: 14px;
    border-radius: 9px;
    border: 1.5px solid {t["border_2"]};
    background-color: {t["bg"]};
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

/* ---------- Legato WlCheckbox ---------- */
QCheckBox {{
    spacing: 9px;
    background-color: transparent;
    color: {t["text"]};
    font-size: 13.5px;
    font-weight: 400;
}}

QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 5px;
    border: 1.5px solid {t["border_2"]};
    background-color: {t["bg"]};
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

/* ---------- Legato WlButton ---------- */
QPushButton {{
    background-color: {t["bg"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
    padding: 7px 14px;
    font-size: 13.5px;
    font-weight: 500;
    min-height: 22px;
}}

QPushButton:hover {{
    background-color: {t["bg_soft"]};
    border-color: {t["border_2"]};
}}

QPushButton:pressed {{
    background-color: {t["bg_hover"]};
}}

QPushButton:disabled {{
    background-color: {t["disabled_bg"]};
    color: {t["text_3"]};
    border-color: {t["border"]};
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
    border-color: {t["accent_hover"]};
    color: {t["on_accent"]};
}}

QPushButton#PrimaryButton:pressed {{
    background-color: {t["accent_active"]};
    border-color: {t["accent_active"]};
    color: {t["on_accent"]};
}}

QPushButton#PrimaryButton:disabled {{
    background-color: {t["accent_disabled_bg"]};
    border-color: {t["accent_disabled_bg"]};
    color: {t["accent_disabled_text"]};
}}

QPushButton#SoftButton {{
    background-color: {t["accent_soft"]};
    color: {t["accent"]};
    border: 1px solid {t["accent_border"]};
    font-weight: 500;
}}

QPushButton#SoftButton:hover {{
    background-color: {t["accent_soft_hover"]};
    border-color: {t["accent_border_hover"]};
}}

QPushButton#SoftButton:disabled {{
    background-color: {t["disabled_bg"]};
    color: {t["text_3"]};
    border-color: {t["border"]};
}}

QPushButton#SuccessButton {{
    background-color: {t["success_soft"]};
    color: {t["ok_text"]};
    border: 1px solid {t["success_border"]};
    font-weight: 600;
}}

QPushButton#SuccessButton:hover {{
    background-color: {t["success_soft_hover"]};
    border-color: {t["success"]};
}}

QPushButton#SuccessButton:disabled {{
    background-color: {t["disabled_bg"]};
    color: {t["text_3"]};
    border-color: {t["border"]};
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
    border-color: {t["danger"]};
}}

QPushButton#DangerButton:disabled {{
    background-color: {t["disabled_bg"]};
    color: {t["text_3"]};
    border-color: {t["border"]};
}}

QPushButton#ToggleButton {{
    background-color: transparent;
    border: none;
    border-radius: 6px;
    color: {t["text"]};
    font-size: 13.5px;
    font-weight: 500;
    text-align: left;
    padding: 5px 6px;
}}

QPushButton#ToggleButton:hover {{
    background-color: {t["bg_soft"]};
    color: {t["accent"]};
}}

QPushButton#SmallButton {{
    padding: 4px 10px;
    font-size: 12.5px;
    border-radius: 6px;
    min-height: 18px;
}}

QPushButton#SoftSmallButton {{
    background-color: {t["accent_soft"]};
    color: {t["accent"]};
    border: 1px solid {t["accent_border"]};
    font-weight: 600;
    padding: 4px 10px;
    font-size: 12.5px;
    border-radius: 6px;
    min-height: 18px;
}}

QPushButton#SoftSmallButton:hover {{
    background-color: {t["accent_soft_hover"]};
    border-color: {t["accent_border_hover"]};
}}

/* ---------- Legato WlProgress (sleek 6px bar) ---------- */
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

/* ---------- Legato WlTable ---------- */
QTableWidget {{
    background-color: {t["bg_raised"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
    gridline-color: {t["bg_soft"]};
    selection-background-color: {t["accent_soft"]};
    selection-color: {t["text"]};
    outline: 0;
}}

QTableWidget::item {{
    padding: 4px 8px;
}}

QHeaderView::section {{
    background-color: {t["bg_raised"]};
    color: {t["text_2"]};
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

/* ---------- Tech Log (monospace) ---------- */
QPlainTextEdit#TechLog {{
    background-color: {t["log_bg"]};
    color: {t["log_text"]};
    border: 1px solid {t["log_border"]};
    border-radius: 8px;
    font-family: "Cascadia Mono", "Consolas", "Courier New", monospace;
    font-size: 12px;
    padding: 8px;
}}

/* ---------- Scrollbars ---------- */
QScrollBar:vertical {{
    border: none;
    background: transparent;
    width: 8px;
    margin: 2px 0;
}}

QScrollBar::handle:vertical {{
    background: {t["border"]};
    min-height: 28px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical:hover {{
    background: {t["border_2"]};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

/* ---------- Legato WlSlider ---------- */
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
    background: {t["bg"]};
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

/* ---------- MessageBox & Tray Menu ---------- */
QMessageBox {{
    background-color: {t["bg_raised"]};
}}

QMenu {{
    background-color: {t["bg_raised"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
    padding: 4px;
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
"""


def make_card(parent: QWidget | None = None) -> QFrame:
    """Create a Legato WlCard surface container."""
    card = QFrame(parent)
    card.setObjectName("Card")
    return card


def make_divider(parent: QWidget | None = None) -> QFrame:
    """Create a crisp 1px Legato divider line."""
    line = QFrame(parent)
    line.setObjectName("Divider")
    line.setFrameShape(QFrame.Shape.HLine)
    return line


class LegatoBrandMark(QWidget):
    """Crisp Legato UI square mark drawn directly with QPainter (matches legato-favicon.svg)."""

    def __init__(self, size: int = 28, theme_name: str = "legato", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self._theme = get_theme(theme_name)
        self.setFixedSize(size, size)

    def set_theme(self, theme_name: str) -> None:
        self._theme = get_theme(theme_name)
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        s = float(self._size)
        scale = s / 32.0

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self._theme["accent"]))
        p.drawRoundedRect(QRectF(0, 0, s, s), 7.25 * scale, 7.25 * scale)

        # Draw stylized Legato wave/slur calligraphy path scaled to 32x32 viewBox
        p.save()
        p.scale(scale, scale)
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.OddEvenFill)
        path.moveTo(4.2, 22.7)
        path.cubicTo(5.6, 21.2, 7.6, 20.8, 9.8, 21.3)
        path.cubicTo(11.2, 19.4, 12.1, 17.1, 13.4, 14.1)
        path.cubicTo(15.7, 8.6, 18.1, 4.6, 21.4, 4.4)
        path.cubicTo(24.0, 4.2, 24.8, 6.0, 24.3, 8.1)
        path.cubicTo(23.5, 11.4, 19.9, 14.4, 15.7, 15.9)
        path.cubicTo(14.6, 18.3, 13.4, 20.5, 11.9, 22.2)
        path.cubicTo(13.9, 22.7, 15.8, 23.5, 17.5, 23.9)
        path.cubicTo(21.3, 24.9, 24.0, 24.1, 26.6, 21.3)
        path.cubicTo(27.1, 20.8, 27.9, 21.3, 27.5, 22.1)
        path.cubicTo(25.4, 25.9, 21.4, 27.7, 16.9, 26.6)
        path.cubicTo(14.2, 26.0, 11.9, 24.8, 9.9, 24.2)
        path.cubicTo(8.3, 25.6, 6.5, 26.4, 4.8, 26.1)
        path.cubicTo(3.0, 25.8, 2.8, 24.0, 4.2, 22.7)
        path.closeSubpath()

        path.moveTo(16.8, 13.4)
        path.cubicTo(19.8, 11.9, 21.8, 10.0, 22.4, 7.8)
        path.cubicTo(22.7, 6.6, 22.3, 6.0, 21.4, 6.3)
        path.cubicTo(19.7, 6.8, 18.2, 9.8, 16.8, 13.4)
        path.closeSubpath()

        path.moveTo(5.4, 24.4)
        path.cubicTo(6.4, 24.6, 7.5, 24.0, 8.5, 23.2)
        path.cubicTo(7.3, 22.9, 6.1, 23.1, 5.4, 23.7)
        path.cubicTo(5.0, 24.1, 5.0, 24.3, 5.4, 24.4)
        path.closeSubpath()

        p.setBrush(QColor(self._theme["on_accent"]))
        p.drawPath(path)
        p.restore()
        p.end()


class SegmentedControl(QFrame):
    """Legato WlSegmented pill switcher."""

    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("WlSegmented")
        self._buttons: dict[str, QPushButton] = {}
        self._value: str = options[0][0] if options else ""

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
    """Legato WlAccordion expandable section."""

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
        arrow = "▾" if expanded else "▸"
        self.toggle_btn.setText(f"{arrow}  {self._title}")
        self.content_widget.setVisible(expanded)
        self.toggled.emit(expanded)

    def is_expanded(self) -> bool:
        return self._expanded


class TechnicalLogSection(QWidget):
    """Expandable monospace technical log panel with Copy and Clear buttons."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._expanded = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)

        self.toggle_btn = QPushButton("▸  Показать технический лог")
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
        self.log_view.setFixedHeight(126)
        self.log_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.log_view.setVisible(False)
        layout.addWidget(self.log_view)

    def toggle(self) -> None:
        self.set_expanded(not self._expanded)

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = expanded
        if expanded:
            self.toggle_btn.setText("▾  Скрыть технический лог")
        else:
            self.toggle_btn.setText("▸  Показать технический лог")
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
