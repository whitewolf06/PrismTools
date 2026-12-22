"""PrismTools pen illustrations and two-tone command glyphs for Qt widgets."""

from __future__ import annotations

import json
import weakref
from functools import lru_cache
from typing import Optional

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QAction, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QAbstractButton, QLabel, QWidget

from .config import get_assets_dir
from .styles import get_theme

_ACTIVE_THEME = "dark"
_ACTIVE_ACCENT = "mint"
_PIXMAP_CACHE: dict[tuple, QPixmap] = {}
_ICON_CACHE: dict[tuple, QIcon] = {}
_LABEL_REGISTRY: weakref.WeakSet = weakref.WeakSet()
_BOUND_ICONS: list[tuple[weakref.ref, str, int, str]] = []
_ICONS = get_assets_dir() / "icons"
_ILLUSTRATIONS = frozenset(p.stem for p in _ICONS.glob("*.png"))
_HUES = {
    "dark": ("#5DE5BC", "#53C5FF", "#FDD882", "#BD95FF"),
    "light": ("#007F68", "#046AB0", "#A76600", "#7039C4"),
}
_ON_ACCENT = {
    "youtube": "download", "video": "compress", "record": "record_area",
    "pipette": "pick", "images": "convert", "shots": "area", "folder": "open_folder",
    "mp3": "media_audio", "trim": "cut",
}


# The lightweight installer includes only the brand PNG, without QtSvg or actions.json.
@lru_cache(maxsize=1)
def _action_paths() -> dict:
    # Each glyph has an accent index and two SVG paths. A leading ! denotes a filled path.
    return json.loads((_ICONS / "actions.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=64)
def _illustration(name: str) -> QImage:
    src = QImage(str(_ICONS / f"{name}.png"))
    return src.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)


@lru_cache(maxsize=1)
def _folder_art():
    from PySide6.QtSvg import QSvgRenderer

    return QSvgRenderer(str(_ICONS / "folders.svg"))


@lru_cache(maxsize=2)
def _editor_art(dark: bool):
    from PySide6.QtSvg import QSvgRenderer

    svg = (_ICONS / "editor.svg").read_bytes()
    if not dark:
        for color, ink in ((b"#D8E5F5", b"#2A405E"), (b"#95D8FF", b"#096AB3"),
                           (b"#94FFDD", b"#008261"), (b"#23D9A1", b"#009C71"),
                           (b"#47BBFF", b"#0876C7"), (b"#BB91FF", b"#8553D4")):
            svg = svg.replace(color, ink)
    return QSvgRenderer(QByteArray(svg))


def _render_icon_pixmap(name: str, size: int, theme_name: str, accent_name: str, variant: str) -> QPixmap:
    t = get_theme(theme_name, accent_name)
    if name.startswith("editor_"):
        art = _editor_art(t["is_dark"])
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        with QPainter(pm) as painter:
            painter.scale(size / 24, size / 24)
            art.render(painter, name, art.boundsOnElement(name))
        return pm
    if name.startswith("folder_") and _folder_art().elementExists(name):
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        with QPainter(pm) as painter:
            _folder_art().render(painter, name)
        return pm
    if variant == "on_accent":
        name = _ON_ACCENT.get(name, name)
    elif variant == "action":
        name = {"folder": "open_folder", "pipette": "pick"}.get(name, name)
    elif name in _ILLUSTRATIONS and variant not in ("ink", "white"):
        source = _illustration(name)
        if not source.isNull():
            return QPixmap.fromImage(source.scaled(
                size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            ))

    from PySide6.QtSvg import QSvgRenderer

    actions = _action_paths()
    hue, body, detail = actions.get(name, actions["open_app"])
    base = "#D1DDEA" if t["is_dark"] else "#314362"
    accent = _HUES[theme_name][hue]
    if variant == "danger":
        base = accent = t["err_text"]
    if variant in ("on_accent", "white", "ink"):
        base = accent = {"white": "#FFFFFF", "ink": "#211238"}.get(variant, t["on_accent"])

    def path(data: str, color: str) -> str:
        if not data:
            return ""
        if data.startswith("!"):
            return f'<path fill="{color}" d="{data[1:]}"/>'
        return f'<path stroke="{color}" d="{data}"/>'

    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           'stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round">'
           + path(body, base) + path(detail, accent) + '</svg>')
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    return pm


