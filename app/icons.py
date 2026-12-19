"""Unified tactile skeuomorphic icon library for WhiteKit (squircle PNG assets + supersampled vector mini-icons)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QLabel, QWidget

from .config import get_assets_dir
from .styles import get_theme

# Pre-baked tactile 3D skeuomorphic squircle PNG icons in assets/icons/
ASSET_ICONS = {
    "brand",
    "overview",
    "shots",
    "record",
    "video",
    "images",
    "youtube",
    "mp3",
    "trim",
    "dev",
    "pipette",
    "settings",
    "folder",
    "tray",
}

_ASSET_PIXMAP_CACHE: dict[tuple[str, int], QPixmap] = {}
_ASSET_ICON_CACHE: dict[str, QIcon] = {}
_VECTOR_PIXMAP_CACHE: dict[tuple[str, int, str, str], QPixmap] = {}


def _icons_dir() -> Path:
    return get_assets_dir() / "icons"


def _draw_tactile_tile_bg(p: QPainter, rect: QRectF, accent_1: str, accent_2: str, dark_base: bool = True) -> None:
    """Draw a miniature dark beveled skeuomorphic squircle tile matching the generated 3D icon pack."""
    rad = rect.width() * 0.24
    base = QLinearGradient(rect.topLeft(), rect.bottomRight())
    if dark_base:
        base.setColorAt(0.0, QColor("#253142"))
        base.setColorAt(0.55, QColor("#141b26"))
        base.setColorAt(1.0, QColor("#0b1018"))
    else:
        base.setColorAt(0.0, QColor(accent_1))
        base.setColorAt(1.0, QColor(accent_2))

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(base))
    p.drawRoundedRect(rect, rad, rad)

    # Subtle colored ambient glow inside tile
    glow = QRadialGradient(rect.center(), rect.width() * 0.55)
    g1 = QColor(accent_1)
    g1.setAlpha(68 if dark_base else 36)
    g2 = QColor(accent_2)
    g2.setAlpha(0)
    glow.setColorAt(0.0, g1)
    glow.setColorAt(1.0, g2)
    p.setBrush(QBrush(glow))
    p.drawRoundedRect(rect, rad, rad)

    # Glossy top highlight sheen
    sheen = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.top() + rect.height() * 0.45))
    sheen.setColorAt(0.0, QColor(255, 255, 255, 44))
    sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.setBrush(QBrush(sheen))
    p.drawRoundedRect(rect, rad, rad)

    # Metallic bevel rim
    rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
    rim.setColorAt(0.0, QColor(255, 255, 255, 105))
    rim.setColorAt(0.5, QColor(148, 163, 184, 42))
    rim.setColorAt(1.0, QColor(0, 0, 0, 145))
    p.setPen(QPen(QBrush(rim), max(1.6, rect.width() * 0.028)))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(rect.adjusted(0.8, 0.8, -0.8, -0.8), rad, rad)


def _render_vector_icon_pixmap(
    name: str,
    size: int,
    theme_name: str,
    accent_name: str,
) -> QPixmap:
    """Render 4x supersampled tactile skeuomorphic action icons for toolbar/mini-tray controls."""
    t = get_theme(theme_name, accent_name)
    hi = max(64, size * 4)
    img = QImage(hi, hi, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pad = hi * 0.04
    r = QRectF(pad, pad, hi - pad * 2, hi - pad * 2)
    s = r.width()
    cx, cy = r.center().x(), r.center().y()

    if name == "area":
        _draw_tactile_tile_bg(p, r, t["accent"], t["accent_2"])
        # Crop viewfinder corners + dashed inner selection box
        pen_c = QPen(QColor(t["accent"]), s * 0.075, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen_c)
        p.setBrush(Qt.BrushStyle.NoBrush)
        m = s * 0.21
        arm = s * 0.16
        x1, y1, x2, y2 = r.left() + m, r.top() + m, r.right() - m, r.bottom() - m
        # 4 corners
        p.drawPolyline([QPointF(x1, y1 + arm), QPointF(x1, y1), QPointF(x1 + arm, y1)])
        p.drawPolyline([QPointF(x2 - arm, y1), QPointF(x2, y1), QPointF(x2, y1 + arm)])
        p.drawPolyline([QPointF(x1, y2 - arm), QPointF(x1, y2), QPointF(x1 + arm, y2)])
        p.drawPolyline([QPointF(x2 - arm, y2), QPointF(x2, y2), QPointF(x2, y2 - arm)])
        # Glowing center selection fill
        inner = QRectF(x1 + s * 0.11, y1 + s * 0.11, (x2 - x1) - s * 0.22, (y2 - y1) - s * 0.22)
        fill = QColor(t["accent"])
        fill.setAlpha(95)
        p.setPen(QPen(QColor("#ffffff"), s * 0.032))
        p.setBrush(fill)
        p.drawRoundedRect(inner, s * 0.05, s * 0.05)

    elif name == "screen":
        _draw_tactile_tile_bg(p, r, "#38bdf8", "#34d399")
        # Sculpted titanium monitor display with glowing screen
        mon = QRectF(r.left() + s * 0.17, r.top() + s * 0.22, s * 0.66, s * 0.44)
        scr_grad = QLinearGradient(mon.topLeft(), mon.bottomRight())
        scr_grad.setColorAt(0.0, QColor("#38bdf8"))
        scr_grad.setColorAt(1.0, QColor("#10b981"))
        p.setPen(QPen(QColor("#cbd5e1"), s * 0.055))
        p.setBrush(QBrush(scr_grad))
        p.drawRoundedRect(mon, s * 0.07, s * 0.07)
        # Stand neck & foot
        p.setPen(QPen(QColor("#e2e8f0"), s * 0.065, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(cx, mon.bottom() + s * 0.03), QPointF(cx, r.bottom() - s * 0.18))
        p.drawLine(QPointF(cx - s * 0.17, r.bottom() - s * 0.18), QPointF(cx + s * 0.17, r.bottom() - s * 0.18))

    elif name == "edit":
        _draw_tactile_tile_bg(p, r, "#38bdf8", "#818cf8")
        # Angled tactile stylus pen
        p.save()
        p.translate(cx, cy)
        p.rotate(-45)
        body = QRectF(-s * 0.27, -s * 0.085, s * 0.44, s * 0.17)
        pen_g = QLinearGradient(body.topLeft(), body.bottomLeft())
        pen_g.setColorAt(0.0, QColor("#f8fafc"))
        pen_g.setColorAt(0.55, QColor("#94a3b8"))
        pen_g.setColorAt(1.0, QColor("#475569"))
        p.setPen(QPen(QColor("#0f172a"), s * 0.02))
        p.setBrush(QBrush(pen_g))
        p.drawRoundedRect(body, s * 0.05, s * 0.05)
        # Glowing cyan tip
        tip = QPainterPath()
        tip.moveTo(body.left(), body.top())
        tip.lineTo(body.left() - s * 0.16, 0)
        tip.lineTo(body.left(), body.bottom())
        tip.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#38bdf8"))
        p.drawPath(tip)
        p.restore()

    elif name == "power":
        _draw_tactile_tile_bg(p, r, "#fb7185", "#e11d48")
        # Luminous ruby power ring + top stem
        arc_r = QRectF(cx - s * 0.24, cy - s * 0.22, s * 0.48, s * 0.48)
        pw_pen = QPen(QColor("#fb7185"), s * 0.08, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pw_pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(arc_r, 130 * 16, 280 * 16)
        p.drawLine(QPointF(cx, cy - s * 0.28), QPointF(cx, cy - s * 0.03))

    elif name == "sun":
        _draw_tactile_tile_bg(p, r, "#fbbf24", "#f97316")
        sun_g = QRadialGradient(QPointF(cx - s * 0.05, cy - s * 0.05), s * 0.26)
        sun_g.setColorAt(0.0, QColor("#fef3c7"))
        sun_g.setColorAt(0.6, QColor("#fbbf24"))
        sun_g.setColorAt(1.0, QColor("#ea580c"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(sun_g))
        p.drawEllipse(QPointF(cx, cy), s * 0.19, s * 0.19)
        ray_pen = QPen(QColor("#fde68a"), s * 0.06, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(ray_pen)
        for deg in range(0, 360, 45):
            rad_a = math.radians(deg)
            p.drawLine(
                QPointF(cx + math.cos(rad_a) * s * 0.27, cy + math.sin(rad_a) * s * 0.27),
                QPointF(cx + math.cos(rad_a) * s * 0.34, cy + math.sin(rad_a) * s * 0.34),
            )

    elif name == "moon":
        _draw_tactile_tile_bg(p, r, "#818cf8", "#38bdf8")
        outer_c = QPainterPath()
        outer_c.addEllipse(QPointF(cx, cy), s * 0.27, s * 0.27)
        cut_c = QPainterPath()
        cut_c.addEllipse(QPointF(cx + s * 0.13, cy - s * 0.10), s * 0.23, s * 0.23)
        crescent = outer_c.subtracted(cut_c)
        mg = QLinearGradient(r.topLeft(), r.bottomRight())
        mg.setColorAt(0.0, QColor("#f8fafc"))
        mg.setColorAt(0.6, QColor("#bae6fd"))
        mg.setColorAt(1.0, QColor("#818cf8"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(mg))
        p.drawPath(crescent)

    elif name == "refresh":
        _draw_tactile_tile_bg(p, r, t["accent"], t["accent_2"])
        arc_r = QRectF(cx - s * 0.24, cy - s * 0.24, s * 0.48, s * 0.48)
        rp = QPen(QColor("#e2e8f0"), s * 0.08, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(rp)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(arc_r, 40 * 16, 275 * 16)
        # Arrow head
        arrow = QPainterPath()
        ax, ay = cx + s * 0.20, cy - s * 0.18
        arrow.moveTo(ax + s * 0.08, ay - s * 0.09)
        arrow.lineTo(ax + s * 0.08, ay + s * 0.09)
        arrow.lineTo(ax - s * 0.10, ay + s * 0.02)
        arrow.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(t["accent"]))
        p.drawPath(arrow)

    elif name == "open_app":
        _draw_tactile_tile_bg(p, r, t["accent"], t["accent_2"])
        box = QRectF(cx - s * 0.25, cy - s * 0.22, s * 0.50, s * 0.44)
        p.setPen(QPen(QColor("#cbd5e1"), s * 0.06, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(box, s * 0.07, s * 0.07)
        # Luminous diagonal pop-out arrow
        ap = QPen(QColor(t["accent"]), s * 0.075, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(ap)
        p.drawLine(QPointF(cx - s * 0.06, cy + s * 0.07), QPointF(cx + s * 0.14, cy - s * 0.11))
        p.drawPolyline([QPointF(cx + s * 0.01, cy - s * 0.11), QPointF(cx + s * 0.14, cy - s * 0.11), QPointF(cx + s * 0.14, cy + s * 0.02)])

    else:
        _draw_tactile_tile_bg(p, r, t["accent"], t["accent_2"])

    p.end()
    final_img = img.scaled(
        size,
        size,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    return QPixmap.fromImage(final_img)


def get_pixmap(
    name: str,
    size: int = 24,
    theme_name: Optional[str] = None,
    accent_name: Optional[str] = None,
) -> QPixmap:
    """Return a crisp cached QPixmap for any WhiteKit skeuomorphic icon."""
    if name in ASSET_ICONS:
        key = (name, size)
        cached = _ASSET_PIXMAP_CACHE.get(key)
        if cached is not None:
            return cached
        png_path = _icons_dir() / f"{name}.png"
        if png_path.is_file():
            pm = QPixmap(str(png_path))
            if not pm.isNull():
                if pm.width() != size or pm.height() != size:
                    pm = pm.scaled(
                        size,
                        size,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                _ASSET_PIXMAP_CACHE[key] = pm
                return pm

    t = get_theme(theme_name, accent_name)
    vkey = (name, size, t["name"], t["accent_name"])
    cached = _VECTOR_PIXMAP_CACHE.get(vkey)
    if cached is not None:
        return cached
    pm = _render_vector_icon_pixmap(name, size, t["name"], t["accent_name"])
    _VECTOR_PIXMAP_CACHE[vkey] = pm
    return pm


def get_icon(
    name: str,
    size: int = 20,
    theme_name: Optional[str] = None,
    accent_name: Optional[str] = None,
) -> QIcon:
    """Return a sharp multi-resolution QIcon for buttons, sidebar items, and menus."""
    if name in ASSET_ICONS:
        cached = _ASSET_ICON_CACHE.get(name)
        if cached is not None:
            return cached
        icon = QIcon()
        for sz in (16, 20, 22, 24, 28, 30, 32, 36, 48, 64):
            pm = get_pixmap(name, sz)
            if not pm.isNull():
                icon.addPixmap(pm)
        _ASSET_ICON_CACHE[name] = icon
        return icon

    icon = QIcon()
    for sz in {size, max(16, size), min(64, size * 2)}:
        icon.addPixmap(get_pixmap(name, sz, theme_name=theme_name, accent_name=accent_name))
    return icon


class SkeuoIconLabel(QLabel):
    """Fixed-size crisp skeuomorphic icon widget for headers, cards, and tray rows."""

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
        self.setPixmap(get_pixmap(self._icon_name, self._size, theme_name, accent_name))
