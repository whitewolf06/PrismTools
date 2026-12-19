"""Unified Soft-Flat Luminous Duotone icon library for WhiteKit.

All 22 icons are rendered via 4x supersampled QPainter vectors so they stay
razor-sharp at any size (16px..64px), adapt cleanly to Dark/Light themes and
accent presets, and use lightened minimal-depth squircle tiles that blend
harmoniously with the matte ShiftApp / WhiteVPN / Fono interface.
"""

from __future__ import annotations

import math
import weakref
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
)
from PySide6.QtWidgets import QAbstractButton, QLabel, QWidget

from .styles import get_theme

# Global active theme/accent used as default when callers omit explicit args
_ACTIVE_THEME: str = "dark"
_ACTIVE_ACCENT: str = "mint"

# Caches keyed by (name, size, theme_name, accent_name, variant)
_PIXMAP_CACHE: dict[tuple[str, int, str, str, str], QPixmap] = {}
_ICON_CACHE: dict[tuple[str, int, str, str, str], QIcon] = {}

# Live widget/action registries for instant automatic refresh on theme/accent changes
_LABEL_REGISTRY: "weakref.WeakSet[SkeuoIconLabel]" = weakref.WeakSet()
_BOUND_ICONS: list[tuple[weakref.ref, str, int, str]] = []


# Cohesive muted-luminous accent palette per icon: (dark_hex, light_hex)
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
    """Draw a lightened, modern soft-flat squircle backing with minimal depth."""
    rad = rect.width() * 0.25
    inset = max(1.0, rect.width() * 0.018)
    inner = rect.adjusted(inset, inset, -inset, -inset)

    if is_dark:
        # Lighter matte slate surface gently tinted with the icon's accent
        top_c = _mix(QColor("#2c3a4f"), accent, 0.17)
        bot_c = _mix(QColor("#222e40"), accent, 0.14)
        rim_c = _with_alpha(_mix(QColor("#4c6180"), accent, 0.34), 195)
        hi_c = QColor(255, 255, 255, 24)
    else:
        # Clean airy porcelain-tinted tile for Light theme
        top_c = _mix(QColor("#ffffff"), accent, 0.09)
        bot_c = _mix(QColor("#f1f5fa"), accent, 0.14)
        rim_c = _with_alpha(_mix(QColor("#cbd5e1"), accent, 0.30), 215)
        hi_c = QColor(255, 255, 255, 175)

    fill_grad = QLinearGradient(inner.topLeft(), inner.bottomLeft())
    fill_grad.setColorAt(0.0, top_c)
    fill_grad.setColorAt(1.0, bot_c)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(fill_grad))
    p.drawRoundedRect(inner, rad, rad)

    # Whisper-soft top hairline inside the squircle for minimal tactile crispness
    p.save()
    clip = QPainterPath()
    clip.addRoundedRect(inner, rad, rad)
    p.setClipPath(clip)
    p.setPen(QPen(hi_c, max(1.2, rect.width() * 0.022)))
    p.drawLine(
        QPointF(inner.left() + rad * 0.55, inner.top() + max(1.2, rect.width() * 0.014)),
        QPointF(inner.right() - rad * 0.55, inner.top() + max(1.2, rect.width() * 0.014)),
    )
    p.restore()

    # Clean uniform 1px border (no heavy dark bevel)
    p.setPen(QPen(rim_c, max(1.2, rect.width() * 0.024)))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(inner, rad, rad)


