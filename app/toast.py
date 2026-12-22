"""Floating overlay Toast notification system for WhiteKit (Linear / Sonner / ShiftApp style).

- Zero idle CPU: timers & animations run strictly while a toast is visible.
- Hover pauses auto-dismiss so the user can read errors or click the action button.
- Stacks up to 3 toasts cleanly in the bottom-right corner of the host window.
- Adapts live to Dark/Light themes and all 4 WhiteKit accent presets.
"""

from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPropertyAnimation,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QEnterEvent
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .icons import bind_icon
from .styles import get_theme, load_legato_fonts

_ACTIVE_MANAGER: Optional["ToastManager"] = None


class ToastCard(QFrame):
    """Single floating notification toast with semantic badge, optional action button, and close button."""

    closed = Signal(object)  # self

    def __init__(
        self,
        parent: QWidget,
        title: str,
        message: str = "",
        kind: str = "info",  # "success" | "error" | "warning" | "info"
        duration_ms: int = 4200,
        action_label: str = "",
        on_action: Optional[Callable[[], None]] = None,
        theme_name: str = "dark",
        accent_name: str = "mint",
    ) -> None:
        super().__init__(parent)
        self._kind = kind if kind in ("success", "error", "warning", "info") else "info"
        self._duration_ms = max(1400, int(duration_ms))
        self._on_action = on_action
        self._closing = False

        self.setObjectName("ToastCard")
        self.setFixedWidth(368)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        # Soft elevation shadow (matches modern matte ShiftApp / Linear cards)
        self._opacity = QGraphicsOpacityEffect(self)
        self._opacity.setOpacity(0.0)
        self.setGraphicsEffect(self._opacity)

        root = QHBoxLayout(self)
        root.setContentsMargins(16, 14, 12, 14)
        root.setSpacing(12)

        # Semantic circular icon badge
        glyph_map = {
            "success": "✓",
            "error": "!",
            "warning": "!",
            "info": "i",
        }
        self.badge = QLabel(glyph_map[self._kind])
        self.badge.setObjectName("ToastBadge")
        self.badge.setFixedSize(26, 26)
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.badge, alignment=Qt.AlignmentFlag.AlignTop)

        # Title + optional body text (snug top-aligned stack)
        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 2, 0, 2)
        text_col.setSpacing(5)

        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("ToastTitle")
        self.title_lbl.setWordWrap(True)
        text_col.addWidget(self.title_lbl)

        self.msg_lbl = QLabel(message, self)
        self.msg_lbl.setObjectName("ToastMessage")
        self.msg_lbl.setWordWrap(True)
        text_col.addWidget(self.msg_lbl)
        self.msg_lbl.setVisible(bool(message.strip()))
        root.addLayout(text_col, stretch=1)

        # Optional quick action button (e.g., "Открыть", "В папку")
        self.action_btn: Optional[QPushButton] = None
        if action_label and on_action is not None:
            self.action_btn = QPushButton(action_label)
            self.action_btn.setObjectName("ToastActionBtn")
            self.action_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.action_btn.clicked.connect(self._handle_action)
            root.addWidget(self.action_btn, alignment=Qt.AlignmentFlag.AlignVCenter)

        # Compact close button
        self.close_btn = QPushButton()
        bind_icon(self.close_btn, "close", 16, "action")
        self.close_btn.setAccessibleName("Закрыть")
        self.close_btn.setObjectName("ToastCloseBtn")
        self.close_btn.setFixedSize(22, 22)
        self.close_btn.setToolTip("Закрыть")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.dismiss)
        root.addWidget(self.close_btn, alignment=Qt.AlignmentFlag.AlignTop)

        # Single-shot auto-dismiss timer (paused on hover, 0% idle CPU after close)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)

        self._fade_anim: Optional[QPropertyAnimation] = None
        self._move_anim: Optional[QPropertyAnimation] = None

        self.apply_theme(theme_name, accent_name)
        self.adjustSize()

    def apply_theme(self, theme_name: str, accent_name: str) -> None:
        t = get_theme(theme_name, accent_name)
        font = load_legato_fonts()
        is_dark = bool(t["is_dark"])

        if self._kind == "success":
            col = t["success"]
            soft = t["success_soft"]
            bdr = t["success_border"]
        elif self._kind == "error":
            col = t["danger"]
            soft = t["danger_soft"]
            bdr = t["danger_border"]
        elif self._kind == "warning":
            col = t["warn"]
            soft = t["warn_soft"]
            bdr = t["warn_border"]
        else:
            col = t["accent"]
            soft = t["accent_soft"]
            bdr = t["accent_border"]

        card_bg = "#161e2b" if is_dark else "#ffffff"
        card_border = bdr if is_dark else bdr

        self.setStyleSheet(
            f"""
            QFrame#ToastCard {{
                background-color: {card_bg};
                border: 1px solid {card_border};
                border-radius: 12px;
                font-family: "{font}", "Segoe UI", Arial, sans-serif;
            }}
            QLabel#ToastBadge {{
                background-color: {soft};
                color: {col};
                border: 1px solid {bdr};
                border-radius: 13px;
                font-size: 13px;
                font-weight: 800;
            }}
            QLabel#ToastTitle {{
                color: {t["text"]};
                font-size: 13px;
                font-weight: 600;
                background: transparent;
            }}
            QLabel#ToastMessage {{
                color: {t["text_2"]};
                font-size: 12px;
                background: transparent;
            }}
            QPushButton#ToastActionBtn {{
                background-color: {soft};
                color: {col};
                border: 1px solid {bdr};
                border-radius: 7px;
                padding: 4px 10px;
                font-size: 12px;
                font-weight: 600;
            }}
            QPushButton#ToastActionBtn:hover {{
                background-color: {col};
                color: {"#071219" if is_dark else "#ffffff"};
                border-color: {col};
            }}
            QPushButton#ToastCloseBtn {{
                background: transparent;
                color: {t["text_3"]};
                border: none;
                border-radius: 6px;
                font-size: 11px;
                padding: 0px;
            }}
            QPushButton#ToastCloseBtn:hover {{
                background-color: {t["bg_hover"]};
                color: {t["text"]};
            }}
            """
        )

    def start_show(self, target_pos: QPoint) -> None:
        self.move(target_pos.x(), target_pos.y() + 14)
        self.show()
        self.raise_()

        fade = QPropertyAnimation(self._opacity, b"opacity", self)
        fade.setDuration(190)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_anim = fade
        fade.start()

        self.animate_to(target_pos, duration_ms=210)
        self._timer.start(self._duration_ms)

    def animate_to(self, target_pos: QPoint, duration_ms: int = 180) -> None:
        if self._closing:
            return
        if self._move_anim is not None:
            self._move_anim.stop()
        anim = QPropertyAnimation(self, b"pos", self)
        anim.setDuration(duration_ms)
        anim.setStartValue(self.pos())
        anim.setEndValue(target_pos)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._move_anim = anim
        anim.start()

    def _handle_action(self) -> None:
        cb = self._on_action
        self.dismiss()
        if cb is not None:
            try:
                cb()
            except Exception:
                pass

    def dismiss(self) -> None:
        if self._closing:
            return
        self._closing = True
        self._timer.stop()

        fade = QPropertyAnimation(self._opacity, b"opacity", self)
        fade.setDuration(160)
        fade.setStartValue(self._opacity.opacity())
        fade.setEndValue(0.0)
        fade.setEasingCurve(QEasingCurve.Type.InCubic)
        fade.finished.connect(self._finish_close)
        self._fade_anim = fade
        fade.start()

    def _finish_close(self) -> None:
        self.hide()
        self.closed.emit(self)
        self.deleteLater()

    def enterEvent(self, event: QEnterEvent) -> None:  # noqa: N802
        if not self._closing:
            self._timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        if not self._closing:
            self._timer.start(max(1600, self._duration_ms // 2))
        super().leaveEvent(event)


class ToastManager(QObject):
    """Manages a bottom-right stack of floating ToastCards inside a host QMainWindow."""

    MAX_VISIBLE = 3
    MARGIN_RIGHT = 18
    MARGIN_BOTTOM = 18
    GAP = 12

    def __init__(
        self,
        host: QWidget,
        theme_name: str = "dark",
        accent_name: str = "mint",
    ) -> None:
        super().__init__(host)
        self._host = host
        self._theme_name = theme_name
        self._accent_name = accent_name
        self._toasts: list[ToastCard] = []
        host.installEventFilter(self)

        global _ACTIVE_MANAGER
        _ACTIVE_MANAGER = self

    def apply_theme(self, theme_name: str, accent_name: str) -> None:
        self._theme_name = theme_name
        self._accent_name = accent_name
        for toast in list(self._toasts):
            try:
                toast.apply_theme(theme_name, accent_name)
            except RuntimeError:
                pass
        self._relayout(animate=False)

    def show_toast(
        self,
        title: str,
        message: str = "",
        kind: str = "info",
        duration_ms: Optional[int] = None,
        action_label: str = "",
        on_action: Optional[Callable[[], None]] = None,
    ) -> Optional[ToastCard]:
        if self._host is None:
            return None
        if duration_ms is None:
            duration_ms = 5600 if kind == "error" else (4600 if action_label else 3600)

        # Cap visible stack to avoid clutter
        while len(self._toasts) >= self.MAX_VISIBLE:
            oldest = self._toasts.pop(0)
            oldest.dismiss()

        toast = ToastCard(
            parent=self._host,
            title=title,
            message=message,
            kind=kind,
            duration_ms=duration_ms,
            action_label=action_label,
            on_action=on_action,
            theme_name=self._theme_name,
            accent_name=self._accent_name,
        )
        toast.closed.connect(self._on_toast_closed)
        self._toasts.append(toast)

        positions = self._compute_positions()
        # Reposition existing toasts smoothly, slide-in newest toast
        for existing, pos in zip(self._toasts[:-1], positions[:-1]):
            existing.animate_to(pos, duration_ms=170)
        toast.start_show(positions[-1])
        return toast

    def _compute_positions(self) -> list[QPoint]:
        host_w = max(400, self._host.width())
        host_h = max(300, self._host.height())
        positions: list[QPoint] = []
        # Newest toast at bottom, older toasts stacked upward
        cur_bottom = host_h - self.MARGIN_BOTTOM
        rev_positions: list[QPoint] = []
        for toast in reversed(self._toasts):
            tw = toast.width()
            # The action button reduces text width. Use the actual wrapped height for stacking.
            th = toast.heightForWidth(tw) if toast.hasHeightForWidth() else toast.sizeHint().height()
            toast.resize(tw, th)
            x = max(12, host_w - tw - self.MARGIN_RIGHT)
            y = max(12, cur_bottom - th)
            rev_positions.append(QPoint(x, y))
            cur_bottom = y - self.GAP
        positions = list(reversed(rev_positions))
        return positions

    def _relayout(self, animate: bool = True) -> None:
        if not self._toasts:
            return
        for toast, pos in zip(self._toasts, self._compute_positions()):
            if animate:
                toast.animate_to(pos, duration_ms=160)
            else:
                toast.move(pos)
                toast.raise_()

    def _on_toast_closed(self, toast: ToastCard) -> None:
        if toast in self._toasts:
            self._toasts.remove(toast)
        self._relayout(animate=True)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if watched is self._host and event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self._relayout(animate=False)
        return super().eventFilter(watched, event)


def show_toast(
    title: str,
    message: str = "",
    kind: str = "info",
    duration_ms: Optional[int] = None,
    action_label: str = "",
    on_action: Optional[Callable[[], None]] = None,
) -> Optional[ToastCard]:
    """Convenience helper to display a floating Toast on the active WhiteKit window."""
    if _ACTIVE_MANAGER is None:
        return None
    try:
        return _ACTIVE_MANAGER.show_toast(
            title=title,
            message=message,
            kind=kind,
            duration_ms=duration_ms,
            action_label=action_label,
            on_action=on_action,
        )
    except RuntimeError:
        return None
