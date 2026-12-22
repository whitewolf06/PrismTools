"""Multi-monitor instant screen capture overlay and Legato-styled floating preview toast."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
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
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .config import make_unique_path, open_in_explorer, safe_is_file
from .i18n import tr
from .icons import bind_icon
from .styles import get_theme, load_legato_fonts


def format_screenshot_filename(
    naming: str = "screenshot_ymd",
    ext: str = "png",
    dt: Optional[datetime] = None,
) -> str:
    """Format a screenshot filename using the selected naming rule and extension."""
    now = dt or datetime.now()
    clean_ext = ext.lstrip(".").lower()
    if clean_ext not in ("png", "jpg", "jpeg"):
        clean_ext = "png"
    if naming == "ru_dmy":
        stem = f"Скрин_{now.strftime('%d.%m.%Y_%H-%M-%S')}"
    elif naming == "compact_ymd":
        stem = now.strftime("%Y-%m-%d_%H-%M-%S")
    else:
        stem = f"Screenshot_{now.strftime('%Y-%m-%d_%H-%M-%S')}"
    return f"{stem}.{clean_ext}"


def generate_screenshot_path(
    output_dir: str,
    ext: str = "png",
    naming: str = "screenshot_ymd",
) -> Path:
    """Create a clean timestamped unique screenshot path inside output_dir."""
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    filename = format_screenshot_filename(naming=naming, ext=ext)
    return make_unique_path(folder / filename)


def save_pixmap_to_folder(
    pixmap: QPixmap,
    output_dir: str,
    ext: str = "png",
    naming: str = "screenshot_ymd",
) -> Path:
    """Save pixmap immediately into output_dir and return the saved file path."""
    path = generate_screenshot_path(output_dir, ext=ext, naming=naming)
    fmt = "JPG" if ext.lower() in ("jpg", "jpeg") else "PNG"
    quality = 94 if fmt == "JPG" else -1
    if not pixmap.save(str(path), fmt, quality):
        raise OSError(f"Не удалось сохранить файл: {path}")
    return path


def copy_pixmap_to_clipboard(pixmap: QPixmap) -> None:
    """Copy a full-resolution screenshot image to the Windows clipboard immediately."""
    clipboard = QApplication.clipboard()
    clipboard.setImage(pixmap.toImage())


def capture_active_screen() -> tuple[QPixmap, QScreen]:
    """Capture the entire monitor currently under the mouse cursor."""
    screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
    assert screen is not None
    pm = screen.grabWindow(0)
    return pm, screen


def capture_all_screens() -> tuple[QPixmap, QScreen]:
    """Capture and stitch all connected monitors into a single QPixmap."""
    screens = QGuiApplication.screens()
    primary = QGuiApplication.primaryScreen()
    assert primary is not None
    if len(screens) <= 1:
        return primary.grabWindow(0), primary

    union = QRect()
    for s in screens:
        union = union.united(s.geometry())

    canvas = QPixmap(union.size())
    canvas.fill(QColor("#14141c"))
    p = QPainter(canvas)
    for s in screens:
        pm = s.grabWindow(0)
        geo = s.geometry()
        p.drawPixmap(
            QRect(geo.x() - union.x(), geo.y() - union.y(), geo.width(), geo.height()),
            pm,
        )
    p.end()
    return canvas, primary


class _SingleScreenOverlay(QWidget):
    """Frameless frozen-desktop overlay for one monitor."""

    selection_finished = Signal(QPixmap, QScreen)
    cancel_requested = Signal()
    interaction_started = Signal(object)  # self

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
        self._theme = get_theme(theme_name, accent_name)
        self._origin: Optional[QPoint] = None
        self._current: Optional[QPoint] = None
        self._hover_pos: Optional[QPoint] = None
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

    def _selection_rect(self) -> QRect:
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
            # Double-click captures the entire monitor immediately
            self._dragging = False
            self.selection_finished.emit(self.snapshot, self.screen_obj)
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position().toPoint()
        self._hover_pos = pos
        if self._dragging:
            self._current = pos
        self.update()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            self._current = event.position().toPoint()
            rect = self._selection_rect()
            if rect.width() >= 6 and rect.height() >= 6:
                dpr = self.snapshot.devicePixelRatio() or 1.0
                src_rect = QRect(
                    int(round(rect.x() * dpr)),
                    int(round(rect.y() * dpr)),
                    int(round(rect.width() * dpr)),
                    int(round(rect.height() * dpr)),
                ).intersected(self.snapshot.rect())
                cropped = self.snapshot.copy(src_rect)
                cropped.setDevicePixelRatio(1.0)
                self.selection_finished.emit(cropped, self.screen_obj)
            else:
                # Tiny accidental click -> reset selection so user can drag again
                self._origin = None
                self._current = None
                self.update()
            event.accept()

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()

        # Draw frozen screen snapshot
        p.drawPixmap(QRect(0, 0, w, h), self.snapshot)

        # Dimmed overlay veil
        veil = QColor(14, 14, 24, 128)
        sel = self._selection_rect()

        if sel.isValid() and sel.width() > 1 and sel.height() > 1:
            # Paint veil around selection leaving inside 100% sharp and bright
            p.fillRect(0, 0, w, sel.top(), veil)
            p.fillRect(0, sel.bottom() + 1, w, h - sel.bottom() - 1, veil)
            p.fillRect(0, sel.top(), sel.left(), sel.height(), veil)
            p.fillRect(sel.right() + 1, sel.top(), w - sel.right() - 1, sel.height(), veil)

            accent = QColor(self._theme["accent"])
            p.setPen(QPen(accent, 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(sel).adjusted(0.5, 0.5, -0.5, -0.5))

            # Crisp corner markers
            p.setBrush(QColor("#ffffff"))
            p.setPen(QPen(accent, 1.5))
            r = 4.0
            for cx, cy in (
                (sel.left(), sel.top()),
                (sel.right(), sel.top()),
                (sel.left(), sel.bottom()),
                (sel.right(), sel.bottom()),
            ):
                p.drawEllipse(QPointF(cx, cy), r, r)

            # Live dimension pill
            dpr = self.snapshot.devicePixelRatio() or 1.0
            pw = int(round(sel.width() * dpr))
            ph = int(round(sel.height() * dpr))
            dim_text = f"{pw} × {ph} px"
            font = QFont(load_legato_fonts(), 9, QFont.Weight.DemiBold)
            p.setFont(font)
            fm = p.fontMetrics()
            pill_w = fm.horizontalAdvance(dim_text) + 18
            pill_h = 24
            pill_x = max(8, min(sel.left(), w - pill_w - 8))
            pill_y = sel.top() - pill_h - 8 if sel.top() > pill_h + 14 else sel.bottom() + 8
            if pill_y + pill_h > h - 8:
                pill_y = sel.top() + 8

            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(20, 20, 28, 232))
            p.drawRoundedRect(QRectF(pill_x, pill_y, pill_w, pill_h), 6.0, 6.0)
            p.setPen(QColor("#ebe9ef"))
            p.drawText(
                QRectF(pill_x, pill_y, pill_w, pill_h),
                Qt.AlignmentFlag.AlignCenter,
                dim_text,
            )
        else:
            p.fillRect(0, 0, w, h, veil)

            # Subtle crosshair alignment guides
            if self._hover_pos is not None:
                guide_col = QColor(self._theme["accent"])
                guide_col.setAlpha(140)
                guide_pen = QPen(guide_col, 1.0, Qt.PenStyle.DashLine)
                p.setPen(guide_pen)
                p.drawLine(self._hover_pos.x(), 0, self._hover_pos.x(), h)
                p.drawLine(0, self._hover_pos.y(), w, self._hover_pos.y())

            # Instruction pill on the monitor currently holding the cursor
            if self.geometry().contains(QCursor.pos()):
                hint = tr("Выделите область мышью  •  Двойной клик — весь экран  •  Esc — отмена")
                font = QFont(load_legato_fonts(), 10, QFont.Weight.Medium)
                p.setFont(font)
                fm = p.fontMetrics()
                bw = fm.horizontalAdvance(hint) + 32
                bh = 36
                bx = (w - bw) // 2
                by = 28
                p.setPen(QPen(QColor("#3e3d4c"), 1.0))
                p.setBrush(QColor(20, 20, 28, 235))
                p.drawRoundedRect(QRectF(bx, by, bw, bh), 9.0, 9.0)
                p.setPen(QColor("#ebe9ef"))
                p.drawText(QRectF(bx, by, bw, bh), Qt.AlignmentFlag.AlignCenter, hint)

        p.end()


class MultiScreenAreaCapture(QWidget):
    """Coordinate frozen overlays across all connected monitors for instant area capture."""

    captured = Signal(QPixmap, QScreen)
    cancelled = Signal()

    def __init__(
        self,
        theme_name: str = "dark",
        accent_name: str = "mint",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._theme_name = theme_name
        self._accent_name = accent_name
        self._overlays: list[_SingleScreenOverlay] = []
        self._active = False

    def start(self) -> None:
        if self._active:
            return
        self._active = True
        self._overlays.clear()

        screens = QGuiApplication.screens()
        cursor_pos = QCursor.pos()
        focus_overlay: Optional[_SingleScreenOverlay] = None

        # Grab all screens BEFORE showing overlays so overlays never appear in screenshots!
        snapshots: list[tuple[QScreen, QPixmap]] = [(s, s.grabWindow(0)) for s in screens]

        for screen, snap in snapshots:
            ov = _SingleScreenOverlay(
                screen,
                snap,
                theme_name=self._theme_name,
                accent_name=self._accent_name,
            )
            ov.selection_finished.connect(self._on_selected)
            ov.cancel_requested.connect(self._on_cancelled)
            ov.interaction_started.connect(self._on_interaction_started)
            self._overlays.append(ov)
            if screen.geometry().contains(cursor_pos):
                focus_overlay = ov

        for ov in self._overlays:
            ov.show()

        target = focus_overlay or (self._overlays[0] if self._overlays else None)
        if target is not None:
            target.raise_()
            target.activateWindow()

    def _on_interaction_started(self, active_ov: _SingleScreenOverlay) -> None:
        for ov in self._overlays:
            if ov is not active_ov:
                ov._origin = None
                ov._current = None
                ov._dragging = False
                ov.update()

    def _cleanup(self) -> None:
        self._active = False
        for ov in self._overlays:
            ov.hide()
            ov.deleteLater()
        self._overlays.clear()

    def _on_selected(self, pixmap: QPixmap, screen: QScreen) -> None:
        self._cleanup()
        self.captured.emit(pixmap, screen)

    def _on_cancelled(self) -> None:
        self._cleanup()
        self.cancelled.emit()


class _ClickableThumbLabel(QLabel):
    clicked = Signal()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class ScreenshotToast(QWidget):
    """Instant custom Legato bottom-right floating notification replacing sluggish Windows toast."""

    edit_requested = Signal(QPixmap, str)  # pixmap, saved_path
    saved_to_disk = Signal(str, QPixmap)  # saved_path, pixmap

    _AUTO_CLOSE_MS = 7500

    def __init__(
        self,
        pixmap: QPixmap,
        output_dir: str,
        theme_name: str = "dark",
        accent_name: str = "mint",
        file_format: str = "png",
        naming: str = "screenshot_ymd",
        saved_path: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._pixmap = pixmap
        self._output_dir = output_dir
        self._theme_name = theme_name
        self._accent_name = accent_name
        self._file_format = file_format
        self._naming = naming
        self._saved_path = saved_path
        self._hovered = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)

        self._build_ui()
        self._apply_theme_style()

        self._close_timer = QTimer(self)
        self._close_timer.setSingleShot(True)
        self._close_timer.timeout.connect(self.close)
        self._close_timer.start(self._AUTO_CLOSE_MS)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)

        self.card = QFrame()
        self.card.setObjectName("ToastCard")
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 75))
        self.card.setGraphicsEffect(shadow)

        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)

        # Header row: status + size + close button
        top = QHBoxLayout()
        top.setSpacing(8)

        self.status_lbl = QLabel(
            "Сохранено и скопировано ✓" if self._saved_path else "Скопировано в буфер ✓"
        )
        self.status_lbl.setObjectName("ToastStatus")
        self.status_lbl.setWordWrap(True)
        top.addWidget(self.status_lbl, 1)

        dim_lbl = QLabel(f"{self._pixmap.width()} × {self._pixmap.height()}")
        dim_lbl.setObjectName("ToastMeta")
        top.addWidget(dim_lbl)

        close_btn = QPushButton()
        bind_icon(close_btn, "close", 16, "action")
        close_btn.setAccessibleName("Закрыть")
        close_btn.setObjectName("ToastClose")
        close_btn.setFixedSize(24, 24)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.close)
        top.addWidget(close_btn)
        layout.addLayout(top)

        # Clickable thumbnail preview
        self.thumb = _ClickableThumbLabel()
        self.thumb.setObjectName("ToastThumb")
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb.setCursor(Qt.CursorShape.PointingHandCursor)
        self.thumb.setToolTip("Нажмите, чтобы сразу открыть редактор")
        scaled = self._pixmap.scaled(
            320,
            152,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.thumb.setPixmap(scaled)
        self.thumb.setMinimumHeight(min(156, max(72, scaled.height() + 12)))
        self.thumb.clicked.connect(self._on_edit_clicked)
        layout.addWidget(self.thumb)

        # Action buttons row
        btns = QHBoxLayout()
        btns.setSpacing(8)

        self.edit_btn = QPushButton("Редактировать")
        self.edit_btn.setObjectName("PrimaryButton")
        self.edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_btn.clicked.connect(self._on_edit_clicked)
        btns.addWidget(self.edit_btn, stretch=1)

        self.save_btn = QPushButton("В папке" if self._saved_path else "Сохранить")
        self.save_btn.setObjectName("SoftButton")
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self._on_save_clicked)
        btns.addWidget(self.save_btn)

        self.copy_btn = QPushButton("Копия")
        self.copy_btn.setObjectName("SmallButton")
        self.copy_btn.setToolTip("Скопировать в буфер обмена ещё раз")
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.clicked.connect(self._on_copy_clicked)
        btns.addWidget(self.copy_btn)
        layout.addLayout(btns)

        outer.addWidget(self.card)
        self.setFixedWidth(388)

    def _apply_theme_style(self) -> None:
        t = get_theme(self._theme_name, self._accent_name)
        font = load_legato_fonts()
        self.setStyleSheet(
            f"""
            QWidget {{
                font-family: "{font}", "Segoe UI", Arial, sans-serif;
            }}
            QFrame#ToastCard {{
                background-color: {t["sidebar_bg"]};
                border: 1px solid {t["border_2"]};
                border-radius: 13px;
            }}
            QLabel#ToastStatus {{
                color: {t["ok_text"]};
                font-size: 13px;
                font-weight: 600;
                background: transparent;
            }}
            QLabel#ToastMeta {{
                color: {t["text_2"]};
                font-size: 11.5px;
                background: {t["bg_soft"]};
                border: 1px solid {t["border"]};
                border-radius: 5px;
                padding: 2px 6px;
            }}
            QLabel#ToastThumb {{
                background-color: {t["bg_page"]};
                border: 1px solid {t["border"]};
                border-radius: 8px;
                padding: 4px;
            }}
            QLabel#ToastThumb:hover {{
                border-color: {t["accent"]};
            }}
            QPushButton#ToastClose {{
                background: transparent;
                border: none;
                border-radius: 5px;
                color: {t["text_2"]};
                font-size: 12px;
                padding: 0px;
            }}
            QPushButton#ToastClose:hover {{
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
        self._hovered = True
        self._close_timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._close_timer.start(3500)
        super().leaveEvent(event)

    def _on_edit_clicked(self) -> None:
        self._close_timer.stop()
        self.edit_requested.emit(self._pixmap, self._saved_path)
        self.close()

    def _on_save_clicked(self) -> None:
        if self._saved_path:
            if not safe_is_file(self._saved_path):
                self.status_lbl.setText("Файл скриншота не найден на диске.")
                self._saved_path = ""
                self.save_btn.setText("Сохранить")
            elif open_in_explorer(self._saved_path, select_file=True):
                self.close()
            else:
                self.status_lbl.setText("Папка недоступна")
            return
        try:
            saved = save_pixmap_to_folder(
                self._pixmap,
                self._output_dir,
                ext=self._file_format,
                naming=self._naming,
            )
            self._saved_path = str(saved)
            self.status_lbl.setText("Сохранено в папку ✓")
            self.save_btn.setText("В папке")
            self.saved_to_disk.emit(self._saved_path, self._pixmap)
        except Exception as exc:
            self.status_lbl.setText(f"Ошибка сохранения: {exc}")

    def _on_copy_clicked(self) -> None:
        copy_pixmap_to_clipboard(self._pixmap)
        self.status_lbl.setText("Скопировано в буфер ✓")