def _draw_glyph(
    p: QPainter,
    name: str,
    r: QRectF,
    accent: QColor,
    fg: QColor,
    soft_fill: QColor,
    is_dark: bool,
    on_accent: bool = False,
) -> None:
    """Draw the crisp duotone vector glyph inside bounding box r."""
    s = r.width()
    cx, cy = r.center().x(), r.center().y()
    sw = s * (0.088 if on_accent else 0.072)
    cap = Qt.PenCapStyle.RoundCap
    join = Qt.PenJoinStyle.RoundJoin

    # In on_accent mode (icons on solid primary buttons), everything uses crisp button ink
    ac = QColor(fg) if on_accent else QColor(accent)
    ac_soft = _with_alpha(fg, 44) if on_accent else soft_fill

    if name == "brand":
        # Crisp modern terminal prompt `> _`
        p.setPen(QPen(ac, sw * 1.15, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline(
            [
                QPointF(cx - s * 0.24, cy - s * 0.16),
                QPointF(cx - s * 0.04, cy),
                QPointF(cx - s * 0.24, cy + s * 0.16),
            ]
        )
        p.setPen(QPen(fg, sw * 1.15, Qt.PenStyle.SolidLine, cap, join))
        p.drawLine(QPointF(cx + s * 0.04, cy + s * 0.16), QPointF(cx + s * 0.25, cy + s * 0.16))

    elif name == "overview":
        # Clean 2x2 rounded bento dashboard grid
        gap = s * 0.075
        cell = s * 0.22
        rad = s * 0.055
        coords = [
            (cx - gap * 0.5 - cell, cy - gap * 0.5 - cell, True),
            (cx + gap * 0.5, cy - gap * 0.5 - cell, False),
            (cx - gap * 0.5 - cell, cy + gap * 0.5, False),
            (cx + gap * 0.5, cy + gap * 0.5, False),
        ]
        for x, y, primary in coords:
            box = QRectF(x, y, cell, cell)
            if primary:
                p.setPen(QPen(ac, sw * 0.78, Qt.PenStyle.SolidLine, cap, join))
                p.setBrush(_with_alpha(ac, 150 if is_dark else 130))
            else:
                p.setPen(QPen(fg, sw * 0.78, Qt.PenStyle.SolidLine, cap, join))
                p.setBrush(_with_alpha(fg, 32 if is_dark else 20))
            p.drawRoundedRect(box, rad, rad)

    elif name == "shots":
        # Viewfinder corners + crisp rounded capture lens
        m = s * 0.21
        arm = s * 0.14
        x1, y1, x2, y2 = r.left() + m, r.top() + m, r.right() - m, r.bottom() - m
        p.setPen(QPen(fg, sw, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline([QPointF(x1, y1 + arm), QPointF(x1, y1), QPointF(x1 + arm, y1)])
        p.drawPolyline([QPointF(x2 - arm, y1), QPointF(x2, y1), QPointF(x2, y1 + arm)])
        p.drawPolyline([QPointF(x1, y2 - arm), QPointF(x1, y2), QPointF(x1 + arm, y2)])
        p.drawPolyline([QPointF(x2 - arm, y2), QPointF(x2, y2), QPointF(x2, y2 - arm)])
        # Crisp luminous center lens ring
        p.setPen(QPen(ac, sw * 0.92))
        p.setBrush(ac_soft)
        p.drawEllipse(QPointF(cx, cy), s * 0.135, s * 0.135)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ac)
        p.drawEllipse(QPointF(cx, cy), s * 0.048, s * 0.048)

    elif name == "record":
        # Clean minimalist REC ring + luminous inner record dot
        p.setPen(QPen(fg, sw * 0.95))
        p.setBrush(_with_alpha(ac, 36) if not on_accent else Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), s * 0.275, s * 0.275)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ac)
        p.drawEllipse(QPointF(cx, cy), s * 0.145, s * 0.145)

    elif name == "video":
        # Clean rounded video frame with play triangle
        box = QRectF(cx - s * 0.29, cy - s * 0.21, s * 0.58, s * 0.42)
        p.setPen(QPen(fg, sw * 0.88, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(ac_soft)
        p.drawRoundedRect(box, s * 0.09, s * 0.09)
        tri = QPainterPath()
        tri.moveTo(cx - s * 0.06, cy - s * 0.095)
        tri.lineTo(cx + s * 0.115, cy)
        tri.lineTo(cx - s * 0.06, cy + s * 0.095)
        tri.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ac)
        p.drawPath(tri)

    elif name == "images":
        # Crisp rounded gallery frame with soft mountain + sun
        box = QRectF(cx - s * 0.27, cy - s * 0.23, s * 0.54, s * 0.46)
        p.setPen(QPen(fg, sw * 0.86, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(ac_soft)
        p.drawRoundedRect(box, s * 0.09, s * 0.09)
        # Mountain ridge
        mtn = QPainterPath()
        mtn.moveTo(box.left() + s * 0.06, box.bottom() - s * 0.06)
        mtn.lineTo(cx - s * 0.06, cy - s * 0.01)
        mtn.lineTo(cx + s * 0.03, cy + s * 0.08)
        mtn.lineTo(cx + s * 0.11, cy + s * 0.02)
        mtn.lineTo(box.right() - s * 0.06, box.bottom() - s * 0.06)
        mtn.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_with_alpha(ac, 200) if not on_accent else fg)
        p.drawPath(mtn)
        # Sun dot
        p.setBrush(fg if not on_accent else ac)
        p.drawEllipse(QPointF(cx + s * 0.115, cy - s * 0.095), s * 0.052, s * 0.052)

    elif name == "youtube":
        # Sleek rounded media play badge
        box = QRectF(cx - s * 0.29, cy - s * 0.205, s * 0.58, s * 0.41)
        if on_accent:
            p.setPen(QPen(fg, sw * 0.9, Qt.PenStyle.SolidLine, cap, join))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(box, s * 0.11, s * 0.11)
            play_col = fg
        else:
            p.setPen(QPen(ac, sw * 0.82))
            p.setBrush(_with_alpha(ac, 185 if is_dark else 220))
            p.drawRoundedRect(box, s * 0.11, s * 0.11)
            play_col = QColor("#ffffff")
        tri = QPainterPath()
        tri.moveTo(cx - s * 0.055, cy - s * 0.095)
        tri.lineTo(cx + s * 0.115, cy)
        tri.lineTo(cx - s * 0.055, cy + s * 0.095)
        tri.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(play_col)
        p.drawPath(tri)

    elif name == "mp3":
        # Clean beamed double eighth note
        x_l = cx - s * 0.13
        x_r = cx + s * 0.15
        y_l = cy + s * 0.16
        y_r = cy + s * 0.11
        top_l = cy - s * 0.17
        top_r = cy - s * 0.22
        p.setPen(QPen(fg, sw * 0.9, Qt.PenStyle.SolidLine, cap, join))
        p.drawLine(QPointF(x_l + s * 0.045, y_l), QPointF(x_l + s * 0.045, top_l))
        p.drawLine(QPointF(x_r + s * 0.045, y_r), QPointF(x_r + s * 0.045, top_r))
        # Angled beam
        p.setPen(QPen(ac, sw * 1.25, Qt.PenStyle.SolidLine, cap, join))
        p.drawLine(QPointF(x_l + s * 0.045, top_l), QPointF(x_r + s * 0.045, top_r))
        # Rounded noteheads
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ac)
        p.drawEllipse(QPointF(x_l, y_l), s * 0.082, s * 0.068)
        p.drawEllipse(QPointF(x_r, y_r), s * 0.082, s * 0.068)

    elif name == "trim":
        # Clean 5-bar audio waveform with bright center selection
        bars = [
            (-0.24, 0.11, False),
            (-0.12, 0.24, True),
            (0.00, 0.31, True),
            (0.12, 0.21, True),
            (0.24, 0.12, False),
        ]
        for dx, half_h, active in bars:
            col = ac if active else _with_alpha(fg, 170)
            p.setPen(QPen(col, sw * 1.05, Qt.PenStyle.SolidLine, cap))
            p.drawLine(QPointF(cx + dx * s, cy - half_h * s), QPointF(cx + dx * s, cy + half_h * s))

    elif name == "dev":
        # Crisp `</>` code symbols
        p.setPen(QPen(fg, sw * 0.95, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(Qt.BrushStyle.NoBrush)
        # `<`
        p.drawPolyline(
            [
                QPointF(cx - s * 0.16, cy - s * 0.14),
                QPointF(cx - s * 0.29, cy),
                QPointF(cx - s * 0.16, cy + s * 0.14),
            ]
        )
        # `>`
        p.drawPolyline(
            [
                QPointF(cx + s * 0.16, cy - s * 0.14),
                QPointF(cx + s * 0.29, cy),
                QPointF(cx + s * 0.16, cy + s * 0.14),
            ]
        )
        # `/` in luminous accent
        p.setPen(QPen(ac, sw * 0.98, Qt.PenStyle.SolidLine, cap))
        p.drawLine(QPointF(cx + s * 0.06, cy - s * 0.19), QPointF(cx - s * 0.06, cy + s * 0.19))

    elif name == "pipette":
        # Minimalist 45-deg eyedropper + bright droplet
        p.save()
        p.translate(cx, cy)
        p.rotate(-45)
        # Glass barrel
        barrel = QRectF(-s * 0.21, -s * 0.068, s * 0.27, s * 0.136)
        p.setPen(QPen(fg, sw * 0.78, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(ac_soft)
        p.drawRoundedRect(barrel, s * 0.04, s * 0.04)
        # Collar flange
        p.setPen(QPen(fg, sw * 0.95, Qt.PenStyle.SolidLine, cap))
        p.drawLine(QPointF(s * 0.075, -s * 0.115), QPointF(s * 0.075, s * 0.115))
        # Accent rubber bulb
        bulb = QRectF(s * 0.095, -s * 0.082, s * 0.16, s * 0.164)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ac)
        p.drawRoundedRect(bulb, s * 0.075, s * 0.075)
        # Pipette tip
        p.setPen(QPen(fg, sw * 0.82, Qt.PenStyle.SolidLine, cap))
        p.drawLine(QPointF(-s * 0.21, 0), QPointF(-s * 0.30, 0))
        p.restore()
        # Subtle color drop at bottom-left tip
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ac)
        p.drawEllipse(QPointF(cx - s * 0.25, cy + s * 0.25), s * 0.048, s * 0.048)

    elif name == "settings":
        # Clean minimalist 6-tooth gear
        p.setPen(QPen(fg, sw * 0.92, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(_with_alpha(ac, 42) if not on_accent else Qt.BrushStyle.NoBrush)
        outer_rad = s * 0.205
        p.drawEllipse(QPointF(cx, cy), outer_rad, outer_rad)
        # 6 evenly spaced teeth
        p.setPen(QPen(fg, sw * 1.15, Qt.PenStyle.SolidLine, cap))
        for deg in range(0, 360, 60):
            rad_a = math.radians(deg)
            p.drawLine(
                QPointF(cx + math.cos(rad_a) * (outer_rad + s * 0.01), cy + math.sin(rad_a) * (outer_rad + s * 0.01)),
                QPointF(cx + math.cos(rad_a) * (outer_rad + s * 0.085), cy + math.sin(rad_a) * (outer_rad + s * 0.085)),
            )
        # Inner accent dot
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ac if not on_accent else fg)
        p.drawEllipse(QPointF(cx, cy), s * 0.075, s * 0.075)

    elif name == "folder":
        # Clean modern soft-flat folder with tab
        path = QPainterPath()
        x1, y1 = cx - s * 0.28, cy - s * 0.21
        x2, y2 = cx + s * 0.28, cy + s * 0.22
        rad = s * 0.065
        tab_x = cx - s * 0.05
        tab_y = y1 + s * 0.08
        path.moveTo(x1 + rad, y1)
        path.lineTo(tab_x - s * 0.03, y1)
        path.lineTo(tab_x + s * 0.03, tab_y)
        path.lineTo(x2 - rad, tab_y)
        path.quadTo(x2, tab_y, x2, tab_y + rad)
        path.lineTo(x2, y2 - rad)
        path.quadTo(x2, y2, x2 - rad, y2)
        path.lineTo(x1 + rad, y2)
        path.quadTo(x1, y2, x1, y2 - rad)
        path.lineTo(x1, y1 + rad)
        path.quadTo(x1, y1, x1 + rad, y1)
        path.closeSubpath()

        p.setPen(QPen(ac if not on_accent else fg, sw * 0.85, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(_with_alpha(ac, 95 if is_dark else 75) if not on_accent else Qt.BrushStyle.NoBrush)
        p.drawPath(path)

    elif name == "tray":
        # Clean dock base + crisp downward arrow
        p.setPen(QPen(fg, sw * 0.9, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline(
            [
                QPointF(cx - s * 0.24, cy + s * 0.08),
                QPointF(cx - s * 0.24, cy + s * 0.22),
                QPointF(cx + s * 0.24, cy + s * 0.22),
                QPointF(cx + s * 0.24, cy + s * 0.08),
            ]
        )
        p.setPen(QPen(ac, sw * 0.95, Qt.PenStyle.SolidLine, cap, join))
        p.drawLine(QPointF(cx, cy - s * 0.23), QPointF(cx, cy + s * 0.09))
        p.drawPolyline(
            [
                QPointF(cx - s * 0.11, cy - s * 0.02),
                QPointF(cx, cy + s * 0.095),
                QPointF(cx + s * 0.11, cy - s * 0.02),
            ]
        )

    elif name == "area":
        # Crop viewfinder corners + translucent inner selection box
        m = s * 0.20
        arm = s * 0.145
        x1, y1, x2, y2 = r.left() + m, r.top() + m, r.right() - m, r.bottom() - m
        p.setPen(QPen(ac, sw * 0.95, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline([QPointF(x1, y1 + arm), QPointF(x1, y1), QPointF(x1 + arm, y1)])
        p.drawPolyline([QPointF(x2 - arm, y1), QPointF(x2, y1), QPointF(x2, y1 + arm)])
        p.drawPolyline([QPointF(x1, y2 - arm), QPointF(x1, y2), QPointF(x1 + arm, y2)])
        p.drawPolyline([QPointF(x2 - arm, y2), QPointF(x2, y2), QPointF(x2, y2 - arm)])
        inner = QRectF(x1 + s * 0.125, y1 + s * 0.125, (x2 - x1) - s * 0.25, (y2 - y1) - s * 0.25)
        p.setPen(QPen(fg, sw * 0.65))
        p.setBrush(ac_soft)
        p.drawRoundedRect(inner, s * 0.045, s * 0.045)

    elif name == "screen":
        # Sleek thin-bezel monitor + stand
        mon = QRectF(cx - s * 0.29, cy - s * 0.23, s * 0.58, s * 0.37)
        p.setPen(QPen(fg, sw * 0.86, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(ac_soft)
        p.drawRoundedRect(mon, s * 0.065, s * 0.065)
        p.setPen(QPen(ac, sw * 0.85, Qt.PenStyle.SolidLine, cap))
        p.drawLine(QPointF(cx, mon.bottom() + s * 0.025), QPointF(cx, cy + s * 0.24))
        p.drawLine(QPointF(cx - s * 0.14, cy + s * 0.24), QPointF(cx + s * 0.14, cy + s * 0.24))

    elif name == "edit":
        # Minimalist diagonal stylus pen
        p.save()
        p.translate(cx, cy)
        p.rotate(-45)
        body = QRectF(-s * 0.18, -s * 0.075, s * 0.36, s * 0.15)
        p.setPen(QPen(fg, sw * 0.8, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(ac_soft)
        p.drawRoundedRect(body, s * 0.04, s * 0.04)
        tip = QPainterPath()
        tip.moveTo(body.left(), body.top())
        tip.lineTo(body.left() - s * 0.13, 0)
        tip.lineTo(body.left(), body.bottom())
        tip.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ac)
        p.drawPath(tip)
        p.restore()

    elif name == "power":
        arc_r = QRectF(cx - s * 0.22, cy - s * 0.19, s * 0.44, s * 0.44)
        p.setPen(QPen(ac, sw * 0.95, Qt.PenStyle.SolidLine, cap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(arc_r, 130 * 16, 280 * 16)
        p.drawLine(QPointF(cx, cy - s * 0.26), QPointF(cx, cy - s * 0.02))

    elif name == "sun":
        p.setPen(QPen(ac, sw * 0.85))
        p.setBrush(_with_alpha(ac, 150 if is_dark else 120))
        p.drawEllipse(QPointF(cx, cy), s * 0.145, s * 0.145)
        p.setPen(QPen(ac, sw * 0.82, Qt.PenStyle.SolidLine, cap))
        for deg in range(0, 360, 45):
            rad_a = math.radians(deg)
            p.drawLine(
                QPointF(cx + math.cos(rad_a) * s * 0.235, cy + math.sin(rad_a) * s * 0.235),
                QPointF(cx + math.cos(rad_a) * s * 0.305, cy + math.sin(rad_a) * s * 0.305),
            )

    elif name == "moon":
        outer_c = QPainterPath()
        outer_c.addEllipse(QPointF(cx - s * 0.02, cy + s * 0.01), s * 0.24, s * 0.24)
        cut_c = QPainterPath()
        cut_c.addEllipse(QPointF(cx + s * 0.11, cy - s * 0.09), s * 0.21, s * 0.21)
        crescent = outer_c.subtracted(cut_c)
        p.setPen(QPen(ac, sw * 0.55))
        p.setBrush(_with_alpha(ac, 195 if is_dark else 210))
        p.drawPath(crescent)

    elif name == "refresh":
        arc_r = QRectF(cx - s * 0.21, cy - s * 0.21, s * 0.42, s * 0.42)
        p.setPen(QPen(fg, sw * 0.9, Qt.PenStyle.SolidLine, cap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(arc_r, 42 * 16, 272 * 16)
        arrow = QPainterPath()
        ax, ay = cx + s * 0.18, cy - s * 0.16
        arrow.moveTo(ax + s * 0.075, ay - s * 0.08)
        arrow.lineTo(ax + s * 0.075, ay + s * 0.08)
        arrow.lineTo(ax - s * 0.09, ay + s * 0.02)
        arrow.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ac)
        p.drawPath(arrow)

    elif name == "open_app":
        box = QRectF(cx - s * 0.23, cy - s * 0.20, s * 0.46, s * 0.40)
        p.setPen(QPen(fg, sw * 0.85, Qt.PenStyle.SolidLine, cap, join))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(box, s * 0.07, s * 0.07)
        p.setPen(QPen(ac, sw * 0.92, Qt.PenStyle.SolidLine, cap, join))
        p.drawLine(QPointF(cx - s * 0.06, cy + s * 0.07), QPointF(cx + s * 0.12, cy - s * 0.10))
        p.drawPolyline(
            [
                QPointF(cx + s * 0.00, cy - s * 0.10),
                QPointF(cx + s * 0.12, cy - s * 0.10),
                QPointF(cx + s * 0.12, cy + s * 0.02),
            ]
        )

    else:
        p.setPen(QPen(ac, sw))
        p.setBrush(ac_soft)
        p.drawEllipse(QPointF(cx, cy), s * 0.20, s * 0.20)


def _render_icon_pixmap(
    name: str,
    size: int,
    theme_name: str,
    accent_name: str,
    variant: str = "tile",
) -> QPixmap:
    """Render a 4x supersampled soft-flat luminous duotone icon pixmap."""
    t = get_theme(theme_name, accent_name)
    is_dark = bool(t["is_dark"])
    accent = _resolve_accent(name, t)

    hi = max(72, size * 4)
    img = QImage(hi, hi, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    if variant == "on_accent":
        # Clean bare glyph in primary-button ink color (no box inside colored button)
        pad = hi * 0.02
        r = QRectF(pad, pad, hi - pad * 2, hi - pad * 2)
        fg = QColor(t["on_accent"])
        _draw_glyph(p, name, r, fg, fg, _with_alpha(fg, 44), is_dark, on_accent=True)
    else:
        pad = hi * 0.025
        r = QRectF(pad, pad, hi - pad * 2, hi - pad * 2)
        _draw_soft_flat_tile(p, r, accent, is_dark)
        fg = QColor("#f1f5f9") if is_dark else QColor("#1e293b")
        soft_fill = _with_alpha(accent, 68 if is_dark else 42)
        _draw_glyph(p, name, r, accent, fg, soft_fill, is_dark, on_accent=False)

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
    """Return a crisp cached QPixmap for any WhiteKit soft-flat icon."""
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
    # Replace any existing binding for the same target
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
    """Fixed-size crisp soft-flat icon widget for headers, cards, and tray rows."""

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
