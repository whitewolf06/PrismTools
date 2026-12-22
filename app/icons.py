"""Unified 3D Skeuomorphic-on-Soft-Flat icon library for WhiteKit.

Architecture:
- Layer 1 (Backing tile — drawn separately in code): a lighter, flatter,
  minimal-depth squircle tile that adapts automatically to Dark & Light themes
  and blends harmoniously with the matte ShiftApp / WhiteVPN / Fono interface.
- Layer 2 (Foreground 3D object): isolated bright studio-lit 3D skeuomorphic
  objects (transparent PNGs in assets/icons/ + volumetric 3D-shaded vector
  siblings for utility actions) composited cleanly on top of the tile.
"""

from __future__ import annotations

import math
import weakref
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QAction,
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
from PySide6.QtWidgets import QAbstractButton, QLabel, QWidget

from .config import get_assets_dir
from .styles import get_theme

# Isolated transparent-background 3D skeuomorphic object PNGs in assets/icons/
ASSET_3D_ICONS: set[str] = {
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
}

# Global active theme/accent used as default when callers omit explicit args
_ACTIVE_THEME: str = "dark"
_ACTIVE_ACCENT: str = "mint"

# Caches
_RAW_3D_CACHE: dict[str, QImage] = {}
_SHADOW_3D_CACHE: dict[tuple[str, int], QImage] = {}
_PIXMAP_CACHE: dict[tuple[str, int, str, str, str], QPixmap] = {}
_ICON_CACHE: dict[tuple[str, int, str, str, str], QIcon] = {}

# Live widget/action registries for instant automatic refresh on theme/accent changes
_LABEL_REGISTRY: "weakref.WeakSet[SkeuoIconLabel]" = weakref.WeakSet()
_BOUND_ICONS: list[tuple[weakref.ref, str, int, str]] = []


# Subtle cohesive tile tint per icon: (dark_hex, light_hex)
# None means "inherit current active UI accent".
_ICON_ACCENTS: dict[str, Optional[tuple[str, str]]] = {
    "brand": None,
    "overview": ("#38bdf8", "#0284c7"),
    "shots": ("#34d399", "#059669"),
    "record": ("#fb7185", "#e11d48"),
    "video": ("#60a5fa", "#2563eb"),
    "images": ("#a78bfa", "#7c3aed"),
    "youtube": ("#fb7185", "#e11d48"),
    "mp3": ("#2dd4bf", "#0d9488"),
    "trim": ("#818cf8", "#4f46e5"),
    "dev": ("#38bdf8", "#0284c7"),
    "pipette": ("#c084fc", "#9333ea"),
    "settings": ("#94a3b8", "#475569"),
    "folder": ("#fbbf24", "#d97706"),
    "tray": ("#38bdf8", "#0284c7"),
    "area": None,
    "screen": ("#38bdf8", "#0284c7"),
    "edit": ("#60a5fa", "#2563eb"),
    "power": ("#fb7185", "#e11d48"),
    "sun": ("#fbbf24", "#d97706"),
    "moon": ("#818cf8", "#4f46e5"),
    "refresh": None,
    "open_app": None,
}

# Per-icon visual scale inside the separate squircle tile (balanced optical weight)
_OBJECT_SCALE: dict[str, float] = {
    "brand": 0.78,
    "overview": 0.76,
    "shots": 0.80,
    "record": 0.80,
    "video": 0.80,
    "images": 0.82,
    "youtube": 0.80,
    "mp3": 0.80,
    "trim": 0.82,
    "dev": 0.82,
    "pipette": 0.82,
    "settings": 0.78,
    "folder": 0.80,
}


def _icons_dir() -> Path:
    return get_assets_dir() / "icons"


def _load_3d_object(name: str) -> Optional[QImage]:
    if name not in ASSET_3D_ICONS:
        return None
    cached = _RAW_3D_CACHE.get(name)
    if cached is not None:
        return cached
    path = _icons_dir() / f"{name}.png"
    if not path.is_file():
        return None
    img = QImage(str(path))
    if img.isNull():
        return None
    img = img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    _RAW_3D_CACHE[name] = img
    return img


