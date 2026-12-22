"""Compact native popup for the notification area."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QCursor, QGuiApplication, QKeyEvent
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from .config import APP_NAME, DEV_MODE, AppSettings
from .i18n import tr
from .icons import SkeuoIconLabel, bind_icon
from .quick_controls import FOLDERS, SHORTCUTS, FolderButton, RowButton, command, label, set_keycap
from .styles import get_app_stylesheet, make_divider


class TrayPopoverWidget(QWidget):
    """Floating mini-tray popover card (ShiftApp vibe) without CPU/RAM telemetry."""

    capture_requested = Signal(str)  # "area" | "full"
    record_area_requested = Signal()
    pick_color_requested = Signal()
    open_main_requested = Signal()
    open_settings_requested = Signal()
    edit_last_requested = Signal()
    youtube_from_clipboard_requested = Signal()
    open_shots_folder_requested = Signal()
    open_folder_requested = Signal(str)  # "workspace" | "shots" | "rec" | "yt" | "mp3"
    quit_requested = Signal()

    def __init__(self, settings: AppSettings, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self._auto_hide_enabled = True

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self._build_ui()
        self.apply_theme(settings.ui_theme, settings.ui_accent)
        self.refresh_info()

    def _build_ui(self):
        self._conflicts = {}
        self.setFixedWidth(394)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.card = QFrame()
        self.card.setObjectName("MiniTray")
        outer.addWidget(self.card)
        body = QVBoxLayout(self.card)
        top = QHBoxLayout()
        top.addWidget(SkeuoIconLabel("brand", 30))
        top.addWidget(label(APP_NAME + (" DEV" if DEV_MODE else ""), "QuickSectionTitle"))
        top.addStretch()
        self.settings_btn = command("", "settings", self._on_open_settings, role="QuickIcon", tip="Настройки")
        self.close_btn = command("", "close", self.hide, role="QuickIcon", tip="Свернуть")
        for btn in (self.settings_btn, self.close_btn):
            btn.setFixedSize(29, 29)
            top.addWidget(btn)
        body.addLayout(top)
        # Primary actions stay in the same positions even when hotkeys change.
        self.actions = {}
        capture = self.capture_grid = QGridLayout()
        capture.setHorizontalSpacing(8)
        for i, (key, title, icon, role, handler) in enumerate((
            ("area", "Выделить область", "shots", "TrayShot", lambda: self._emit_capture("area")),
            ("rec", "Записать область", "record", "TrayRecord", self._on_record_area),
            ("full", "Весь экран", "screen", "TrayRow", lambda: self._emit_capture("full")),
            ("picker", "Пипетка цвета", "pipette", "TrayRow", self._on_pick_color),
        )):
            btn = command(title, icon, handler, role=role, size=22, variant="tile")
            btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            btn.setFixedHeight(40 if i < 2 else 32)
            capture.addWidget(btn, i // 2, i % 2)
            self.actions[key] = btn
        body.addLayout(capture)

        self.status = QFrame()
        self.status.setObjectName("ClearFrame")
        line = QHBoxLayout(self.status)
        line.setContentsMargins(5, 0, 3, 2)
        dot = label("", "TrayReady")
        dot.setFixedSize(6, 6)
        line.addWidget(dot)
        self.status_lbl = label("", "QuickHint")
        self.status_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        line.addWidget(self.status_lbl, 1)
        body.addWidget(self.status)

        self.shortcuts = QFrame()
        self.shortcuts.setObjectName("TrayShortcuts")
        keys = QVBoxLayout(self.shortcuts)
        keys.addWidget(label("ГОРЯЧИЕ КЛАВИШИ", "TraySection"))
        self.key_rows = {}
        self.caps = {}
        for key, _, _, title in SHORTCUTS:
            row = QFrame()
            row.setObjectName("ClearFrame")
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.addWidget(label(title, "TrayShortcutTitle"))
            line.addStretch()
            cap = label("", "Keycap")
            cap.setMinimumWidth(114)
            cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
            line.addWidget(cap)
            keys.addWidget(row)
            self.caps[key] = cap
            self.key_rows[key] = row
        body.addWidget(self.shortcuts)

        self.open_app_btn = RowButton("Открыть PrismTools", margins=(11, 5, 10, 5), role="TrayOpen")
        self.open_app_btn.line.addWidget(SkeuoIconLabel("brand", 30))
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(label("Открыть PrismTools", "TrayOpenTitle"))
        text.addWidget(label("Все инструменты, библиотека и настройки", "QuickHint"))
        self.open_app_btn.line.addLayout(text, 1)
        self.open_app_btn.line.addWidget(SkeuoIconLabel("external", 22))
        self.open_app_btn.setFixedHeight(54)
        self.open_app_btn.clicked.connect(self._on_open_main)
        body.addWidget(self.open_app_btn)
        body.addWidget(make_divider())
        body.addWidget(label("БЫСТРЫЕ ИНСТРУМЕНТЫ", "TraySection"))
        self.edit_last_row = self._link("Редактировать последний скрин", "editor", self._on_edit_last)
        self.yt_clip_row = self._link("Скачать по ссылке из буфера", "youtube", self._on_yt_clipboard)
        self.folder_row = self._link("Рабочая папка", "folder", lambda: self._on_open_folder("workspace"))
        self.workspace_name = label("", "QuickHint")
        self.folder_row.line.insertWidget(3, self.workspace_name)
        for btn in (self.edit_last_row, self.yt_clip_row, self.folder_row):
            body.addWidget(btn)

        self.chips = QFrame()
        self.chips.setObjectName("ClearFrame")
        self.folder_grid = QGridLayout(self.chips)
        self.folder_grid.setContentsMargins(1, 0, 1, 0)
        self.folder_grid.setHorizontalSpacing(3)
        self._folder_chips = {}
        for category, module, name in FOLDERS:
            btn = FolderButton(category, name, compact=True)
            btn.setParent(self.chips)
            btn.clicked.connect(lambda checked=False, cat=category: self._on_open_folder(cat))
            self._folder_chips[category] = btn
        body.addWidget(self.chips)
        body.addWidget(make_divider())
        self.quit_row = command("Выйти из PrismTools", "power", self._on_quit, role="TrayQuit", size=20)
        self.quit_row.setFixedHeight(34)
        body.addWidget(self.quit_row)
        self._apply_spacing()
        self.apply_enabled_modules()

    def _apply_spacing(self, available_height: Optional[int] = None) -> None:
        body = self.card.layout()
        keys = self.shortcuts.layout()
        # Fit the visible rows before positioning the hidden popup. Qt otherwise
        # keeps the previous screen's geometry until the next show event.
        for gap in range(8, 0, -1):
            body.setContentsMargins(16, gap + 6, 16, gap + 6)
            body.setSpacing(gap)
            self.capture_grid.setVerticalSpacing(max(3, gap - 2))
            keys.setContentsMargins(12, gap + 2, 12, gap + 3)
            keys.setSpacing(max(3, gap - 3))
            self.folder_grid.setVerticalSpacing(max(1, gap - 4))
            self.shortcuts.updateGeometry()
            self.chips.updateGeometry()
            if available_height is None or self.card.minimumSizeHint().height() <= available_height:
                break
        self.card.updateGeometry()

    @staticmethod
    def _link(title, icon, callback):
        row = RowButton(title, margins=(6, 2, 8, 2), spacing=10, role="TrayLink")
        row.line.addWidget(SkeuoIconLabel(icon, 25))
        row.line.addWidget(label(title, "TrayTitle"))
        row.line.addStretch()
        row.line.addWidget(SkeuoIconLabel("right", 14))
        row.setFixedHeight(34)
        row.clicked.connect(callback)
        return row

    def apply_enabled_modules(self):
        enabled = self.settings.is_module_enabled
        for key, module, _, _ in SHORTCUTS:
            self.actions[key].setVisible(enabled(module))
            self.key_rows[key].setVisible(enabled(module))
        self.shortcuts.setVisible(any(enabled(m) for _, m, _, _ in SHORTCUTS))
        self.status.setVisible(enabled("shots"))
        self.edit_last_row.setVisible(enabled("shots"))
        self.yt_clip_row.setVisible(enabled("yt"))
        i = 0
        for category, module, _ in FOLDERS:
            button = self._folder_chips[category]
            self.folder_grid.removeWidget(button)
            if enabled(module):
                self.folder_grid.addWidget(button, i // 3, i % 3)
                i += 1
            button.setVisible(enabled(module))
        self.chips.setVisible(i > 0)
        self.adjustSize()

    def apply_theme(self, theme_name, accent_name):
        self.setStyleSheet(get_app_stylesheet(theme_name, accent_name))

    def set_recording(self, active):
        button = self.actions["rec"]
        title = "Остановить запись" if active else "Записать область"
        button.setText("  " + tr(title))
        button.setAccessibleName(tr(title))
        bind_icon(button, "record_stop" if active else "record", 22)

    def set_hotkey_errors(self, errors):
        self._conflicts = errors
        for key, _, attr, _ in SHORTCUTS:
            cap = self.caps[key]
            set_keycap(cap, getattr(self.settings, attr), errors.get(key, ""))
            self.actions[key].setToolTip(cap.toolTip())

    def refresh_info(self, last_shot_summary="", has_last_shot=False, shots_count=0):
        self.set_hotkey_errors(self._conflicts)
        summary = tr(last_shot_summary or "Готов к работе")
        self.status_lbl.setText(self.status_lbl.fontMetrics().elidedText(
            summary, Qt.TextElideMode.ElideMiddle, self.width() - 68))
        self.status.setToolTip(summary)
        self.edit_last_row.setEnabled(has_last_shot)
        self.edit_last_row.setToolTip(last_shot_summary if has_last_shot else "Снимков пока нет")
        root = self.settings.get_workspace_root()
        self.folder_row.setToolTip(root)
        self.workspace_name.setText(self.workspace_name.fontMetrics().elidedText(
            Path(root).name or root, Qt.TextElideMode.ElideMiddle, 140))
        for btn in self._folder_chips.values():
            btn.refresh_path(self.settings)
        shots = self._folder_chips["shots"]
        if shots_count:
            shots.setToolTip(f"{shots.title} ({shots_count})\n{self.settings.get_shots_dir()}")

    def show_near_tray(self) -> None:
        """Show popover anchored neatly above the bottom-right Windows taskbar."""
        cursor = QCursor.pos()
        screen = QGuiApplication.screenAt(cursor) or QGuiApplication.primaryScreen()
        margin = 8
        avail = screen.availableGeometry() if screen is not None else None
        self._apply_spacing(avail.height() - 2 * margin if avail is not None else None)
        self.adjustSize()
        if avail is not None:
            # Anchor right side above system tray, keeping inside visible screen bounds
            x = avail.right() - self.width() - margin + 1
            y = avail.bottom() - self.height() - margin + 1
            self.move(max(avail.left(), x), max(avail.top(), y))
        self.show()
        self.raise_()
        self.activateWindow()

    def set_auto_hide_enabled(self, enabled: bool) -> None:
        self._auto_hide_enabled = enabled

    def changeEvent(self, event: QEvent) -> None:
        if (
            self._auto_hide_enabled
            and event.type() == QEvent.Type.ActivationChange
            and not self.isActiveWindow()
            and self.isVisible()
        ):
            self.hide()
        super().changeEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            event.accept()
            return
        super().keyPressEvent(event)

    def _emit_capture(self, mode: str) -> None:
        self.hide()
        self.capture_requested.emit(mode)

    def _on_record_area(self) -> None:
        self.hide()
        self.record_area_requested.emit()

    def _on_pick_color(self) -> None:
        self.hide()
        self.pick_color_requested.emit()

    def _on_open_main(self) -> None:
        self.hide()
        self.open_main_requested.emit()

    def _on_open_settings(self) -> None:
        self.hide()
        self.open_settings_requested.emit()

    def _on_edit_last(self) -> None:
        self.hide()
        self.edit_last_requested.emit()

    def _on_yt_clipboard(self) -> None:
        self.hide()
        self.youtube_from_clipboard_requested.emit()

    def _on_open_folder(self, category: str = "workspace") -> None:
        self.hide()
        if category == "shots":
            self.open_shots_folder_requested.emit()
        self.open_folder_requested.emit(category)

    def _on_quit(self) -> None:
        self.hide()
        self.quit_requested.emit()
