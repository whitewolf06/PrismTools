"""Multi-monitor instant Color Picker with 11x11 pixel magnifier loupe and quick-copy toast."""

from __future__ import annotations

import colorsys
from typing import Optional

from PySide6.QtCore import QObject, QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
    QScreen,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .i18n import tr
from .icons import bind_icon
from .styles import get_theme, load_legato_fonts


def format_color_formats(color: QColor) -> dict[str, str]:
    """Return CSS-ready HEX, RGB, and HSL strings for a QColor."""
    r, g, b = color.red(), color.green(), color.blue()
    hex_str = f"#{r:02x}{g:02x}{b:02x}"
    rgb_str = f"rgb({r}, {g}, {b})"

    h, l_val, s_val = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    h_deg = int(round(h * 360.0)) % 360
    s_pct = int(round(s_val * 100.0))
    l_pct = int(round(l_val * 100.0))
    hsl_str = f"hsl({h_deg}, {s_pct}%, {l_pct}%)"

    return {"hex": hex_str, "rgb": rgb_str, "hsl": hsl_str}


class _SingleScreenColorOverlay(QWidget):
    """Frameless frozen-desktop overlay with live 11x11 pixel magnifier loupe."""

    color_picked = Signal(QColor, str, QScreen)  # color, copied_format ("hex"|"rgb"), screen
    cancel_requested = Signal()

    _GRID_HALF = 5  # 11x11 pixels around cursor
    _CELL_PX = 12   # 132x132 loupe pixel grid

    def __init__(
        self,
        screen: QScreen,
        snapshot: QPixmap,
        theme_name: str = "dark",
        accent_name: str = "mint",
    ) -> None:
        super().__init__(None)
        self.screen_obj = screen
        self.snapshot = snapshot
        self._image: QImage = snapshot.toImage()
        self._theme = get_theme(theme_name, accent_name)
        self._hover_pos: Optional[QPoint] = None
        self._current_color = QColor("#000000")

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self.setGeometry(screen.geometry())

        # Seed initial cursor position if cursor is on this screen
        cur = QCursor.pos()
        if screen.geometry().contains(cur):
            local = cur - screen.geometry().topLeft()
            self._hover_pos = local
            self._current_color = self._sample_color(local)

    def _to_img_xy(self, pos: QPoint) -> tuple[int, int]:
        dpr = self.snapshot.devicePixelRatio() or 1.0
        ix = max(0, min(self._image.width() - 1, int(round(pos.x() * dpr))))
        iy = max(0, min(self._image.height() - 1, int(round(pos.y() * dpr))))
        return ix, iy

    def _sample_color(self, pos: QPoint) -> QColor:
        if self._image.isNull():
            return QColor("#000000")
        ix, iy = self._to_img_xy(pos)
        return self._image.pixelColor(ix, iy)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.cancel_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position().toPoint()
        self._hover_pos = pos
        self._current_color = self._sample_color(pos)
        self.update()
        event.accept()

    def leaveEvent(self, event) -> None:
        self._hover_pos = None
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self.cancel_requested.emit()
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            col = self._sample_color(pos)
            fmt = "rgb" if (event.modifiers() & Qt.KeyboardModifier.ShiftModifier) else "hex"
            self.color_picked.emit(col, fmt, self.screen_obj)
            event.accept()

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()

        # Draw frozen desktop snapshot 1:1
        p.drawPixmap(QRect(0, 0, w, h), self.snapshot)

        # Top hint pill on screen currently containing cursor
        if self.geometry().contains(QCursor.pos()):
            hint = tr("ЛКМ — копировать HEX  •  Shift + ЛКМ — RGB  •  ПКМ / Esc — отмена")
            font = QFont(load_legato_fonts(), 10, QFont.Weight.Medium)
            p.setFont(font)
            fm = p.fontMetrics()
            bw = fm.horizontalAdvance(hint) + 32
            bh = 34
            bx = (w - bw) // 2
            by = 22
            p.setPen(QPen(QColor("#374355"), 1.0))
            p.setBrush(QColor(15, 20, 27, 236))
            p.drawRoundedRect(QRectF(bx, by, bw, bh), 9.0, 9.0)
            p.setPen(QColor("#edf2f7"))
            p.drawText(QRectF(bx, by, bw, bh), Qt.AlignmentFlag.AlignCenter, hint)

        if self._hover_pos is None or self._image.isNull():
            p.end()
            return

        # Render 11x11 pixel magnifier loupe card near cursor
        grid_cells = self._GRID_HALF * 2 + 1
        grid_px = grid_cells * self._CELL_PX  # 132
        card_w = grid_px + 20
        card_h = grid_px + 74

        cx, cy = self._hover_pos.x(), self._hover_pos.y()
        offset = 24
        lx = cx + offset if (cx + offset + card_w < w - 10) else (cx - offset - card_w)
        ly = cy + offset if (cy + offset + card_h < h - 10) else (cy - offset - card_h)
        lx = max(10, min(w - card_w - 10, lx))
        ly = max(10, min(h - card_h - 10, ly))

        card_rect = QRectF(lx, ly, card_w, card_h)
        p.setPen(QPen(QColor(self._theme["accent"]), 1.5))
        p.setBrush(QColor(15, 20, 27, 242))
        p.drawRoundedRect(card_rect, 12.0, 12.0)

        # Magnified 11x11 pixel grid
        gx = lx + 10
        gy = ly + 10
        grid_rect = QRectF(gx, gy, grid_px, grid_px)
        clip = QPainterPath()
        clip.addRoundedRect(grid_rect, 8.0, 8.0)
        p.save()
        p.setClipPath(clip)

        ix, iy = self._to_img_xy(self._hover_pos)
        iw, ih = self._image.width(), self._image.height()
        cell = self._CELL_PX
        for dy in range(-self._GRID_HALF, self._GRID_HALF + 1):
            for dx in range(-self._GRID_HALF, self._GRID_HALF + 1):
                sx = max(0, min(iw - 1, ix + dx))
                sy = max(0, min(ih - 1, iy + dy))
                px_col = self._image.pixelColor(sx, sy)
                rx = gx + (dx + self._GRID_HALF) * cell
                ry = gy + (dy + self._GRID_HALF) * cell
                p.fillRect(QRectF(rx, ry, cell, cell), px_col)

        # Subtle pixel grid lines
        p.setPen(QPen(QColor(255, 255, 255, 32), 0.7))
        for i in range(1, grid_cells):
            p.drawLine(QRectF(gx + i * cell, gy, 0, grid_px).topLeft(), QRectF(gx + i * cell, gy, 0, grid_px).bottomLeft())
            p.drawLine(QRectF(gx, gy + i * cell, grid_px, 0).topLeft(), QRectF(gx, gy + i * cell, grid_px, 0).topRight())

        # Highlight exact center pixel under crosshair
        center_r = QRectF(
            gx + self._GRID_HALF * cell,
            gy + self._GRID_HALF * cell,
            cell,
            cell,
        )
        p.setPen(QPen(QColor("#000000"), 2.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(center_r)
        p.setPen(QPen(QColor("#ffffff"), 1.3))
        p.drawRect(center_r.adjusted(0.6, 0.6, -0.6, -0.6))
        p.restore()

        p.setPen(QPen(QColor("#374355"), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(grid_rect, 8.0, 8.0)

        # Color swatch + HEX & RGB readouts
        fmts = format_color_formats(self._current_color)
        info_y = gy + grid_px + 10
        sw_rect = QRectF(gx, info_y, 38, 38)
        p.setPen(QPen(QColor(255, 255, 255, 110), 1.2))
        p.setBrush(self._current_color)
        p.drawRoundedRect(sw_rect, 8.0, 8.0)

        tx = gx + 46
        p.setPen(QColor("#edf2f7"))
        p.setFont(QFont("Cascadia Mono", 10, QFont.Weight.Bold))
        p.drawText(QRectF(tx, info_y, grid_px - 46, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, fmts["hex"].upper())

        p.setPen(QColor("#94a3b8"))
        p.setFont(QFont("Cascadia Mono", 8))
        p.drawText(
            QRectF(tx, info_y + 20, grid_px - 46, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"{self._current_color.red()}, {self._current_color.green()}, {self._current_color.blue()}",
        )

        p.end()


class MultiScreenColorPicker(QObject):
    """Coordinate frozen color-picker overlays across all connected monitors."""

    picked = Signal(QColor, str, QScreen)
    cancelled = Signal()

    def __init__(
        self,
        theme_name: str = "dark",
        accent_name: str = "mint",
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._theme_name = theme_name
        self._accent_name = accent_name
        self._overlays: list[_SingleScreenColorOverlay] = []
        self._active = False

    def start(self) -> None:
        if self._active:
            return
        self._active = True
        self._overlays.clear()

        screens = QGuiApplication.screens()
        cursor_pos = QCursor.pos()
        focus_overlay: Optional[_SingleScreenColorOverlay] = None

        snapshots = [(s, s.grabWindow(0)) for s in screens]
        for screen, snap in snapshots:
            ov = _SingleScreenColorOverlay(
                screen,
                snap,
                theme_name=self._theme_name,
                accent_name=self._accent_name,
            )
            ov.color_picked.connect(self._on_picked)
            ov.cancel_requested.connect(self._on_cancelled)
            self._overlays.append(ov)
            if screen.geometry().contains(cursor_pos):
                focus_overlay = ov

        for ov in self._overlays:
            ov.show()

        target = focus_overlay or (self._overlays[0] if self._overlays else None)
        if target is not None:
            target.raise_()
            target.activateWindow()

    def _cleanup(self) -> None:
        self._active = False
        for ov in self._overlays:
            ov.hide()
            ov.deleteLater()
        self._overlays.clear()

    def _on_picked(self, color: QColor, fmt: str, screen: QScreen) -> None:
        self._cleanup()
        self.picked.emit(color, fmt, screen)

    def _on_cancelled(self) -> None:
        self._cleanup()
        self.cancelled.emit()


class ColorPickedToast(QWidget):
    """Instant bottom-right floating notification showing picked color with 1-click HEX/RGB/HSL copy."""

    _AUTO_CLOSE_MS = 5500

    def __init__(
        self,
        color: QColor,
        initial_format: str = "hex",
        theme_name: str = "dark",
        accent_name: str = "mint",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._color = color
        self._formats = format_color_formats(color)
        self._theme_name = theme_name
        self._accent_name = accent_name

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)

        self._build_ui(initial_format)
        self._apply_theme_style()

        self._close_timer = QTimer(self)
        self._close_timer.setSingleShot(True)
        self._close_timer.timeout.connect(self.close)
        self._close_timer.start(self._AUTO_CLOSE_MS)

    def _build_ui(self, initial_format: str) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)

        self.card = QFrame()
        self.card.setObjectName("ColorToastCard")
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 90))
        self.card.setGraphicsEffect(shadow)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(10)

        swatch = QFrame()
        swatch.setFixedSize(40, 40)
        swatch.setStyleSheet(
            f"background-color: {self._formats['hex']}; "
            "border: 1.5px solid rgba(255, 255, 255, 0.35); border-radius: 9px;"
        )
        top.addWidget(swatch)

        info_v = QVBoxLayout()
        info_v.setSpacing(5)
        self.status_lbl = QLabel("Цвет скопирован ✓")
        self.status_lbl.setObjectName("ColorToastStatus")
        info_v.addWidget(self.status_lbl)

        val_text = self._formats.get(initial_format, self._formats["hex"])
        self.value_lbl = QLabel(val_text)
        self.value_lbl.setObjectName("ColorToastValue")
        info_v.addWidget(self.value_lbl)
        top.addLayout(info_v, stretch=1)

        close_btn = QPushButton()
        bind_icon(close_btn, "close", 16, "action")
        close_btn.setAccessibleName("Закрыть")
        close_btn.setObjectName("ColorToastClose")
        close_btn.setFixedSize(24, 24)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.close)
        top.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignTop)
        lay.addLayout(top)

        btns = QHBoxLayout()
        btns.setSpacing(6)
        for key, title in (("hex", "HEX"), ("rgb", "RGB"), ("hsl", "HSL")):
            b = QPushButton(title)
            b.setObjectName("SoftSmallButton" if key == initial_format else "SmallButton")
            b.setToolTip(f"Скопировать {self._formats[key]}")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, k=key: self._copy_format(k))
            btns.addWidget(b, stretch=1)
        lay.addLayout(btns)

        outer.addWidget(self.card)
        self.setFixedWidth(332)

    def _copy_format(self, key: str) -> None:
        val = self._formats[key]
        QApplication.clipboard().setText(val)
        self.value_lbl.setText(val)
        self.status_lbl.setText(f"Скопирован {key.upper()} ✓")

    def _apply_theme_style(self) -> None:
        t = get_theme(self._theme_name, self._accent_name)
        font = load_legato_fonts()
        self.setStyleSheet(
            f"""
            QWidget {{
                font-family: "{font}", "Segoe UI", Arial, sans-serif;
            }}
            QFrame#ColorToastCard {{
                background-color: {t["sidebar_bg"]};
                border: 1px solid {t["border_2"]};
                border-radius: 13px;
            }}
            QLabel#ColorToastStatus {{
                color: {t["ok_text"]};
                font-size: 12.5px;
                font-weight: 600;
                background: transparent;
            }}
            QLabel#ColorToastValue {{
                color: {t["text"]};
                font-family: "Cascadia Mono", Consolas, monospace;
                font-size: 13.5px;
                font-weight: 700;
                background: transparent;
            }}
            QPushButton#ColorToastClose {{
                background: transparent;
                border: none;
                border-radius: 5px;
                color: {t["text_2"]};
                font-size: 12px;
                padding: 0px;
            }}
            QPushButton#ColorToastClose:hover {{
                background: {t["bg_soft"]};
                color: {t["text"]};
            }}
            """
        )

    def show_on_screen(self, screen: Optional[QScreen] = None) -> None:
        target = screen or QGuiApplication.primaryScreen()
        self.adjustSize()
        if target is not None:
            avail = target.availableGeometry()
            margin = 16
            x = avail.right() - self.width() - margin + 10
            y = avail.bottom() - self.height() - margin + 10
            self.move(x, y)
        self.show()
        self.raise_()

    def enterEvent(self, event) -> None:
        self._close_timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._close_timer.start(2500)
        super().leaveEvent(event)