def _mix(c1: QColor, c2: QColor, ratio: float) -> QColor:
    """Linearly blend c1 toward c2 by ratio in [0..1]."""
    r = max(0.0, min(1.0, ratio))
    return QColor(
        round(c1.red() * (1.0 - r) + c2.red() * r),
        round(c1.green() * (1.0 - r) + c2.green() * r),
        round(c1.blue() * (1.0 - r) + c2.blue() * r),
        round(c1.alpha() * (1.0 - r) + c2.alpha() * r),
    )


def _with_alpha(color: QColor, alpha: int) -> QColor:
    c = QColor(color)
    c.setAlpha(max(0, min(255, alpha)))
    return c


def _resolve_accent(name: str, theme: dict) -> QColor:
    pair = _ICON_ACCENTS.get(name)
    if pair is None:
        return QColor(theme["accent"])
    return QColor(pair[0] if theme["is_dark"] else pair[1])


def _draw_soft_flat_tile(
    p: QPainter,
    rect: QRectF,
    accent: QColor,
    is_dark: bool,
) -> None:
    """Draw a separate lighter, flatter, minimal-depth squircle backing tile."""
    rad = rect.width() * 0.25
    inset = max(1.0, rect.width() * 0.018)
    inner = rect.adjusted(inset, inset, -inset, -inset)

    if is_dark:
        # Brighter matte cool-slate tile softly tinted with the icon hue (blends cleanly)
        top_c = _mix(QColor("#2f3e54"), accent, 0.14)
        bot_c = _mix(QColor("#243043"), accent, 0.11)
        rim_c = _with_alpha(_mix(QColor("#526888"), accent, 0.28), 185)
        hi_c = QColor(255, 255, 255, 26)
    else:
        # Clean bright porcelain tile softly tinted with the icon hue
        top_c = _mix(QColor("#ffffff"), accent, 0.07)
        bot_c = _mix(QColor("#eef3fa"), accent, 0.12)
        rim_c = _with_alpha(_mix(QColor("#cbd5e1"), accent, 0.26), 210)
        hi_c = QColor(255, 255, 255, 190)

    fill_grad = QLinearGradient(inner.topLeft(), inner.bottomLeft())
    fill_grad.setColorAt(0.0, top_c)
    fill_grad.setColorAt(1.0, bot_c)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(fill_grad))
    p.drawRoundedRect(inner, rad, rad)

    # Whisper-soft top inner hairline (minimal depth, zero heavy gloss)
    p.save()
    clip = QPainterPath()
    clip.addRoundedRect(inner, rad, rad)
    p.setClipPath(clip)
    p.setPen(QPen(hi_c, max(1.2, rect.width() * 0.020)))
    p.drawLine(
        QPointF(inner.left() + rad * 0.52, inner.top() + max(1.2, rect.width() * 0.014)),
        QPointF(inner.right() - rad * 0.52, inner.top() + max(1.2, rect.width() * 0.014)),
    )
    p.restore()

    # Clean uniform subtle 1px border
    p.setPen(QPen(rim_c, max(1.2, rect.width() * 0.022)))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(inner, rad, rad)


def _make_shadow_silhouette(src: QImage, alpha: int) -> QImage:
    """Create a soft dark tint silhouette from a transparent 3D icon for subtle contact depth."""
    sh = QImage(src.size(), QImage.Format.Format_ARGB32_Premultiplied)
    sh.fill(Qt.GlobalColor.transparent)
    sp = QPainter(sh)
    sp.drawImage(0, 0, src)
    sp.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    sp.fillRect(sh.rect(), QColor(6, 10, 18, alpha))
    sp.end()
    return sh


def _get_shadow_silhouette(name: str, src: QImage, alpha: int) -> QImage:
    """Return cached soft dark tint silhouette for a 3D icon (computed once per icon/alpha)."""
    key = (name, alpha)
    cached = _SHADOW_3D_CACHE.get(key)
    if cached is not None:
        return cached
    sh = _make_shadow_silhouette(src, alpha)
    _SHADOW_3D_CACHE[key] = sh
    return sh


