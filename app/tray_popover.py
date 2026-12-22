"""Compact native popup for the notification area."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QCursor, QGuiApplication, QKeyEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from .config import APP_NAME, DEV_MODE, AppSettings
from .i18n import tr
from .icons import SkeuoIconLabel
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
        self._theme_name = settings.ui_theme
        self._accent_name = settings.ui_accent
        self._auto_hide_enabled = True

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self._build_ui()
        self.apply_theme(self._theme_name, self._accent_name)
        self.refresh_info()

    def _build_ui(self):
        self._conflicts = {}
        self.setFixedWidth(350)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.card = QFrame()
        self.card.setObjectName("QuickSection")
        outer.addWidget(self.card)
        body = QVBoxLayout(self.card)
        body.setContentsMargins(12, 10, 12, 12)
        body.setSpacing(5)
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
        self.actions = {}
        self.caps = {}
        for key, name, icon, role, handler in (
            ("area", "Выделить область", "area", "TrayShot", lambda: self._emit_capture("area")),
            ("rec", "Записать область", "record_area", "TrayRecord", self._on_record_area),
            ("full", "Весь экран", "screen", "TrayRow", lambda: self._emit_capture("full")),
            ("picker", "Пипетка", "pick", "TrayRow", self._on_pick_color),
        ):
            btn = RowButton(name, margins=(9, 2, 8, 2), role=role)
            btn.setFixedHeight(41 if key in ("area", "rec") else 32)
            btn.line.addWidget(SkeuoIconLabel(icon, 19))
            text = label(name, "TrayTitle")
            if key == "rec":
                self.record_title = text
            btn.line.addWidget(text)
            btn.line.addStretch()
            cap = label("", "Keycap")
            btn.line.addWidget(cap)
            btn.clicked.connect(handler)
            body.addWidget(btn)
            self.actions[key] = btn
            self.caps[key] = cap
        self.area_btn = self.actions["area"]
        self.full_btn = self.actions["full"]
        self.rec_row = self.actions["rec"]
        self.picker_row = self.actions["picker"]
        self.divider = make_divider()
        body.addWidget(self.divider)
        self.edit_last_row = command("Последний снимок", "edit_last", self._on_edit_last, role="TrayLink")
        self.yt_clip_row = command("Скачать из буфера", "clipboard_download", self._on_yt_clipboard, role="TrayLink")
        self.folder_row = command("Рабочая папка", "open_folder", lambda: self._on_open_folder("workspace"), role="TrayLink")
        for btn in (self.edit_last_row, self.yt_clip_row, self.folder_row):
            btn.setFixedHeight(31)
            body.addWidget(btn)
        self.chips = QFrame()
        self.chips.setObjectName("ClearFrame")
        grid = QHBoxLayout(self.chips)
        grid.setContentsMargins(4, 0, 4, 0)
        grid.setSpacing(6)
        self._folder_chips = {}
        for category, module, name in FOLDERS:
            btn = FolderButton(category, name, compact=True)
            btn.setFixedWidth(39)
            btn.clicked.connect(lambda checked=False, cat=category: self._on_open_folder(cat))
            self._folder_chips[category] = btn
            grid.addWidget(btn)
        grid.addStretch()
        body.addWidget(self.chips)
        body.addWidget(make_divider())
        bottom = QHBoxLayout()
        self.open_app_btn = command("Открыть PrismTools", "open_app", self._on_open_main,
                                    role="ShotQuick", variant="on_accent")
        self.open_app_btn.setFixedHeight(38)
        bottom.addWidget(self.open_app_btn, 1)
        self.quit_row = command("", "power", self._on_quit, role="QuickIcon", tip="Выйти из PrismTools")
        self.quit_row.setFixedSize(36, 36)
        bottom.addWidget(self.quit_row)
        body.addLayout(bottom)
        self.apply_enabled_modules()

    def apply_enabled_modules(self):
        enabled = self.settings.is_module_enabled
        for key, module, _, _ in SHORTCUTS:
            self.actions[key].setVisible(enabled(module))
        self.divider.setVisible(any(enabled(m) for _, m, _, _ in SHORTCUTS))
        self.edit_last_row.setVisible(enabled("shots"))
        self.yt_clip_row.setVisible(enabled("yt"))
        for category, module, _ in FOLDERS:
            self._folder_chips[category].setVisible(enabled(module))
        self.chips.setVisible(any(enabled(m) for _, m, _ in FOLDERS))
        self.adjustSize()

    def apply_theme(self, theme_name, accent_name):
        self.setStyleSheet(get_app_stylesheet(theme_name, accent_name))

    def set_recording(self, active):
        self.record_title.setText("Остановить запись" if active else "Записать область")
        self.rec_row.setAccessibleName(self.record_title.text())

    def set_hotkey_errors(self, errors):
        self._conflicts = errors
        for key, _, attr, _ in SHORTCUTS:
            cap = self.caps[key]
            set_keycap(cap, getattr(self.settings, attr), errors.get(key, ""))
            self.actions[key].setToolTip(cap.toolTip())
            cap.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def refresh_info(self, last_shot_summary="", has_last_shot=False, shots_count=0):
        self.set_hotkey_errors(self._conflicts)
        self.edit_last_row.setEnabled(has_last_shot)
        self.edit_last_row.setToolTip(last_shot_summary if has_last_shot else "Снимков пока нет")
        self.edit_last_row.setText("  " + tr("Последний снимок") + (f"  ({shots_count})" if shots_count else ""))
        self.folder_row.setToolTip(self.settings.get_workspace_root())
        for btn in self._folder_chips.values():
            btn.refresh_path(self.settings)

    def show_near_tray(self) -> None:
        """Show popover anchored neatly above the bottom-right Windows taskbar."""
        self.adjustSize()
        cursor = QCursor.pos()
        screen = QGuiApplication.screenAt(cursor) or QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            margin = 8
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