def get_pixmap(
    name: str,
    size: int = 24,
    theme_name: Optional[str] = None,
    accent_name: Optional[str] = None,
    variant: str = "tile",
) -> QPixmap:
    """Return a crisp cached QPixmap for any PrismTools icon."""
    tn = theme_name or _ACTIVE_THEME
    an = accent_name or _ACTIVE_ACCENT
    t = get_theme(tn, an)
    key = (name, size, t["name"], t["accent_name"], variant)
    cached = _PIXMAP_CACHE.get(key)
    if cached is not None:
        return cached
    pm = _render_icon_pixmap(name, size, t["name"], t["accent_name"], variant=variant)
    _PIXMAP_CACHE[key] = pm
    return pm


def get_icon(
    name: str,
    size: int = 20,
    theme_name: Optional[str] = None,
    accent_name: Optional[str] = None,
    variant: str = "tile",
) -> QIcon:
    """Return a sharp multi-resolution QIcon for buttons, sidebar items, and menus."""
    tn = theme_name or _ACTIVE_THEME
    an = accent_name or _ACTIVE_ACCENT
    t = get_theme(tn, an)
    key = (name, size, t["name"], t["accent_name"], variant)
    cached = _ICON_CACHE.get(key)
    if cached is not None:
        return cached
    icon = QIcon()
    for sz in {size, max(16, size), size * 2}:
        icon.addPixmap(get_pixmap(name, sz, t["name"], t["accent_name"], variant=variant))
    _ICON_CACHE[key] = icon
    return icon


def bind_icon(
    target: QAbstractButton | QAction,
    name: str,
    size: int = 22,
    variant: str = "tile",
) -> None:
    """Set a theme-aware icon on a button or QAction and auto-refresh on theme switches."""
    target.setIcon(get_icon(name, size, variant=variant))
    if isinstance(target, QAbstractButton):
        target.setIconSize(QSize(size, size))
    ref = weakref.ref(target)
    _BOUND_ICONS[:] = [entry for entry in _BOUND_ICONS if entry[0]() is not None and entry[0]() is not target]
    _BOUND_ICONS.append((ref, name, size, variant))


def set_icon_theme(theme_name: str, accent_name: str) -> None:
    """Update the active icon theme/accent and refresh every live icon label, button, and action."""
    global _ACTIVE_THEME, _ACTIVE_ACCENT
    t = get_theme(theme_name, accent_name)
    _ACTIVE_THEME = t["name"]
    _ACTIVE_ACCENT = t["accent_name"]

    for lbl in list(_LABEL_REGISTRY):
        try:
            lbl.refresh(_ACTIVE_THEME, _ACTIVE_ACCENT)
        except RuntimeError:
            pass

    alive: list[tuple[weakref.ref, str, int, str]] = []
    for ref, name, size, variant in _BOUND_ICONS:
        obj = ref()
        if obj is None:
            continue
        try:
            obj.setIcon(get_icon(name, size, _ACTIVE_THEME, _ACTIVE_ACCENT, variant=variant))
            alive.append((ref, name, size, variant))
        except RuntimeError:
            pass
    _BOUND_ICONS[:] = alive


class SkeuoIconLabel(QLabel):
    """Fixed-size pen illustration or glyph for headers, cards, and tray rows."""

    def __init__(
        self,
        icon_name: str,
        size: int = 24,
        theme_name: Optional[str] = None,
        accent_name: Optional[str] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._size = size
        self.setFixedSize(size, size)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet("background: transparent; border: none;")
        _LABEL_REGISTRY.add(self)
        self.refresh(theme_name, accent_name)

    def set_icon(
        self,
        icon_name: str,
        theme_name: Optional[str] = None,
        accent_name: Optional[str] = None,
    ) -> None:
        self._icon_name = icon_name
        self.refresh(theme_name, accent_name)

    def refresh(
        self,
        theme_name: Optional[str] = None,
        accent_name: Optional[str] = None,
    ) -> None:
        pm = QPixmap(get_pixmap(self._icon_name, self._size * 2, theme_name, accent_name))
        pm.setDevicePixelRatio(2)
        self.setPixmap(pm)