def _draw_3d_composite(
    p: QPainter,
    obj_img: QImage,
    r: QRectF,
    name: str,
    is_dark: bool,
) -> None:
    """Composite an isolated transparent 3D skeuomorphic object cleanly on top of the tile."""
    scale = _OBJECT_SCALE.get(name, 0.78)
    w = r.width() * scale
    h = r.height() * scale
    cx, cy = r.center().x(), r.center().y()
    target = QRectF(cx - w * 0.5, cy - h * 0.5, w, h)

    # Subtle grounded contact shadow directly under the 3D object
    sh_alpha = 52 if is_dark else 32
    sh_img = _get_shadow_silhouette(name, obj_img, sh_alpha)
    sh_dy = r.height() * 0.032
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    p.drawImage(target.translated(0.0, sh_dy), sh_img)

    # Crisp 3D object itself
    p.drawImage(target, obj_img)


def _silver_grad(rect: QRectF) -> QLinearGradient:
    g = QLinearGradient(rect.topLeft(), rect.bottomRight())
    g.setColorAt(0.0, QColor("#f8fafc"))
    g.setColorAt(0.45, QColor("#dbe4f0"))
    g.setColorAt(1.0, QColor("#94a3b8"))
    return g


def _glass_grad(rect: QRectF, accent: QColor) -> QLinearGradient:
    g = QLinearGradient(rect.topLeft(), rect.bottomRight())
    g.setColorAt(0.0, _mix(accent, QColor("#ffffff"), 0.42))
    g.setColorAt(0.5, accent)
    g.setColorAt(1.0, _mix(accent, QColor("#0f172a"), 0.22))
    return g


