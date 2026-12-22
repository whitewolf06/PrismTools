"""Fast Legato-styled screenshot annotation editor for instant editing, copying, and saving."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
    QPolygonF,
    QShortcut,
    QShowEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .config import get_assets_dir, open_in_explorer, safe_is_dir, safe_is_file
from .i18n import tr
from .icons import bind_icon
from .screenshot_capture import (
    copy_pixmap_to_clipboard,
    generate_screenshot_path,
    save_pixmap_to_folder,
)
from .styles import (
    set_banner,
    apply_windows_titlebar_theme,
    get_app_stylesheet,
    get_theme,
    load_legato_fonts,
    make_divider,
)

EDITOR_COLORS: list[tuple[str, str]] = [
    ("#e11d48", "Красный"),
    ("#f59e0b", "Янтарный"),
    ("#16a34a", "Зелёный"),
    ("#343289", "Индиго"),
    ("#2563eb", "Синий"),
    ("#ffffff", "Белый"),
    ("#14141c", "Чёрный"),
]

THICKNESS_PRESETS: list[tuple[str, float]] = [
    ("S", 2.5),
    ("M", 4.5),
    ("L", 8.0),
]

DEFAULT_TOOL = "pen"
TOOL_DEFS: list[tuple[str, str, str, str]] = [
    ("arrow", "Стрелка", "Стрелка (1) — Shift фиксирует угол", "1"),
    ("rect", "Рамка", "Прямоугольник (2)", "2"),
    ("highlight", "Маркер", "Полупрозрачный маркер (3) — Shift рисует ровно", "3"),
    ("pen", "Карандаш", "Свободное рисование (4)", "4"),
    ("text", "Текст", "Добавить подпись (5)", "5"),
    ("blur", "Размытие", "Скрыть личные данные мозаикой (6)", "6"),
    ("crop", "Обрезка", "Обрезать скриншот (7)", "7"),
]


@dataclass
class AnnotationItem:
    kind: str  # "arrow" | "rect" | "highlight" | "pen" | "text" | "blur"
    color: str
    width: float
    start: QPointF = field(default_factory=QPointF)
    end: QPointF = field(default_factory=QPointF)
    points: list[QPointF] = field(default_factory=list)
    text: str = ""


def _snap_point(origin: QPointF, target: QPointF) -> QPointF:
    """Snap target to horizontal, vertical, or 45-degree angle from origin."""
    dx = target.x() - origin.x()
    dy = target.y() - origin.y()
    dist = math.hypot(dx, dy)
    if dist < 1.0:
        return target
    angle = round(math.atan2(dy, dx) / (math.pi / 4.0)) * (math.pi / 4.0)
    return QPointF(origin.x() + dist * math.cos(angle), origin.y() + dist * math.sin(angle))


def _paint_annotation(
    p: QPainter,
    item: AnnotationItem,
    base_pixmap: QPixmap,
    font_family: str,
) -> None:
    """Render one vector/mosaic annotation in image pixel coordinates."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    if item.kind == "blur":
        rect = QRectF(item.start, item.end).normalized().toAlignedRect()
        rect = rect.intersected(base_pixmap.rect())
        if rect.width() >= 2 and rect.height() >= 2:
            block = max(7, int(round(item.width * 2.2)))
            sub = base_pixmap.copy(rect)
            small_w = max(2, rect.width() // block)
            small_h = max(2, rect.height() // block)
            # Smooth average downsample + nearest-neighbor upsample = true visible mosaic blocks
            tiny = sub.scaled(
                small_w,
                small_h,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
            p.drawPixmap(rect, tiny)
            p.setPen(QPen(QColor(100, 110, 130, 80), 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(rect)
        p.restore()
        return

    color = QColor(item.color)

    if item.kind == "rect":
        rect = QRectF(item.start, item.end).normalized()
        pen = QPen(color, item.width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, 3.0, 3.0)

    elif item.kind == "arrow":
        dx = item.end.x() - item.start.x()
        dy = item.end.y() - item.start.y()
        length = math.hypot(dx, dy)
        if length >= 2.0:
            head_len = max(12.0, item.width * 4.2)
            head_len = min(head_len, length * 0.65)
            head_angle = math.radians(27.0)
            angle = math.atan2(dy, dx)

            # Shorten shaft slightly so stroke ends neatly inside the arrowhead
            shaft_end = QPointF(
                item.end.x() - math.cos(angle) * (head_len * 0.68),
                item.end.y() - math.sin(angle) * (head_len * 0.68),
            )
            pen = QPen(color, item.width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawLine(item.start, shaft_end)

            p1 = QPointF(
                item.end.x() - head_len * math.cos(angle - head_angle),
                item.end.y() - head_len * math.sin(angle - head_angle),
            )
            p2 = QPointF(
                item.end.x() - head_len * math.cos(angle + head_angle),
                item.end.y() - head_len * math.sin(angle + head_angle),
            )
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawPolygon(QPolygonF([item.end, p1, p2]))

    elif item.kind == "pen":
        if len(item.points) == 1:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            r = item.width / 2.0
            p.drawEllipse(item.points[0], r, r)
        elif len(item.points) >= 2:
            path = QPainterPath(item.points[0])
            for pt in item.points[1:]:
                path.lineTo(pt)
            pen = QPen(color, item.width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)

    elif item.kind == "highlight":
        if len(item.points) >= 2:
            hi_color = QColor(color)
            hi_color.setAlpha(98)
            path = QPainterPath(item.points[0])
            for pt in item.points[1:]:
                path.lineTo(pt)
            pen = QPen(
                hi_color,
                max(14.0, item.width * 4.4),
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)

    elif item.kind == "text" and item.text.strip():
        px_size = max(14, int(round(12 + item.width * 2.4)))
        font = QFont(font_family)
        font.setPixelSize(px_size)
        font.setWeight(QFont.Weight.Bold)
        p.setFont(font)
        fm = p.fontMetrics()
        text_rect = fm.boundingRect(item.text)
        pad_x = 8
        pad_y = 4
        box = QRectF(
            item.start.x() - pad_x,
            item.start.y() - pad_y,
            text_rect.width() + pad_x * 2 + 4,
            text_rect.height() + pad_y * 2,
        )
        # Adaptive high-contrast pill behind text so annotations stay readable over any UI
        lum = 0.299 * color.red() + 0.587 * color.green() + 0.114 * color.blue()
        bg_pill = QColor(20, 20, 28, 205) if lum > 155 else QColor(255, 255, 255, 224)
        p.setPen(QPen(color, 1.5))
        p.setBrush(bg_pill)
        p.drawRoundedRect(box, 6.0, 6.0)
        p.setPen(color)
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, item.text)

    p.restore()


class EditorCanvas(QWidget):
    """Zoomable, pixel-accurate interactive screenshot annotation canvas."""

    history_changed = Signal()
    crop_pending_changed = Signal(bool)
    image_dimensions_changed = Signal(int, int)

    def __init__(
        self,
        pixmap: QPixmap,
        theme_name: str = "dark",
        accent_name: str = "mint",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._base_pixmap = pixmap.copy()
        self._base_pixmap.setDevicePixelRatio(1.0)
        self._theme = get_theme(theme_name, accent_name)
        self._font_family = load_legato_fonts()

        self._tool = DEFAULT_TOOL
        self._color: str = EDITOR_COLORS[0][0]
        self._width: float = THICKNESS_PRESETS[1][1]
        self._zoom: float = 1.0

        self._items: list[AnnotationItem] = []
        self._undo_snapshots: list[tuple[QPixmap, list[AnnotationItem]]] = []
        self._redo_snapshots: list[tuple[QPixmap, list[AnnotationItem]]] = []

        self._draft_item: Optional[AnnotationItem] = None
        self._crop_start: Optional[QPointF] = None
        self._crop_end: Optional[QPointF] = None
        self._cropping_drag = False

        self._text_input: Optional[QLineEdit] = None
        self._text_anchor_img: Optional[QPointF] = None

        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self._sync_canvas_size()

    def set_theme(self, theme_name: str, accent_name: Optional[str] = None) -> None:
        self._theme = get_theme(theme_name, accent_name)
        self.update()

    def image_size(self) -> QSize:
        return self._base_pixmap.size()

    def set_tool(self, tool: str) -> None:
        self._commit_inline_text()
        if tool != "crop":
            self.clear_crop_rect()
        self._tool = tool
        if tool == "text":
            self.setCursor(Qt.CursorShape.IBeamCursor)
        else:
            self.setCursor(Qt.CursorShape.CrossCursor)

    def set_color(self, hex_color: str) -> None:
        self._color = hex_color

    def set_thickness(self, width: float) -> None:
        self._width = width

    def set_zoom(self, zoom: float) -> None:
        self._commit_inline_text()
        self._zoom = max(0.2, min(4.0, zoom))
        self._sync_canvas_size()
        self.update()

    def zoom(self) -> float:
        return self._zoom

    def fit_to_viewport(self, viewport_size: QSize) -> None:
        iw = max(1, self._base_pixmap.width())
        ih = max(1, self._base_pixmap.height())
        avail_w = max(100, viewport_size.width() - 32)
        avail_h = max(100, viewport_size.height() - 32)
        scale = min(1.0, avail_w / iw, avail_h / ih)
        self.set_zoom(scale)

    def _sync_canvas_size(self) -> None:
        w = max(1, int(round(self._base_pixmap.width() * self._zoom)))
        h = max(1, int(round(self._base_pixmap.height() * self._zoom)))
        self.setFixedSize(w, h)

    def _to_image(self, widget_pos: QPointF) -> QPointF:
        x = max(0.0, min(float(self._base_pixmap.width()), widget_pos.x() / self._zoom))
        y = max(0.0, min(float(self._base_pixmap.height()), widget_pos.y() / self._zoom))
        return QPointF(x, y)

    def _push_undo_state(self) -> None:
        self._undo_snapshots.append((self._base_pixmap.copy(), list(self._items)))
        if len(self._undo_snapshots) > 50:
            self._undo_snapshots.pop(0)
        self._redo_snapshots.clear()
        self.history_changed.emit()

    def can_undo(self) -> bool:
        return bool(self._undo_snapshots)

    def can_redo(self) -> bool:
        return bool(self._redo_snapshots)

    def has_annotations(self) -> bool:
        return bool(self._items)

    def has_pending_crop(self) -> bool:
        if self._crop_start is None or self._crop_end is None:
            return False
        rect = QRectF(self._crop_start, self._crop_end).normalized()
        return rect.width() >= 10 and rect.height() >= 10

    def undo(self) -> None:
        self._commit_inline_text()
        self.clear_crop_rect()
        if not self._undo_snapshots:
            return
        self._redo_snapshots.append((self._base_pixmap.copy(), list(self._items)))
        prev_pm, prev_items = self._undo_snapshots.pop()
        size_changed = prev_pm.size() != self._base_pixmap.size()
        self._base_pixmap = prev_pm
        self._items = prev_items
        if size_changed:
            self._sync_canvas_size()
            self.image_dimensions_changed.emit(self._base_pixmap.width(), self._base_pixmap.height())
        self.history_changed.emit()
        self.update()

    def redo(self) -> None:
        self._commit_inline_text()
        self.clear_crop_rect()
        if not self._redo_snapshots:
            return
        self._undo_snapshots.append((self._base_pixmap.copy(), list(self._items)))
        next_pm, next_items = self._redo_snapshots.pop()
        size_changed = next_pm.size() != self._base_pixmap.size()
        self._base_pixmap = next_pm
        self._items = next_items
        if size_changed:
            self._sync_canvas_size()
            self.image_dimensions_changed.emit(self._base_pixmap.width(), self._base_pixmap.height())
        self.history_changed.emit()
        self.update()

    def clear_annotations(self) -> None:
        self._commit_inline_text()
        self.clear_crop_rect()
        if not self._items:
            return
        self._push_undo_state()
        self._items.clear()
        self.history_changed.emit()
        self.update()

    def clear_crop_rect(self) -> None:
        had = self.has_pending_crop()
        self._crop_start = None
        self._crop_end = None
        self._cropping_drag = False
        if had:
            self.crop_pending_changed.emit(False)
        self.update()

    def apply_crop(self) -> bool:
        if not self.has_pending_crop():
            return False
        assert self._crop_start is not None and self._crop_end is not None
        rect = QRectF(self._crop_start, self._crop_end).normalized().toAlignedRect()
        rect = rect.intersected(self._base_pixmap.rect())
        if rect.width() < 10 or rect.height() < 10:
            return False

        # Bake current annotations into the cropped result cleanly, while keeping full undo!
        self._push_undo_state()
        rendered = self.render_final_pixmap()
        self._base_pixmap = rendered.copy(rect)
        self._base_pixmap.setDevicePixelRatio(1.0)
        self._items.clear()
        self._crop_start = None
        self._crop_end = None
        self._cropping_drag = False
        self._sync_canvas_size()
        self.crop_pending_changed.emit(False)
        self.image_dimensions_changed.emit(self._base_pixmap.width(), self._base_pixmap.height())
        self.history_changed.emit()
        self.update()
        return True

    def render_final_pixmap(self) -> QPixmap:
        """Render base image + all annotations at full original pixel resolution."""
        self._commit_inline_text()
        out = self._base_pixmap.copy()
        out.setDevicePixelRatio(1.0)
        p = QPainter(out)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for item in self._items:
            _paint_annotation(p, item, self._base_pixmap, self._font_family)
        p.end()
        return out

    def _spawn_inline_text(self, widget_pos: QPointF, img_pos: QPointF) -> None:
        self._commit_inline_text()
        self._text_anchor_img = img_pos
        edit = QLineEdit(self)
        edit.setPlaceholderText("Введите текст и нажмите Enter...")
        edit.setMinimumWidth(210)
        edit.setStyleSheet(
            f"QLineEdit {{ background: rgba(20, 20, 28, 225); color: #ffffff; "
            f"border: 1.5px solid {self._color}; border-radius: 6px; padding: 4px 8px; "
            f"font-size: 13px; font-weight: 600; }}"
        )
        x = max(4, min(int(widget_pos.x()), max(4, self.width() - 220)))
        y = max(4, min(int(widget_pos.y()) - 14, max(4, self.height() - 36)))
        edit.move(x, y)
        edit.returnPressed.connect(self._commit_inline_text)
        edit.installEventFilter(self)
        edit.show()
        edit.setFocus()
        self._text_input = edit

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self._text_input and event.type() == event.Type.KeyPress:
            if event.key() == Qt.Key.Key_Escape:
                self._cancel_inline_text()
                return True
        return super().eventFilter(obj, event)

    def _cancel_inline_text(self) -> None:
        if self._text_input is not None:
            self._text_input.hide()
            self._text_input.deleteLater()
            self._text_input = None
        self._text_anchor_img = None

    def _commit_inline_text(self) -> None:
        if self._text_input is None:
            return
        text = self._text_input.text().strip()
        anchor = self._text_anchor_img
        self._cancel_inline_text()
        if text and anchor is not None:
            self._push_undo_state()
            self._items.append(
                AnnotationItem(
                    kind="text",
                    color=self._color,
                    width=self._width,
                    start=anchor,
                    text=text,
                )
            )
            self.history_changed.emit()
            self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return

        wpos = event.position()
        ipos = self._to_image(wpos)

        if self._tool == "text":
            self._spawn_inline_text(wpos, ipos)
            event.accept()
            return

        self._commit_inline_text()

        if self._tool == "crop":
            self._crop_start = ipos
            self._crop_end = ipos
            self._cropping_drag = True
            self.crop_pending_changed.emit(False)
            self.update()
            event.accept()
            return

        if self._tool in ("pen", "highlight"):
            self._draft_item = AnnotationItem(
                kind=self._tool,
                color=self._color,
                width=self._width,
                start=ipos,
                end=ipos,
                points=[ipos],
            )
        else:
            self._draft_item = AnnotationItem(
                kind=self._tool,
                color=self._color,
                width=self._width,
                start=ipos,
                end=ipos,
            )
        self.update()
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        ipos = self._to_image(event.position())
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)

        if self._cropping_drag and self._crop_start is not None:
            self._crop_end = ipos
            self.update()
            event.accept()
            return

        if self._draft_item is not None:
            if self._draft_item.kind == "pen":
                self._draft_item.points.append(ipos)
            elif self._draft_item.kind == "highlight":
                if shift:
                    snapped = _snap_point(self._draft_item.start, ipos)
                    self._draft_item.points = [self._draft_item.start, snapped]
                else:
                    self._draft_item.points.append(ipos)
            elif self._draft_item.kind == "arrow" and shift:
                self._draft_item.end = _snap_point(self._draft_item.start, ipos)
            else:
                self._draft_item.end = ipos
            self.update()
            event.accept()
            return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event)
            return

        if self._cropping_drag:
            self._cropping_drag = False
            self._crop_end = self._to_image(event.position())
            valid = self.has_pending_crop()
            if not valid:
                self._crop_start = None
                self._crop_end = None
            self.crop_pending_changed.emit(valid)
            self.update()
            event.accept()
            return

        if self._draft_item is not None:
            item = self._draft_item
            self._draft_item = None

            keep = True
            if item.kind in ("arrow", "rect", "blur"):
                if math.hypot(item.end.x() - item.start.x(), item.end.y() - item.start.y()) < 3.0:
                    keep = False
            if keep:
                self._push_undo_state()
                self._items.append(item)
                self.history_changed.emit()
            self.update()
            event.accept()
            return

        super().mouseReleaseEvent(event)

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        p.save()
        p.scale(self._zoom, self._zoom)

        p.drawPixmap(0, 0, self._base_pixmap)
        for item in self._items:
            _paint_annotation(p, item, self._base_pixmap, self._font_family)
        if self._draft_item is not None:
            _paint_annotation(p, self._draft_item, self._base_pixmap, self._font_family)

        # Pending crop overlay
        if self._crop_start is not None and self._crop_end is not None:
            sel = QRectF(self._crop_start, self._crop_end).normalized()
            iw, ih = float(self._base_pixmap.width()), float(self._base_pixmap.height())
            veil = QColor(14, 14, 24, 140)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(veil)
            p.drawRect(QRectF(0, 0, iw, sel.top()))
            p.drawRect(QRectF(0, sel.bottom(), iw, ih - sel.bottom()))
            p.drawRect(QRectF(0, sel.top(), sel.left(), sel.height()))
            p.drawRect(QRectF(sel.right(), sel.top(), iw - sel.right(), sel.height()))

            accent = QColor(self._theme["accent"])
            p.setPen(QPen(accent, max(1.5, 2.0 / self._zoom)))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(sel)

        p.restore()
        p.end()


class _EditorScrollArea(QScrollArea):
    zoom_delta = Signal(int)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta != 0:
                self.zoom_delta.emit(1 if delta > 0 else -1)
                event.accept()
                return
        super().wheelEvent(event)


class _ToolButton(QPushButton):
    """Show the key even when the pointer is over the canvas."""

    def __init__(self, key: str, label: str, tip: str, digit: str) -> None:
        super().__init__(" " + tr(label))
        self.setObjectName("EditorTool")
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setAccessibleName(f"{tr(label)} ({digit})")
        bind_icon(self, f"editor_{key}", 18)
        self.setToolTip(tip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cap = QLabel(digit, self)
        self.cap.setObjectName("EditorKey")
        self.cap.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cap.setFixedSize(17, 19)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.cap.move(self.width() - self.cap.width() - 5, (self.height() - self.cap.height()) // 2)


class ScreenshotEditorWindow(QMainWindow):
    """Fast Legato-styled editor window with 1-click Copy, Copy & Close, and Save."""

    screenshot_saved = Signal(str, QPixmap)  # path, rendered_pixmap
    screenshot_copied = Signal(QPixmap)  # rendered_pixmap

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
        self._output_dir = output_dir
        self._theme_name = theme_name
        self._accent_name = accent_name
        self._file_format = file_format
        self._naming = naming
        self._saved_path = saved_path
        self._titlebar_synced = False
        self._fitted_once = False

        self.setWindowTitle("Редактор скриншота — PrismTools")
        self.setStyleSheet(get_app_stylesheet(self._theme_name, self._accent_name))
        icon_path = get_assets_dir() / "icon.ico"
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

        # Size editor sensibly to fit the screenshot without exceeding screen bounds
        target_w = max(860, min(1320, pixmap.width() + 80))
        target_h = max(580, min(880, pixmap.height() + 170))
        self.resize(target_w, target_h)
        self.setMinimumSize(780, 500)

        self._tool_buttons: dict[str, QPushButton] = {}
        self._color_buttons: dict[str, QPushButton] = {}
        self._size_buttons: dict[str, QPushButton] = {}

        self._build_ui(pixmap)
        self._register_shortcuts()
        self._select_tool(DEFAULT_TOOL)
        self._select_color(EDITOR_COLORS[0][0])
        self._select_thickness("M")
        self._update_toolbar_state()

    def _build_ui(self, pixmap: QPixmap) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 1. Top Toolbar
        toolbar = QFrame()
        toolbar.setObjectName("AppHeader")
        tb_v = QVBoxLayout(toolbar)
        tb_v.setContentsMargins(12, 8, 12, 8)
        tb_v.setSpacing(8)

        row1 = QHBoxLayout()
        row1.setSpacing(3)
        for key, label, tip, digit in TOOL_DEFS:
            btn = _ToolButton(key, label, tip, digit)
            btn.clicked.connect(lambda _c=False, k=key: self._select_tool(k))
            row1.addWidget(btn)
            self._tool_buttons[key] = btn
        row1.addStretch()
        tb_v.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(5)
        self.undo_btn = QPushButton()
        bind_icon(self.undo_btn, "editor_undo", 17)
        self.undo_btn.setObjectName("SmallButton")
        self.undo_btn.setToolTip("Отменить (Ctrl+Z)")
        self.undo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.undo_btn.clicked.connect(self._on_undo)

        self.redo_btn = QPushButton()
        bind_icon(self.redo_btn, "editor_redo", 17)
        self.redo_btn.setObjectName("SmallButton")
        self.redo_btn.setToolTip("Повторить (Ctrl+Y)")
        self.redo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.redo_btn.clicked.connect(self._on_redo)

        self.clear_btn = QPushButton()
        bind_icon(self.clear_btn, "editor_clear", 18)
        self.clear_btn.setObjectName("SmallButton")
        self.clear_btn.setToolTip("Убрать всю разметку")
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(self._on_clear)
        for btn in (self.undo_btn, self.redo_btn, self.clear_btn):
            btn.setAccessibleName(btn.toolTip())
            btn.setFixedWidth(32)
            row2.addWidget(btn)
        row2.addSpacing(10)

        col_lbl = QLabel("Цвет:")
        col_lbl.setObjectName("MutedLabel")
        row2.addWidget(col_lbl)

        for hex_col, name in EDITOR_COLORS:
            sw = QPushButton()
            sw.setFixedSize(22, 22)
            sw.setToolTip(name)
            sw.setCursor(Qt.CursorShape.PointingHandCursor)
            sw.clicked.connect(lambda _c=False, hc=hex_col: self._select_color(hc))
            row2.addWidget(sw)
            self._color_buttons[hex_col] = sw

        row2.addSpacing(12)
        th_lbl = QLabel("Толщина:")
        th_lbl.setObjectName("MutedLabel")
        row2.addWidget(th_lbl)

        for tag, _val in THICKNESS_PRESETS:
            sb = QPushButton(tag)
            sb.setObjectName("SmallButton")
            sb.setFixedWidth(32)
            sb.setCursor(Qt.CursorShape.PointingHandCursor)
            sb.clicked.connect(lambda _c=False, t=tag: self._select_thickness(t))
            row2.addWidget(sb)
            self._size_buttons[tag] = sb

        row2.addStretch()

        self.zoom_out_btn = QPushButton()
        bind_icon(self.zoom_out_btn, "editor_zoom_out", 16)
        self.zoom_out_btn.setToolTip("Уменьшить масштаб")
        self.zoom_out_btn.setAccessibleName(self.zoom_out_btn.toolTip())
        self.zoom_out_btn.setObjectName("SmallButton")
        self.zoom_out_btn.setFixedWidth(28)
        self.zoom_out_btn.clicked.connect(lambda: self._step_zoom(-1))
        row2.addWidget(self.zoom_out_btn)

        self.zoom_label = QLabel("100%")
        self.zoom_label.setObjectName("MutedLabel")
        self.zoom_label.setFixedWidth(44)
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row2.addWidget(self.zoom_label)

        self.zoom_in_btn = QPushButton()
        bind_icon(self.zoom_in_btn, "editor_zoom_in", 16)
        self.zoom_in_btn.setToolTip("Увеличить масштаб")
        self.zoom_in_btn.setAccessibleName(self.zoom_in_btn.toolTip())
        self.zoom_in_btn.setObjectName("SmallButton")
        self.zoom_in_btn.setFixedWidth(28)
        self.zoom_in_btn.clicked.connect(lambda: self._step_zoom(1))
        row2.addWidget(self.zoom_in_btn)

        self.fit_btn = QPushButton("Вписать")
        self.fit_btn.setObjectName("SmallButton")
        self.fit_btn.setToolTip("Подогнать под окно (Ctrl+0)")
        self.fit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fit_btn.clicked.connect(self._fit_canvas)
        row2.addWidget(self.fit_btn)

        tb_v.addLayout(row2)
        root.addWidget(toolbar)

        # 2. Scrollable centered canvas workspace
        self.scroll = _EditorScrollArea()
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll.zoom_delta.connect(self._step_zoom)

        self.canvas = EditorCanvas(
            pixmap,
            theme_name=self._theme_name,
            accent_name=self._accent_name,
        )
        self.canvas.history_changed.connect(self._update_toolbar_state)
        self.canvas.crop_pending_changed.connect(self._on_crop_pending)
        self.canvas.image_dimensions_changed.connect(self._on_dims_changed)
        self.scroll.setWidget(self.canvas)
        root.addWidget(self.scroll, stretch=1)

        root.addWidget(make_divider())

        # 3. Bottom fast-share bar
        footer = QFrame()
        footer.setObjectName("AppHeader")
        footer_rows = QVBoxLayout(footer)
        footer_rows.setContentsMargins(14, 9, 14, 10)
        footer_rows.setSpacing(8)
        status = QHBoxLayout()
        footer_rows.addLayout(status)
        f_layout = QHBoxLayout()
        footer_rows.addLayout(f_layout)
        f_layout.setSpacing(8)

        sz = pixmap.size()
        self.status_lbl = QLabel(f"{sz.width()} × {sz.height()} px  •  Ctrl+C копировать • Ctrl+Enter копировать и закрыть")
        self.status_lbl.setObjectName("BannerNormal")
        self.status_lbl.setWordWrap(True)
        status.addWidget(self.status_lbl, stretch=1)
        self.apply_crop_btn = QPushButton("Применить обрезку")
        bind_icon(self.apply_crop_btn, "check", 16, variant="action")
        self.apply_crop_btn.setObjectName("SuccessButton")
        self.apply_crop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.apply_crop_btn.clicked.connect(self._on_apply_crop)
        status.addWidget(self.apply_crop_btn)
        self.apply_crop_btn.hide()

        self.save_as_btn = QPushButton("Сохранить как…")
        bind_icon(self.save_as_btn, "save_as", 16)
        self.save_as_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_as_btn.clicked.connect(self._save_as)
        f_layout.addWidget(self.save_as_btn)

        self.reveal_btn = QPushButton("В папке")
        bind_icon(self.reveal_btn, "reveal", 16)
        self.reveal_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reveal_btn.setEnabled(safe_is_file(self._saved_path))
        self.reveal_btn.clicked.connect(self._reveal_saved)
        f_layout.addWidget(self.reveal_btn)
        f_layout.addStretch()

        self.save_btn = QPushButton("Сохранить")
        bind_icon(self.save_btn, "save", 16)
        self.save_btn.setToolTip("Быстро сохранить PNG в папку скриншотов (Ctrl+S)")
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self._quick_save)
        f_layout.addWidget(self.save_btn)

        self.copy_btn = QPushButton("Копировать")
        bind_icon(self.copy_btn, "copy", 16)
        self.copy_btn.setObjectName("SoftButton")
        self.copy_btn.setToolTip("Скопировать в буфер обмена (Ctrl+C)")
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.clicked.connect(self._copy_only)
        f_layout.addWidget(self.copy_btn)

        self.copy_close_btn = QPushButton("Копировать и закрыть")
        bind_icon(self.copy_close_btn, "copy", 16, variant="on_accent")
        self.copy_close_btn.setObjectName("PrimaryButton")
        self.copy_close_btn.setToolTip("Скопировать готовый скриншот и сразу закрыть окно (Ctrl+Enter)")
        self.copy_close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_close_btn.clicked.connect(self._copy_and_close)
        f_layout.addWidget(self.copy_close_btn)

        root.addWidget(footer)
        self.setCentralWidget(central)

    def _register_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+Z"), self).activated.connect(self._on_undo)
        QShortcut(QKeySequence("Ctrl+Y"), self).activated.connect(self._on_redo)
        QShortcut(QKeySequence("Ctrl+Shift+Z"), self).activated.connect(self._on_redo)
        QShortcut(QKeySequence("Ctrl+C"), self).activated.connect(self._copy_only)
        QShortcut(QKeySequence("Ctrl+S"), self).activated.connect(self._quick_save)
        QShortcut(QKeySequence("Ctrl+Shift+S"), self).activated.connect(self._save_as)
        QShortcut(QKeySequence("Ctrl+Return"), self).activated.connect(self._copy_and_close)
        QShortcut(QKeySequence("Ctrl+Enter"), self).activated.connect(self._copy_and_close)
        QShortcut(QKeySequence("Ctrl+0"), self).activated.connect(self._fit_canvas)

        for key, _lbl, _tip, digit in TOOL_DEFS:
            shortcut = QShortcut(QKeySequence(digit), self)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(lambda k=key: self._on_digit_shortcut(k))

    def _on_digit_shortcut(self, key: str) -> None:
        if isinstance(self.focusWidget(), QLineEdit):
            return
        self._select_tool(key)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.canvas.has_pending_crop():
            self._on_apply_crop()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape:
            if self.canvas.has_pending_crop():
                self.canvas.clear_crop_rect()
                event.accept()
                return
            self.close()
            event.accept()
            return
        super().keyPressEvent(event)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._titlebar_synced:
            self._titlebar_synced = True
            apply_windows_titlebar_theme(
                self, get_theme(self._theme_name, self._accent_name)["is_dark"]
            )
        if not self._fitted_once:
            self._fitted_once = True
            self._fit_canvas()

    def apply_theme(self, theme_name: str, accent_name: Optional[str] = None) -> None:
        self._theme_name = theme_name
        if accent_name:
            self._accent_name = accent_name
        self.setStyleSheet(get_app_stylesheet(theme_name, self._accent_name))
        self.canvas.set_theme(theme_name, self._accent_name)
        self._refresh_color_swatches()
        apply_windows_titlebar_theme(
            self, get_theme(self._theme_name, self._accent_name)["is_dark"]
        )

    def _set_status(self, text: str, kind: str = "normal") -> None:
        set_banner(self.status_lbl, text, kind)

    def _select_tool(self, tool_key: str) -> None:
        self.canvas.set_tool(tool_key)
        self._tool_buttons[tool_key].setChecked(True)

    def _select_color(self, hex_color: str) -> None:
        self._active_color = hex_color
        self.canvas.set_color(hex_color)
        self._refresh_color_swatches()

    def _refresh_color_swatches(self) -> None:
        t = get_theme(self._theme_name, self._accent_name)
        active = getattr(self, "_active_color", EDITOR_COLORS[0][0])
        for hc, btn in self._color_buttons.items():
            if hc == active:
                border = f"2.5px solid {t['accent']}"
            else:
                border = f"1px solid {t['border_2']}"
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {hc}; border: {border}; "
                f"border-radius: 11px; padding: 0px; min-height: 0px; }}"
            )

    def _select_thickness(self, tag: str) -> None:
        mapping = dict(THICKNESS_PRESETS)
        self.canvas.set_thickness(mapping.get(tag, 4.5))
        for k, btn in self._size_buttons.items():
            btn.setObjectName("SoftSmallButton" if k == tag else "SmallButton")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _step_zoom(self, direction: int) -> None:
        factor = 1.15 if direction > 0 else (1.0 / 1.15)
        self.canvas.set_zoom(self.canvas.zoom() * factor)
        self.zoom_label.setText(f"{int(round(self.canvas.zoom() * 100))}%")

    def _fit_canvas(self) -> None:
        self.canvas.fit_to_viewport(self.scroll.viewport().size())
        self.zoom_label.setText(f"{int(round(self.canvas.zoom() * 100))}%")

    def _on_undo(self) -> None:
        self.canvas.undo()

    def _on_redo(self) -> None:
        self.canvas.redo()

    def _on_clear(self) -> None:
        self.canvas.clear_annotations()

    def _on_crop_pending(self, pending: bool) -> None:
        self.apply_crop_btn.setVisible(pending)
        if pending:
            self._set_status("Нажмите Enter или «Применить обрезку» (Esc — отменить выделение)", "normal")
        else:
            sz = self.canvas.image_size()
            self._on_dims_changed(sz.width(), sz.height())

    def _on_apply_crop(self) -> None:
        if self.canvas.apply_crop():
            self._fit_canvas()
            sz = self.canvas.image_size()
            self._set_status(f"Обрезано: {sz.width()} × {sz.height()} px (можно отменить Ctrl+Z)", "success")

    def _on_dims_changed(self, w: int, h: int) -> None:
        self._set_status(f"{w} × {h} px", "normal")

    def _update_toolbar_state(self) -> None:
        self.undo_btn.setEnabled(self.canvas.can_undo())
        self.redo_btn.setEnabled(self.canvas.can_redo())
        self.clear_btn.setEnabled(self.canvas.has_annotations())

    def _copy_only(self) -> None:
        rendered = self.canvas.render_final_pixmap()
        copy_pixmap_to_clipboard(rendered)
        self.screenshot_copied.emit(rendered)
        self._set_status("Скопировано в буфер обмена ✓  Можно вставлять (Ctrl+V)", "success")

    def _copy_and_close(self) -> None:
        rendered = self.canvas.render_final_pixmap()
        copy_pixmap_to_clipboard(rendered)
        self.screenshot_copied.emit(rendered)
        self.close()

    def _quick_save(self) -> None:
        rendered = self.canvas.render_final_pixmap()
        try:
            if self._saved_path and safe_is_dir(Path(self._saved_path).parent):
                target = Path(self._saved_path)
                fmt = "JPG" if target.suffix.lower() in (".jpg", ".jpeg") else "PNG"
                if not rendered.save(str(target), fmt, 94 if fmt == "JPG" else -1):
                    raise OSError(f"Не удалось записать {target}")
            else:
                target = save_pixmap_to_folder(
                    rendered,
                    self._output_dir,
                    ext=self._file_format,
                    naming=self._naming,
                )
                self._saved_path = str(target)
            copy_pixmap_to_clipboard(rendered)
            self.reveal_btn.setEnabled(True)
            self.screenshot_saved.emit(self._saved_path, rendered)
            self._set_status(f"Сохранено и скопировано ✓  {Path(self._saved_path).name}", "success")
        except Exception as exc:
            self._set_status(f"Ошибка сохранения: {exc}", "error")

    def _save_as(self) -> None:
        rendered = self.canvas.render_final_pixmap()
        suggested = str(
            generate_screenshot_path(
                self._output_dir,
                ext=self._file_format,
                naming=self._naming,
            )
        )
        chosen, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Сохранить скриншот",
            suggested,
            "PNG изображение (*.png);;JPEG изображение (*.jpg)",
        )
        if not chosen:
            return
        ext = "jpg" if ("jpg" in selected_filter.lower() or chosen.lower().endswith((".jpg", ".jpeg"))) else "png"
        target = Path(chosen)
        if target.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            target = target.with_suffix(f".{ext}")
        fmt = "JPG" if ext == "jpg" else "PNG"
        if rendered.save(str(target), fmt, 94 if fmt == "JPG" else -1):
            self._saved_path = str(target)
            copy_pixmap_to_clipboard(rendered)
            self.reveal_btn.setEnabled(True)
            self.screenshot_saved.emit(self._saved_path, rendered)
            self._set_status(f"Сохранено ✓  {target.name}", "success")
        else:
            self._set_status("Не удалось сохранить файл по выбранному пути.", "error")

    def _reveal_saved(self) -> None:
        if not safe_is_file(self._saved_path):
            self._set_status("Файл скриншота не найден на диске.", "warning")
        elif not open_in_explorer(self._saved_path, select_file=True):
            self._set_status("Папка недоступна", "warning")
