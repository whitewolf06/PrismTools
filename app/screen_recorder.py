"""Fast multi-monitor screen region recorder (MP4 & palette-optimized GIF via bundled FFmpeg gdigrab)."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QPoint, QPointF, QRect, QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
    QScreen,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .config import (
    find_ffmpeg,
    get_subprocess_flags,
    kill_process_tree,
    make_unique_path,
)
from .errors import translate_ffmpeg_error
from .i18n import tr
from .styles import get_theme, load_legato_fonts
from .wasapi_capture import WasapiStreamRecorder, get_microphone_label

WDA_EXCLUDEFROMCAPTURE = 0x00000011


def exclude_window_from_capture(widget: QWidget) -> None:
    """Hide a floating overlay/HUD window from Windows screen capture (Win10 2004+ / Win11)."""
    if sys.platform != "win32":
        return
    try:
        hwnd = int(widget.winId())
        ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
    except Exception:
        pass


def get_monitor_physical_rect(screen: QScreen) -> QRect:
    """Return physical pixel rect of a QScreen on Windows for accurate FFmpeg gdigrab offsets."""
    geo = screen.geometry()
    dpr = screen.devicePixelRatio() or 1.0
    fallback = QRect(
        int(round(geo.x() * dpr)),
        int(round(geo.y() * dpr)),
        int(round(geo.width() * dpr)),
        int(round(geo.height() * dpr)),
    )
    if sys.platform != "win32":
        return fallback

    try:
        class RECT(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long),
                ("top", ctypes.c_long),
                ("right", ctypes.c_long),
                ("bottom", ctypes.c_long),
            ]

        class MONITORINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", ctypes.c_ulong),
                ("rcMonitor", RECT),
                ("rcWork", RECT),
                ("dwFlags", ctypes.c_ulong),
            ]

        user32 = ctypes.windll.user32
        # Probe physical point near the center of this screen
        # Note: in PerMonitorV2 Qt6, QScreen.geometry().topLeft() can already be physical or logical;
        # enumerate all monitors and match the closest size/origin cleanly.
        monitors: list[QRect] = []
        MONITORENUMPROC = ctypes.WINFUNCTYPE(
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.POINTER(RECT),
            ctypes.c_longlong,
        )

        def _cb(_hmon, _hdc, lprect, _lparam) -> int:
            r = lprect.contents
            monitors.append(QRect(r.left, r.top, r.right - r.left, r.bottom - r.top))
            return 1

        user32.EnumDisplayMonitors(0, 0, MONITORENUMPROC(_cb), 0)
        if not monitors:
            return fallback

        exp_w = int(round(geo.width() * dpr))
        exp_h = int(round(geo.height() * dpr))

        # Exact size + closest origin match
        best = None
        best_dist = 10**12
        for mr in monitors:
            if abs(mr.width() - exp_w) <= 2 and abs(mr.height() - exp_h) <= 2:
                d1 = abs(mr.x() - geo.x()) + abs(mr.y() - geo.y())
                d2 = abs(mr.x() - int(round(geo.x() * dpr))) + abs(mr.y() - int(round(geo.y() * dpr)))
                dist = min(d1, d2)
                if dist < best_dist:
                    best_dist = dist
                    best = mr
        if best is not None:
            return best
    except Exception:
        pass
    return fallback


def compute_even_capture_rect(local_rect: QRect, screen: QScreen) -> QRect:
    """Convert a logical rect on `screen` to clamped even-dimension physical pixels for libx264/gdigrab."""
    mon_phys = get_monitor_physical_rect(screen)
    dpr = screen.devicePixelRatio() or 1.0

    px = mon_phys.x() + int(round(local_rect.x() * dpr))
    py = mon_phys.y() + int(round(local_rect.y() * dpr))
    pw = int(round(local_rect.width() * dpr))
    ph = int(round(local_rect.height() * dpr))

    # Clamp inside monitor physical bounds
    px = max(mon_phys.x(), min(px, mon_phys.right() - 16))
    py = max(mon_phys.y(), min(py, mon_phys.bottom() - 16))
    max_w = mon_phys.x() + mon_phys.width() - px
    max_h = mon_phys.y() + mon_phys.height() - py
    pw = max(16, min(pw, max_w))
    ph = max(16, min(ph, max_h))

    # libx264 yuv420p requires even dimensions
    pw = max(16, (pw // 2) * 2)
    ph = max(16, (ph // 2) * 2)
    return QRect(px, py, pw, ph)


def generate_recording_path(output_dir: str, fmt: str = "mp4") -> Path:
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    ext = "gif" if fmt.lower() == "gif" else "mp4"
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    return make_unique_path(folder / f"Record_{stamp}.{ext}")


# ---------------------------------------------------------------------------
# Multi-monitor region selector for Screen Recording
# ---------------------------------------------------------------------------
class _RecordRegionOverlay(QWidget):
    """Frozen single-monitor selector returning logical rect & physical capture rect."""

    region_picked = Signal(QRect, QRect, QScreen)  # physical_rect, logical_global_rect, screen
    cancel_requested = Signal()
    interaction_started = Signal(object)

    def __init__(
        self,
        screen: QScreen,
        snapshot: QPixmap,
        fmt: str = "mp4",
        fps: int = 30,
        theme_name: str = "dark",
        accent_name: str = "mint",
    ) -> None:
        super().__init__(None)
        self.screen_obj = screen
        self.snapshot = snapshot
        self._fmt = fmt.upper()
        self._fps = fps
        self._theme = get_theme(theme_name, accent_name)
        self._origin: Optional[QPoint] = None
        self._current: Optional[QPoint] = None
        self._dragging = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self.setGeometry(screen.geometry())

    def _sel_rect(self) -> QRect:
        if self._origin is None or self._current is None:
            return QRect()
        return QRect(self._origin, self._current).normalized()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.cancel_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self.cancel_requested.emit()
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            self._origin = pos
            self._current = pos
            self._dragging = True
            self.interaction_started.emit(self)
            self.update()
            event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            local_full = QRect(0, 0, self.width(), self.height())
            phys = compute_even_capture_rect(local_full, self.screen_obj)
            glob_log = self.screen_obj.geometry()
            self.region_picked.emit(phys, glob_log, self.screen_obj)
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging:
            self._current = event.position().toPoint()
            self.update()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            self._current = event.position().toPoint()
            rect = self._sel_rect()
            if rect.width() >= 24 and rect.height() >= 24:
                phys = compute_even_capture_rect(rect, self.screen_obj)
                sg = self.screen_obj.geometry()
                glob_log = QRect(sg.x() + rect.x(), sg.y() + rect.y(), rect.width(), rect.height())
                self.region_picked.emit(phys, glob_log, self.screen_obj)
            else:
                self._origin = None
                self._current = None
                self.update()
            event.accept()

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        p.drawPixmap(QRect(0, 0, w, h), self.snapshot)

        veil = QColor(12, 14, 22, 134)
        sel = self._sel_rect()
        rec_col = QColor("#fb7185")

        if sel.isValid() and sel.width() > 1 and sel.height() > 1:
            p.fillRect(0, 0, w, sel.top(), veil)
            p.fillRect(0, sel.bottom() + 1, w, h - sel.bottom() - 1, veil)
            p.fillRect(0, sel.top(), sel.left(), sel.height(), veil)
            p.fillRect(sel.right() + 1, sel.top(), w - sel.right() - 1, sel.height(), veil)

            p.setPen(QPen(rec_col, 2.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(sel).adjusted(0.5, 0.5, -0.5, -0.5))

            p.setBrush(QColor("#ffffff"))
            p.setPen(QPen(rec_col, 1.5))
            for cx, cy in (
                (sel.left(), sel.top()),
                (sel.right(), sel.top()),
                (sel.left(), sel.bottom()),
                (sel.right(), sel.bottom()),
            ):
                p.drawEllipse(QPointF(cx, cy), 4.0, 4.0)

            phys = compute_even_capture_rect(sel, self.screen_obj)
            badge = f"● REC {self._fmt} · {phys.width()} × {phys.height()}"
            f = QFont(load_legato_fonts(), 9, QFont.Weight.DemiBold)
            p.setFont(f)
            fm = p.fontMetrics()
            bw = fm.horizontalAdvance(badge) + 20
            bh = 26
            bx = max(8, min(sel.left(), w - bw - 8))
            by = sel.top() - bh - 8 if sel.top() >= bh + 12 else sel.top() + 8
            p.setPen(QPen(QColor("#fb7185"), 1.0))
            p.setBrush(QColor(15, 20, 29, 232))
            p.drawRoundedRect(QRectF(bx, by, bw, bh), 7.0, 7.0)
            p.setPen(QColor("#f8fafc"))
            p.drawText(QRectF(bx, by, bw, bh), Qt.AlignmentFlag.AlignCenter, badge)
        else:
            p.fillRect(0, 0, w, h, veil)
            hint = tr(
                f"Выделите область для записи ({self._fmt}, {self._fps} fps)  ·  "
                "Двойной клик — весь экран  ·  Старт после подтверждения  ·  Esc / ПКМ — отмена"
            )
            f = QFont(load_legato_fonts(), 10, QFont.Weight.Medium)
            p.setFont(f)
            fm = p.fontMetrics()
            hw = min(w - 32, fm.horizontalAdvance(hint) + 32)
            hh = 38
            hx = (w - hw) // 2
            hy = 28
            p.setPen(QPen(QColor(self._theme["border_2"]), 1.0))
            p.setBrush(QColor(15, 20, 29, 236))
            p.drawRoundedRect(QRectF(hx, hy, hw, hh), 10.0, 10.0)
            p.setPen(QColor("#f8fafc"))
            p.drawText(QRectF(hx, hy, hw, hh), Qt.AlignmentFlag.AlignCenter, hint)
        p.end()


class MultiScreenRecordSelector(QObject):
    """Spawns synchronized frozen region-selection overlays across all monitors."""

    selected = Signal(QRect, QRect, QScreen)  # physical_rect, logical_global_rect, screen
    cancelled = Signal()

    def __init__(
        self,
        fmt: str = "mp4",
        fps: int = 30,
        theme_name: str = "dark",
        accent_name: str = "mint",
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._fmt = fmt
        self._fps = fps
        self._theme_name = theme_name
        self._accent_name = accent_name
        self._overlays: list[_RecordRegionOverlay] = []
        self._done = False

    def start(self) -> None:
        screens = QGuiApplication.screens()
        if not screens:
            self.cancelled.emit()
            return
        cursor_screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        active_overlay: Optional[_RecordRegionOverlay] = None
        for scr in screens:
            snap = scr.grabWindow(0)
            ov = _RecordRegionOverlay(
                scr,
                snap,
                fmt=self._fmt,
                fps=self._fps,
                theme_name=self._theme_name,
                accent_name=self._accent_name,
            )
            ov.region_picked.connect(self._on_picked)
            ov.cancel_requested.connect(self._on_cancelled)
            ov.interaction_started.connect(self._on_interaction)
            self._overlays.append(ov)
            if scr == cursor_screen:
                active_overlay = ov

        for ov in self._overlays:
            ov.show()
            ov.setGeometry(ov.screen_obj.geometry())
            ov.raise_()
        if active_overlay is not None:
            active_overlay.activateWindow()
            active_overlay.setFocus()

    def _on_interaction(self, active: _RecordRegionOverlay) -> None:
        for ov in self._overlays:
            if ov is not active:
                ov._origin = None
                ov._current = None
                ov._dragging = False
                ov.update()

    def _close_all(self) -> None:
        for ov in self._overlays:
            ov.hide()
            ov.deleteLater()
        self._overlays.clear()

    def _on_picked(self, phys_rect: QRect, log_rect: QRect, screen: QScreen) -> None:
        if self._done:
            return
        self._done = True
        self._close_all()
        self.selected.emit(phys_rect, log_rect, screen)

    def _on_cancelled(self) -> None:
        if self._done:
            return
        self._done = True
        self._close_all()
        self.cancelled.emit()


# ---------------------------------------------------------------------------
# Click-through recording outline frame (sits outside the recorded region)
# ---------------------------------------------------------------------------
class RecordingBorderOverlay(QWidget):
    """Thin click-through outline surrounding the capture rectangle (accent when armed, crimson when recording)."""

    def __init__(self, logical_rect: QRect, accent_hex: str = "#38bdf8") -> None:
        super().__init__(None)
        self._pad = 4
        self._accent_hex = accent_hex
        self._recording = False
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setGeometry(
            logical_rect.adjusted(-self._pad, -self._pad, self._pad, self._pad)
        )

    def set_recording(self, recording: bool) -> None:
        self._recording = recording
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        exclude_window_from_capture(self)

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        col = QColor("#fb7185") if self._recording else QColor(self._accent_hex)
        pen = QPen(col, 2.0, Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(1.5, 1.5, self.width() - 3.0, self.height() - 3.0))
        p.end()


# ---------------------------------------------------------------------------
# Compact Floating Recorder Control Pill (Armed Confirm -> Active Recording)
# ---------------------------------------------------------------------------
class FloatingRecorderBar(QWidget):
    """Draggable always-on-top recorder HUD with pre-start audio/format confirmation (excluded from capture)."""

    start_requested = Signal(str, bool, bool)  # fmt, rec_system, rec_mic
    options_changed = Signal(str, bool, bool)  # fmt, rec_system, rec_mic
    stop_requested = Signal()
    cancel_requested = Signal()

    def __init__(
        self,
        fmt: str,
        fps: int,
        dims_text: str,
        rec_system: bool = True,
        rec_mic: bool = False,
        mic_label: str = "Системный по умолчанию",
        theme_name: str = "dark",
        accent_name: str = "mint",
    ) -> None:
        super().__init__(None)
        self._theme = get_theme(theme_name, accent_name)
        self._fmt = "gif" if fmt.lower() == "gif" else "mp4"
        self._fps = fps
        self._dims_text = dims_text
        self._mic_label = mic_label
        self._armed = True
        self._drag_offset: Optional[QPoint] = None
        self._started_at = time.monotonic()
        self._blink_on = True

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)

        self.card = QFrame()
        self.card.setObjectName("RecHudCard")
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 130))
        self.card.setGraphicsEffect(shadow)

        lay = QHBoxLayout(self.card)
        lay.setContentsMargins(12, 8, 10, 8)
        lay.setSpacing(8)

        # Status dot + timer/ready label
        self.dot_lbl = QLabel("●")
        self.dot_lbl.setStyleSheet(f"color: {self._theme['accent']}; font-size: 12px; background: transparent;")
        lay.addWidget(self.dot_lbl)

        self.timer_lbl = QLabel(dims_text)
        self.timer_lbl.setStyleSheet(
            f"color: {self._theme['text']}; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 12.5px; font-weight: 600; background: transparent;"
        )
        lay.addWidget(self.timer_lbl)

        # ---- Pre-start confirmation controls (visible while armed) ----
        self.armed_wrap = QWidget()
        self.armed_wrap.setObjectName("RecSubWrap")
        al = QHBoxLayout(self.armed_wrap)
        al.setContentsMargins(2, 0, 2, 0)
        al.setSpacing(6)

        self.fmt_btn = QPushButton(self._fmt.upper())
        self.fmt_btn.setObjectName("RecTogglePill")
        self.fmt_btn.setToolTip("Переключить формат записи: MP4 / GIF")
        self.fmt_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fmt_btn.clicked.connect(self._toggle_fmt)
        al.addWidget(self.fmt_btn)

        self.sys_btn = QPushButton("Звук ПК")
        self.sys_btn.setObjectName("RecTogglePill")
        self.sys_btn.setCheckable(True)
        self.sys_btn.setChecked(rec_system)
        self.sys_btn.setToolTip("Записывать системный звук компьютера (WASAPI Loopback)")
        self.sys_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sys_btn.toggled.connect(self._emit_options)
        al.addWidget(self.sys_btn)

        self.mic_btn = QPushButton("Микрофон")
        self.mic_btn.setObjectName("RecTogglePill")
        self.mic_btn.setCheckable(True)
        self.mic_btn.setChecked(rec_mic)
        self.mic_btn.setToolTip(f"Записывать микрофон: {mic_label}")
        self.mic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mic_btn.toggled.connect(self._emit_options)
        al.addWidget(self.mic_btn)

        self.start_btn = QPushButton("● Начать")
        self.start_btn.setObjectName("RecStartBtn")
        self.start_btn.setToolTip("Подтвердить параметры и начать запись экрана")
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_btn.clicked.connect(self.trigger_start)
        al.addWidget(self.start_btn)
        lay.addWidget(self.armed_wrap)

        # ---- Active recording controls (hidden until started) ----
        self.live_wrap = QWidget()
        self.live_wrap.setObjectName("RecSubWrap")
        ll = QHBoxLayout(self.live_wrap)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(8)

        self.meta_lbl = QLabel("")
        self.meta_lbl.setStyleSheet(
            f"color: {self._theme['text_2']}; font-size: 11.5px; background: transparent;"
        )
        ll.addWidget(self.meta_lbl)

        self.stop_btn = QPushButton("■ Стоп")
        self.stop_btn.setObjectName("RecStopBtn")
        self.stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_btn.clicked.connect(self.stop_requested.emit)
        ll.addWidget(self.stop_btn)
        self.live_wrap.setVisible(False)
        lay.addWidget(self.live_wrap)

        # Cancel / Close button (shared across armed & active)
        self.cancel_btn = QPushButton("✕")
        self.cancel_btn.setObjectName("RecCancelBtn")
        self.cancel_btn.setFixedSize(28, 28)
        self.cancel_btn.setToolTip("Отменить (Esc)")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.cancel_requested.emit)
        lay.addWidget(self.cancel_btn)

        outer.addWidget(self.card)
        self._apply_style()
        self._sync_audio_enabled()

        # Timer runs ONLY while actively recording (0% idle CPU while armed or stopped)
        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(500)
        self._tick_timer.timeout.connect(self._on_tick)

    def _apply_style(self) -> None:
        t = self._theme
        font = load_legato_fonts()
        self.setStyleSheet(
            f"""
            QWidget {{ font-family: "{font}", "Segoe UI", Arial, sans-serif; }}
            QFrame#RecHudCard {{
                background-color: {t["sidebar_bg"]};
                border: 1px solid {t["border_2"]};
                border-radius: 12px;
            }}
            QWidget#RecSubWrap {{
                background: transparent;
            }}
            QPushButton#RecTogglePill {{
                background-color: {t["bg_raised"]};
                color: {t["text_2"]};
                border: 1px solid {t["border"]};
                border-radius: 7px;
                padding: 4px 10px;
                font-size: 12px;
                font-weight: 500;
            }}
            QPushButton#RecTogglePill:hover {{
                background-color: {t["bg_soft"]};
                color: {t["text"]};
                border-color: {t["border_2"]};
            }}
            QPushButton#RecTogglePill:checked {{
                background-color: {t["accent_soft"]};
                color: {t["accent"]};
                border: 1px solid {t["accent_border"]};
                font-weight: 600;
            }}
            QPushButton#RecTogglePill:disabled {{
                background-color: {t["disabled_bg"]};
                color: {t["text_3"]};
                border: 1px solid {t["border"]};
            }}
            QPushButton#RecStartBtn, QPushButton#RecStopBtn {{
                background-color: #e11d48;
                color: #ffffff;
                border: 1px solid #f43f5e;
                border-radius: 8px;
                padding: 5px 13px;
                font-size: 12.5px;
                font-weight: 700;
            }}
            QPushButton#RecStartBtn:hover, QPushButton#RecStopBtn:hover {{
                background-color: #f43f5e;
            }}
            QPushButton#RecCancelBtn {{
                background: transparent;
                color: {t["text_2"]};
                border: 1px solid {t["border"]};
                border-radius: 8px;
                font-size: 12px;
                padding: 0px;
            }}
            QPushButton#RecCancelBtn:hover {{
                background: {t["bg_hover"]};
                color: {t["text"]};
            }}
            """
        )

    def is_armed(self) -> bool:
        return self._armed

    def _toggle_fmt(self) -> None:
        self._fmt = "gif" if self._fmt == "mp4" else "mp4"
        self.fmt_btn.setText(self._fmt.upper())
        self._sync_audio_enabled()
        self._emit_options()

    def _sync_audio_enabled(self) -> None:
        is_mp4 = self._fmt == "mp4"
        self.sys_btn.setEnabled(is_mp4)
        self.mic_btn.setEnabled(is_mp4)
        if not is_mp4:
            self.sys_btn.setToolTip("Формат GIF не поддерживает запись звука")
            self.mic_btn.setToolTip("Формат GIF не поддерживает запись звука")
        else:
            self.sys_btn.setToolTip("Записывать системный звук компьютера (WASAPI Loopback)")
            self.mic_btn.setToolTip(f"Записывать микрофон: {self._mic_label}")

    def _emit_options(self, *_args) -> None:
        self.options_changed.emit(self._fmt, self.sys_btn.isChecked(), self.mic_btn.isChecked())

    def trigger_start(self) -> None:
        if not self._armed:
            return
        self._armed = False
        rec_sys = self.sys_btn.isChecked() if self._fmt == "mp4" else False
        rec_mic = self.mic_btn.isChecked() if self._fmt == "mp4" else False
        self.enter_recording_mode(rec_sys, rec_mic)
        self.start_requested.emit(self._fmt, rec_sys, rec_mic)

    def enter_recording_mode(self, rec_sys: bool, rec_mic: bool) -> None:
        self._armed = False
        self.armed_wrap.setVisible(False)
        self.live_wrap.setVisible(True)
        self.dot_lbl.setStyleSheet("color: #fb7185; font-size: 13px; background: transparent;")
        self.timer_lbl.setText("00:00")
        self.timer_lbl.setStyleSheet(
            f"color: {self._theme['text']}; font-family: 'Cascadia Mono', Consolas, monospace; "
            "font-size: 14px; font-weight: 700; background: transparent;"
        )

        audio_parts: list[str] = []
        if rec_sys:
            audio_parts.append("ПК")
        if rec_mic:
            audio_parts.append("Мик")
        audio_tag = f" · Звук: {'+'.join(audio_parts)}" if audio_parts else ""
        eff_fps = min(15, self._fps) if self._fmt == "gif" else self._fps
        self.meta_lbl.setText(f"{self._fmt.upper()} · {eff_fps}fps{audio_tag}")
        self.cancel_btn.setToolTip("Отменить запись без сохранения")
        self.adjustSize()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        exclude_window_from_capture(self)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self._armed and event.key() == Qt.Key.Key_Escape:
            self.cancel_requested.emit()
            event.accept()
            return
        if self._armed and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.trigger_start()
            event.accept()
            return
        super().keyPressEvent(event)

    def start_clock(self) -> None:
        self._started_at = time.monotonic()
        self._tick_timer.start()

    def set_finalizing(self, message: str = "Финализация…") -> None:
        self._tick_timer.stop()
        self.dot_lbl.setStyleSheet(f"color: {self._theme['accent']}; font-size: 13px; background: transparent;")
        self.meta_lbl.setText(message)
        self.stop_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        self.adjustSize()

    def position_near_rect(self, logical_rect: QRect, screen: QScreen) -> None:
        self.adjustSize()
        avail = screen.availableGeometry()
        bw, bh = self.width(), self.height()
        x = logical_rect.center().x() - bw // 2
        y = logical_rect.bottom() + 10
        if y + bh > avail.bottom():
            y = logical_rect.top() - bh - 10
        if y < avail.top():
            y = avail.bottom() - bh - 12
        x = max(avail.left() + 6, min(x, avail.right() - bw - 6))
        self.move(x, y)

    def _on_tick(self) -> None:
        elapsed = max(0, int(time.monotonic() - self._started_at))
        mins, secs = divmod(elapsed, 60)
        self.timer_lbl.setText(f"{mins:02d}:{secs:02d}")
        self._blink_on = not self._blink_on
        col = "#fb7185" if self._blink_on else "#7f1d1d"
        self.dot_lbl.setStyleSheet(f"color: {col}; font-size: 13px; background: transparent;")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._tick_timer.stop()
        super().closeEvent(event)


# ---------------------------------------------------------------------------
# Background FFmpeg + WASAPI Screen Recording Worker (MP4+Audio or GIF)
# ---------------------------------------------------------------------------
class ScreenRecordWorker(QThread):
    """Captures screen video via FFmpeg gdigrab + optional Windows WASAPI system/mic audio, muxing cleanly."""

    recording_started = Signal()
    status_changed = Signal(str)
    log_line = Signal(str)
    finished_recording = Signal(bool, str, str, float)  # success, message, output_path, duration_sec

    def __init__(
        self,
        phys_rect: QRect,
        output_dir: str,
        fmt: str = "mp4",
        fps: int = 30,
        draw_mouse: bool = True,
        record_system_audio: bool = False,
        record_mic: bool = False,
        mic_device: str = "default",
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self.phys_rect = QRect(phys_rect)
        self.output_dir = output_dir
        self.fmt = "gif" if fmt.lower() == "gif" else "mp4"
        self.fps = min(20, max(10, fps)) if self.fmt == "gif" else max(10, min(60, fps))
        self.draw_mouse = draw_mouse
        self.record_system_audio = bool(record_system_audio) and self.fmt == "mp4"
        self.record_mic = bool(record_mic) and self.fmt == "mp4"
        self.mic_device = mic_device or "default"

        self._stop_event = threading.Event()
        self._cancel_event = threading.Event()
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None

    def stop_recording(self) -> None:
        """Gracefully finalize recording by sending 'q' to FFmpeg stdin."""
        self._stop_event.set()
        with self._lock:
            proc = self._proc
        if proc is not None and proc.poll() is None:
            try:
                if proc.stdin is not None:
                    proc.stdin.write("q\n")
                    proc.stdin.flush()
            except Exception:
                kill_process_tree(proc)

    def cancel_recording(self) -> None:
        """Abort recording immediately and discard partial output."""
        self._cancel_event.set()
        self._stop_event.set()
        with self._lock:
            proc = self._proc
        if proc is not None and proc.poll() is None:
            kill_process_tree(proc)

    @staticmethod
    def _make_temp_file(suffix: str) -> Path:
        import os

        fd, tmp_name = tempfile.mkstemp(prefix="whitekit_rec_", suffix=suffix)
        try:
            os.close(fd)
        except OSError:
            pass
        return Path(tmp_name)

    def run(self) -> None:
        ffmpeg_path = find_ffmpeg()
        if not ffmpeg_path:
            self.finished_recording.emit(
                False,
                "Не найден FFmpeg (bin/ffmpeg.exe). Проверьте папку bin/.",
                "",
                0.0,
            )
            return

        try:
            final_path = generate_recording_path(self.output_dir, self.fmt)
        except Exception as exc:
            self.finished_recording.emit(
                False,
                f"Не удалось подготовить папку сохранения: {exc}",
                "",
                0.0,
            )
            return

        needs_post_stage = self.fmt == "gif" or self.record_system_audio or self.record_mic
        temp_mp4: Optional[Path] = self._make_temp_file(".mp4") if needs_post_stage else None
        sys_wav: Optional[Path] = self._make_temp_file("_sys.wav") if self.record_system_audio else None
        mic_wav: Optional[Path] = self._make_temp_file("_mic.wav") if self.record_mic else None
        capture_target = temp_mp4 if temp_mp4 is not None else final_path

        sys_rec: Optional[WasapiStreamRecorder] = None
        mic_rec: Optional[WasapiStreamRecorder] = None

        r = self.phys_rect
        cmd = [
            str(ffmpeg_path),
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "gdigrab",
            "-framerate",
            str(self.fps),
            "-draw_mouse",
            "1" if self.draw_mouse else "0",
            "-offset_x",
            str(r.x()),
            "-offset_y",
            str(r.y()),
            "-video_size",
            f"{r.width()}x{r.height()}",
            "-i",
            "desktop",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast" if self.fmt == "gif" else "veryfast",
            "-crf",
            "18" if self.fmt == "gif" else "22",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(capture_target),
        ]
        self.log_line.emit(f"$ {' '.join(cmd)}")

        started_t = time.monotonic()
        stderr_lines: list[str] = []
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=get_subprocess_flags(),
            )
            with self._lock:
                self._proc = proc

            # Start WASAPI audio stream(s) aligned with video start clock
            started_t = time.monotonic()
            if sys_wav is not None:
                sys_rec = WasapiStreamRecorder(sys_wav, loopback=True)
                if sys_rec.start(shared_start_t=started_t):
                    self.log_line.emit("[WASAPI] Запись системного звука (Loopback) активна.")
                else:
                    self.log_line.emit(f"[WASAPI] Системный звук недоступен: {sys_rec.error}")
                    sys_rec = None

            if mic_wav is not None:
                mic_rec = WasapiStreamRecorder(mic_wav, loopback=False, device_id=self.mic_device)
                if mic_rec.start(shared_start_t=started_t):
                    self.log_line.emit(
                        f"[WASAPI] Запись микрофона активна ({get_microphone_label(self.mic_device)})."
                    )
                else:
                    self.log_line.emit(f"[WASAPI] Микрофон недоступен: {mic_rec.error}")
                    mic_rec = None

            self.recording_started.emit()

            def _drain_stderr() -> None:
                assert proc.stderr is not None
                for ln in proc.stderr:
                    s = ln.strip()
                    if s:
                        stderr_lines.append(s)
                        self.log_line.emit(s)

            t_err = threading.Thread(target=_drain_stderr, daemon=True)
            t_err.start()

            while proc.poll() is None:
                if self._stop_event.wait(timeout=0.15):
                    try:
                        proc.wait(timeout=5.0)
                    except subprocess.TimeoutExpired:
                        kill_process_tree(proc)
                    break

            t_err.join(timeout=1.5)
            ret = proc.returncode
        except Exception as exc:
            if sys_rec:
                sys_rec.stop()
            if mic_rec:
                mic_rec.stop()
            self._cleanup_files(temp_mp4, sys_wav, mic_wav, final_path if self.fmt == "mp4" else None)
            self.finished_recording.emit(False, f"Ошибка запуска записи: {exc}", "", 0.0)
            return
        finally:
            with self._lock:
                self._proc = None

        has_sys_wav = bool(sys_rec and sys_rec.stop() and sys_wav and sys_wav.is_file())
        has_mic_wav = bool(mic_rec and mic_rec.stop() and mic_wav and mic_wav.is_file())
        duration = max(0.1, time.monotonic() - started_t)

        if self._cancel_event.is_set():
            self._cleanup_files(temp_mp4, sys_wav, mic_wav, final_path)
            self.finished_recording.emit(False, "Запись отменена.", "", duration)
            return

        if not capture_target.is_file() or capture_target.stat().st_size == 0:
            self._cleanup_files(temp_mp4, sys_wav, mic_wav, final_path)
            err = translate_ffmpeg_error("\n".join(stderr_lines))
            self.finished_recording.emit(False, err or f"Запись завершилась с кодом {ret}.", "", duration)
            return

        # Stage 2A: Convert captured MP4 into palette-optimized crisp GIF
        if self.fmt == "gif" and temp_mp4 is not None:
            self.status_changed.emit("Сборка оптимизированного GIF…")
            gif_vf = (
                f"fps={self.fps},scale='min(960,iw)':-1:flags=lanczos,"
                "split[s0][s1];[s0]palettegen=max_colors=128:stats_mode=diff[p];"
                "[s1][p]paletteuse=dither=bayer:bayer_scale=3"
            )
            gif_cmd = [
                str(ffmpeg_path),
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(temp_mp4),
                "-vf",
                gif_vf,
                str(final_path),
            ]
            ok_gif = self._run_post_ffmpeg(gif_cmd)
            self._cleanup_files(temp_mp4, sys_wav, mic_wav)
            if not ok_gif or not final_path.is_file():
                self._cleanup_files(final_path)
                self.finished_recording.emit(False, "Не удалось собрать GIF-файл.", "", duration)
                return

        # Stage 2B: Fast stream-copy mux of captured MP4 + WASAPI audio track(s)
        elif self.fmt == "mp4" and temp_mp4 is not None:
            if has_sys_wav and has_mic_wav and sys_wav is not None and mic_wav is not None:
                self.status_changed.emit("Сведение видео, звука ПК и микрофона…")
                mux_cmd = [
                    str(ffmpeg_path),
                    "-y",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-i",
                    str(temp_mp4),
                    "-i",
                    str(sys_wav),
                    "-i",
                    str(mic_wav),
                    "-filter_complex",
                    (
                        "[1:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.85[a1];"
                        "[2:a]aresample=48000,aformat=channel_layouts=stereo,volume=1.15[a2];"
                        "[a1][a2]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0[aout]"
                    ),
                    "-map",
                    "0:v:0",
                    "-map",
                    "[aout]",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-shortest",
                    "-movflags",
                    "+faststart",
                    str(final_path),
                ]
                ok_mux = self._run_post_ffmpeg(mux_cmd)
            elif (has_sys_wav and sys_wav is not None) or (has_mic_wav and mic_wav is not None):
                audio_src = sys_wav if has_sys_wav else mic_wav
                self.status_changed.emit("Сведение звука и видео…")
                mux_cmd = [
                    str(ffmpeg_path),
                    "-y",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-i",
                    str(temp_mp4),
                    "-i",
                    str(audio_src),
                    "-map",
                    "0:v:0",
                    "-map",
                    "1:a:0",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "160k",
                    "-ac",
                    "2",
                    "-ar",
                    "48000",
                    "-shortest",
                    "-movflags",
                    "+faststart",
                    str(final_path),
                ]
                ok_mux = self._run_post_ffmpeg(mux_cmd)
            else:
                # Audio streams were unavailable — salvage clean video seamlessly
                try:
                    import shutil

                    shutil.move(str(temp_mp4), str(final_path))
                    temp_mp4 = None
                    ok_mux = True
                except OSError:
                    ok_mux = False

            self._cleanup_files(temp_mp4, sys_wav, mic_wav)
            if not ok_mux or not final_path.is_file():
                self._cleanup_files(final_path)
                self.finished_recording.emit(False, "Не удалось свести видео и звук.", "", duration)
                return

        audio_note = ""
        if has_sys_wav and has_mic_wav:
            audio_note = " (звук ПК + микрофон)"
        elif has_sys_wav:
            audio_note = " (звук ПК)"
        elif has_mic_wav:
            audio_note = " (микрофон)"

        self.finished_recording.emit(
            True,
            f"Запись сохранена{audio_note}: {final_path.name}",
            str(final_path),
            duration,
        )

    def _run_post_ffmpeg(self, cmd: list[str]) -> bool:
        self.log_line.emit(f"$ {' '.join(cmd)}")
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=get_subprocess_flags(),
            )
            with self._lock:
                self._proc = proc
            _, err = proc.communicate(timeout=180)
            if err and err.strip():
                self.log_line.emit(err.strip())
            return not self._cancel_event.is_set() and proc.returncode == 0
        except Exception as exc:
            self.log_line.emit(f"[ОШИБКА] {exc}")
            return False
        finally:
            with self._lock:
                self._proc = None

    @staticmethod
    def _cleanup_files(*paths: Optional[Path]) -> None:
        for path in paths:
            if path is not None:
                try:
                    if path.is_file():
                        path.unlink()
                except OSError:
                    pass