def _draw_tactile_vector_3d(
    p: QPainter,
    name: str,
    r: QRectF,
    accent: QColor,
    is_dark: bool,
) -> None:
    """Render bright volumetric 3D-shaded utility icons matching the generated 3D icon pack."""
    s = r.width()
    cx, cy = r.center().x(), r.center().y()
    cap = Qt.PenCapStyle.RoundCap
    join = Qt.PenJoinStyle.RoundJoin
    rim_col = QColor("#64748b") if not is_dark else QColor("#cbd5e1")
    sw = s * 0.075

    if name == "tray":
        # Brushed-silver 3D U-dock base + glossy sky-cyan 3D glass downward arrow
        dock = QPainterPath()
        dock.moveTo(cx - s * 0.26, cy + s * 0.07)
        dock.lineTo(cx - s * 0.26, cy + s * 0.23)
        dock.lineTo(cx + s * 0.26, cy + s * 0.23)
        dock.lineTo(cx + s * 0.26, cy + s * 0.07)
        # Soft contact shadow
        p.setPen(QPen(QColor(6, 10, 18, 55), sw * 1.3, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(dock.translated(0, s * 0.025))
        # Metallic silver U-dock
        dock_r = QRectF(cx - s * 0.28, cy + s * 0.05, s * 0.56, s * 0.22)
        p.setPen(QPen(QBrush(_silver_grad(dock_r)), sw * 1.22, Qt.PenStyle.SolidLine, cap, join))
        p.drawPath(dock)
        # 3D Glass downward arrow
        arr_r = QRectF(cx - s * 0.16, cy - s * 0.27, s * 0.32, s * 0.38)
        arr = QPainterPath()
        arr.moveTo(cx - s * 0.055, cy - s * 0.25)
        arr.lineTo(cx + s * 0.055, cy - s * 0.25)
        arr.lineTo(cx + s * 0.055, cy - s * 0.03)
        arr.lineTo(cx + s * 0.16, cy - s * 0.03)
        arr.lineTo(cx, cy + s * 0.13)
        arr.lineTo(cx - s * 0.16, cy - s * 0.03)
        arr.lineTo(cx - s * 0.055, cy - s * 0.03)
        arr.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(6, 10, 18, 50))
        p.drawPath(arr.translated(0, s * 0.025))
        p.setPen(QPen(_mix(accent, QColor("#ffffff"), 0.5), s * 0.018))
        p.setBrush(QBrush(_glass_grad(arr_r, accent)))
        p.drawPath(arr)

    elif name == "area":
        # 3D metallic viewfinder corners + luminous frosted glass selection square
        m = s * 0.19
        arm = s * 0.155
        x1, y1, x2, y2 = r.left() + m, r.top() + m, r.right() - m, r.bottom() - m
        # Subtle drop shadow
        p.setPen(QPen(QColor(6, 10, 18, 48), sw * 1.15, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for pts in (
            [QPointF(x1, y1 + arm), QPointF(x1, y1), QPointF(x1 + arm, y1)],
            [QPointF(x2 - arm, y1), QPointF(x2, y1), QPointF(x2, y1 + arm)],
            [QPointF(x1, y2 - arm), QPointF(x1, y2), QPointF(x1 + arm, y2)],
            [QPointF(x2 - arm, y2), QPointF(x2, y2), QPointF(x2, y2 - arm)],
        ):
            p.drawPolyline([pt + QPointF(0, s * 0.025) for pt in pts])
        p.setPen(QPen(QBrush(_glass_grad(r, accent)), sw * 1.1, Qt.PenStyle.SolidLine, cap, join))
        for pts in (
            [QPointF(x1, y1 + arm), QPointF(x1, y1), QPointF(x1 + arm, y1)],
            [QPointF(x2 - arm, y1), QPointF(x2, y1), QPointF(x2, y1 + arm)],
            [QPointF(x1, y2 - arm), QPointF(x1, y2), QPointF(x1 + arm, y2)],
            [QPointF(x2 - arm, y2), QPointF(x2, y2), QPointF(x2, y2 - arm)],
        ):
            p.drawPolyline(pts)
        # Frosted inner 3D glass selection square
        inner = QRectF(x1 + s * 0.13, y1 + s * 0.13, (x2 - x1) - s * 0.26, (y2 - y1) - s * 0.26)
        p.setPen(QPen(QColor(255, 255, 255, 185), s * 0.025))
        p.setBrush(QBrush(_glass_grad(inner, _with_alpha(accent, 155))))
        p.drawRoundedRect(inner, s * 0.06, s * 0.06)

    elif name == "screen":
        # Sculpted brushed-silver 3D monitor with bright glossy cyan-emerald glass display
        mon = QRectF(cx - s * 0.30, cy - s * 0.24, s * 0.60, s * 0.39)
        # Stand
        p.setPen(QPen(QBrush(_silver_grad(r)), sw * 0.95, Qt.PenStyle.SolidLine, cap))
        p.drawLine(QPointF(cx, mon.bottom() + s * 0.01), QPointF(cx, cy + s * 0.25))
        p.drawLine(QPointF(cx - s * 0.15, cy + s * 0.25), QPointF(cx + s * 0.15, cy + s * 0.25))
        # Shadow
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(6, 10, 18, 45))
        p.drawRoundedRect(mon.translated(0, s * 0.028), s * 0.075, s * 0.075)
        # Silver bezel + glossy gradient screen
        scr_g = QLinearGradient(mon.topLeft(), mon.bottomRight())
        scr_g.setColorAt(0.0, QColor("#7dd3fc"))
        scr_g.setColorAt(0.55, QColor("#38bdf8"))
        scr_g.setColorAt(1.0, QColor("#10b981"))
        p.setPen(QPen(QBrush(_silver_grad(mon)), s * 0.055))
        p.setBrush(QBrush(scr_g))
        p.drawRoundedRect(mon, s * 0.07, s * 0.07)
        # Specular glass sheen on top-left corner
        sheen = QPainterPath()
        sheen.moveTo(mon.left() + s * 0.04, mon.top() + s * 0.04)
        sheen.lineTo(mon.left() + s * 0.34, mon.top() + s * 0.04)
        sheen.lineTo(mon.left() + s * 0.14, mon.bottom() - s * 0.04)
        sheen.lineTo(mon.left() + s * 0.04, mon.bottom() - s * 0.04)
        sheen.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 62))
        p.drawPath(sheen)

    elif name == "edit":
        # Tactile angled brushed-silver + glossy blue-glass stylus pen
        p.save()
        p.translate(cx, cy)
        p.rotate(-45)
        body = QRectF(-s * 0.18, -s * 0.095, s * 0.40, s * 0.19)
        pen_g = QLinearGradient(body.topLeft(), body.bottomLeft())
        pen_g.setColorAt(0.0, QColor("#ffffff"))
        pen_g.setColorAt(0.45, QColor("#cbd5e1"))
        pen_g.setColorAt(1.0, QColor("#64748b"))
        p.setPen(QPen(QColor(255, 255, 255, 110), s * 0.018))
        p.setBrush(QBrush(pen_g))
        p.drawRoundedRect(body, s * 0.05, s * 0.05)
        # Luminous blue glass tip
        tip = QPainterPath()
        tip.moveTo(body.left(), body.top())
        tip.lineTo(body.left() - s * 0.155, 0)
        tip.lineTo(body.left(), body.bottom())
        tip.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(_glass_grad(QRectF(body.left() - s * 0.16, body.top(), s * 0.16, body.height()), accent)))
        p.drawPath(tip)
        p.restore()

    elif name == "power":
        # Luminous 3D coral glass power ring + stem
        arc_r = QRectF(cx - s * 0.23, cy - s * 0.20, s * 0.46, s * 0.46)
        p.setPen(QPen(QColor(6, 10, 18, 48), sw * 1.18, Qt.PenStyle.SolidLine, cap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(arc_r.translated(0, s * 0.025), 130 * 16, 280 * 16)
        p.drawLine(QPointF(cx, cy - s * 0.26 + s * 0.025), QPointF(cx, cy - s * 0.02 + s * 0.025))
        p.setPen(QPen(QBrush(_glass_grad(arc_r, accent)), sw * 1.12, Qt.PenStyle.SolidLine, cap))
        p.drawArc(arc_r, 130 * 16, 280 * 16)
        p.drawLine(QPointF(cx, cy - s * 0.26), QPointF(cx, cy - s * 0.02))

    elif name == "sun":
        # Warm 3D glossy golden orb + crisp luminous rays
        orb_g = QRadialGradient(QPointF(cx - s * 0.055, cy - s * 0.055), s * 0.22)
        orb_g.setColorAt(0.0, QColor("#fef9c3"))
        orb_g.setColorAt(0.55, QColor("#fbbf24"))
        orb_g.setColorAt(1.0, QColor("#ea580c"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(6, 10, 18, 42))
        p.drawEllipse(QPointF(cx, cy + s * 0.025), s * 0.175, s * 0.175)
        p.setBrush(QBrush(orb_g))
        p.drawEllipse(QPointF(cx, cy), s * 0.175, s * 0.175)
        ray_col = QColor("#fde047") if is_dark else QColor("#f59e0b")
        p.setPen(QPen(ray_col, sw * 0.88, Qt.PenStyle.SolidLine, cap))
        for deg in range(0, 360, 45):
            rad_a = math.radians(deg)
            p.drawLine(
                QPointF(cx + math.cos(rad_a) * s * 0.255, cy + math.sin(rad_a) * s * 0.255),
                QPointF(cx + math.cos(rad_a) * s * 0.325, cy + math.sin(rad_a) * s * 0.325),
            )

    elif name == "moon":
        # Sculpted luminous 3D glass indigo-pearl crescent moon
        outer_c = QPainterPath()
        outer_c.addEllipse(QPointF(cx - s * 0.02, cy + s * 0.01), s * 0.255, s * 0.255)
        cut_c = QPainterPath()
        cut_c.addEllipse(QPointF(cx + s * 0.115, cy - s * 0.095), s * 0.215, s * 0.215)
        crescent = outer_c.subtracted(cut_c)
        mg = QLinearGradient(r.topLeft(), r.bottomRight())
        mg.setColorAt(0.0, QColor("#f8fafc"))
        mg.setColorAt(0.5, QColor("#a5b4fc"))
        mg.setColorAt(1.0, QColor("#4f46e5"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(6, 10, 18, 42))
        p.drawPath(crescent.translated(0, s * 0.025))
        p.setBrush(QBrush(mg))
        p.drawPath(crescent)

    elif name == "refresh":
        # Brushed-silver 3D arc + glowing accent glass arrowhead
        arc_r = QRectF(cx - s * 0.215, cy - s * 0.215, s * 0.43, s * 0.43)
        p.setPen(QPen(QColor(6, 10, 18, 45), sw * 1.05, Qt.PenStyle.SolidLine, cap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(arc_r.translated(0, s * 0.022), 42 * 16, 272 * 16)
        p.setPen(QPen(QBrush(_silver_grad(arc_r) if is_dark else _glass_grad(arc_r, QColor("#475569"))), sw, Qt.PenStyle.SolidLine, cap))
        p.drawArc(arc_r, 42 * 16, 272 * 16)
        arrow = QPainterPath()
        ax, ay = cx + s * 0.185, cy - s * 0.165
        arrow.moveTo(ax + s * 0.08, ay - s * 0.09)
        arrow.lineTo(ax + s * 0.08, ay + s * 0.09)
        arrow.lineTo(ax - s * 0.10, ay + s * 0.02)
        arrow.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(_glass_grad(arc_r, accent)))
        p.drawPath(arrow)

    elif name == "open_app":
        # Brushed-silver window frame + glossy 3D diagonal arrow
        box = QRectF(cx - s * 0.24, cy - s * 0.20, s * 0.48, s * 0.40)
        p.setPen(QPen(QBrush(_silver_grad(box) if is_dark else QBrush(QColor("#475569"))), sw * 0.9, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(box, s * 0.08, s * 0.08)
        p.setPen(QPen(QBrush(_glass_grad(box, accent)), sw * 1.05, Qt.PenStyle.SolidLine, cap, join))
        p.drawLine(QPointF(cx - s * 0.06, cy + s * 0.07), QPointF(cx + s * 0.13, cy - s * 0.10))
        p.drawPolyline(
            [
                QPointF(cx + s * 0.00, cy - s * 0.10),
                QPointF(cx + s * 0.13, cy - s * 0.10),
                QPointF(cx + s * 0.13, cy + s * 0.025),
            ]
        )

    else:
        p.setPen(QPen(rim_col, sw * 0.8))
        p.setBrush(QBrush(_glass_grad(r, accent)))
        p.drawEllipse(QPointF(cx, cy), s * 0.22, s * 0.22)


def _draw_on_accent_glyph(
    p: QPainter,
    name: str,
    r: QRectF,
    fg: QColor,
) -> None:
    """Clean crisp ink glyph for solid bright PrimaryButton controls (no square tile box)."""
    s = r.width()
    cx, cy = r.center().x(), r.center().y()
    sw = s * 0.090
    cap = Qt.PenCapStyle.RoundCap
    join = Qt.PenJoinStyle.RoundJoin
    soft = _with_alpha(fg, 44)

    if name == "area":
        m = s * 0.16
        arm = s * 0.16
        x1, y1, x2, y2 = r.left() + m, r.top() + m, r.right() - m, r.bottom() - m
        p.setPen(QPen(fg, sw, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline([QPointF(x1, y1 + arm), QPointF(x1, y1), QPointF(x1 + arm, y1)])
        p.drawPolyline([QPointF(x2 - arm, y1), QPointF(x2, y1), QPointF(x2, y1 + arm)])
        p.drawPolyline([QPointF(x1, y2 - arm), QPointF(x1, y2), QPointF(x1 + arm, y2)])
        p.drawPolyline([QPointF(x2 - arm, y2), QPointF(x2, y2), QPointF(x2, y2 - arm)])
        inner = QRectF(x1 + s * 0.13, y1 + s * 0.13, (x2 - x1) - s * 0.26, (y2 - y1) - s * 0.26)
        p.setPen(QPen(fg, sw * 0.72))
        p.setBrush(soft)
        p.drawRoundedRect(inner, s * 0.04, s * 0.04)

    elif name == "record":
        p.setPen(QPen(fg, sw))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), s * 0.30, s * 0.30)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fg)
        p.drawEllipse(QPointF(cx, cy), s * 0.15, s * 0.15)

    elif name == "video":
        box = QRectF(cx - s * 0.31, cy - s * 0.22, s * 0.62, s * 0.44)
        p.setPen(QPen(fg, sw * 0.9, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(soft)
        p.drawRoundedRect(box, s * 0.09, s * 0.09)
        tri = QPainterPath()
        tri.moveTo(cx - s * 0.06, cy - s * 0.10)
        tri.lineTo(cx + s * 0.12, cy)
        tri.lineTo(cx - s * 0.06, cy + s * 0.10)
        tri.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fg)
        p.drawPath(tri)

    elif name == "images":
        box = QRectF(cx - s * 0.29, cy - s * 0.25, s * 0.58, s * 0.50)
        p.setPen(QPen(fg, sw * 0.9, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(soft)
        p.drawRoundedRect(box, s * 0.09, s * 0.09)
        mtn = QPainterPath()
        mtn.moveTo(box.left() + s * 0.06, box.bottom() - s * 0.06)
        mtn.lineTo(cx - s * 0.06, cy - s * 0.01)
        mtn.lineTo(cx + s * 0.03, cy + s * 0.08)
        mtn.lineTo(cx + s * 0.12, cy + s * 0.02)
        mtn.lineTo(box.right() - s * 0.06, box.bottom() - s * 0.06)
        mtn.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fg)
        p.drawPath(mtn)
        p.drawEllipse(QPointF(cx + s * 0.12, cy - s * 0.10), s * 0.055, s * 0.055)

    elif name == "youtube":
        box = QRectF(cx - s * 0.31, cy - s * 0.22, s * 0.62, s * 0.44)
        p.setPen(QPen(fg, sw * 0.92, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(box, s * 0.12, s * 0.12)
        tri = QPainterPath()
        tri.moveTo(cx - s * 0.06, cy - s * 0.10)
        tri.lineTo(cx + s * 0.12, cy)
        tri.lineTo(cx - s * 0.06, cy + s * 0.10)
        tri.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fg)
        p.drawPath(tri)

    elif name == "pipette":
        p.save()
        p.translate(cx, cy)
        p.rotate(-45)
        barrel = QRectF(-s * 0.22, -s * 0.072, s * 0.28, s * 0.144)
        p.setPen(QPen(fg, sw * 0.85, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(soft)
        p.drawRoundedRect(barrel, s * 0.04, s * 0.04)
        p.setPen(QPen(fg, sw, Qt.PenStyle.SolidLine, cap))
        p.drawLine(QPointF(s * 0.08, -s * 0.12), QPointF(s * 0.08, s * 0.12))
        bulb = QRectF(s * 0.10, -s * 0.085, s * 0.17, s * 0.17)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fg)
        p.drawRoundedRect(bulb, s * 0.08, s * 0.08)
        p.setPen(QPen(fg, sw * 0.85, Qt.PenStyle.SolidLine, cap))
        p.drawLine(QPointF(-s * 0.22, 0), QPointF(-s * 0.32, 0))
        p.restore()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fg)
        p.drawEllipse(QPointF(cx - s * 0.26, cy + s * 0.26), s * 0.052, s * 0.052)

    else:
        p.setPen(QPen(fg, sw))
        p.setBrush(soft)
        p.drawEllipse(QPointF(cx, cy), s * 0.24, s * 0.24)


def _render_icon_pixmap(
    name: str,
    size: int,
    theme_name: str,
    accent_name: str,
    variant: str = "tile",
) -> QPixmap:
    """Render a crisp 4x supersampled icon (separate lightened flat-soft tile + bright 3D object)."""
    t = get_theme(theme_name, accent_name)
    is_dark = bool(t["is_dark"])
    accent = _resolve_accent(name, t)

    hi = max(96, size * 4)
    img = QImage(hi, hi, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    if variant == "on_accent":
        pad = hi * 0.02
        r = QRectF(pad, pad, hi - pad * 2, hi - pad * 2)
        _draw_on_accent_glyph(p, name, r, QColor(t["on_accent"]))
    else:
        pad = hi * 0.025
        r = QRectF(pad, pad, hi - pad * 2, hi - pad * 2)
        # Layer 1: separate lightened, flatter, minimal-depth theme-aware squircle tile
        _draw_soft_flat_tile(p, r, accent, is_dark)

        # Layer 2: isolated bright 3D skeuomorphic object (PNG or volumetric 3D vector sibling)
        obj_3d = _load_3d_object(name)
        if obj_3d is not None:
            _draw_3d_composite(p, obj_3d, r, name, is_dark)
        else:
            _draw_tactile_vector_3d(p, name, r, accent, is_dark)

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
    variant: str = "tile",
) -> QPixmap:
    """Return a crisp cached QPixmap for any WhiteKit 3D-on-soft-flat icon."""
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
    for sz in {size, max(16, size), min(64, size * 2)}:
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
    """Fixed-size crisp 3D-on-soft-flat icon widget for headers, cards, and tray rows."""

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
        self.setPixmap(get_pixmap(self._icon_name, self._size, theme_name, accent_name))
