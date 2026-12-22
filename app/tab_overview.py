"""Quick start: capture controls, working folders, registered hotkeys and tool history."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QScrollArea, QSizePolicy,
    QVBoxLayout, QWidget,
)

from .config import AppSettings
from .i18n import tr
from .icons import SkeuoIconLabel, bind_icon
from .quick_controls import FOLDERS, SHORTCUTS, FolderButton, RowButton, command, label, section, set_keycap
from .styles import SilkHeroBanner, make_divider

TOOLS = (
    ("shots", "shots", "Скриншоты", "Область, весь экран и редактор"),
    ("video", "record", "Запись экрана", "Запись в MP4 и GIF"),
    ("images", "images", "Изображения", "Сжатие и смена формата"),
    ("yt", "youtube", "YouTube, VK и другие", "Скачать видео или музыку"),
    ("mp3", "mp3", "Видео → MP3", "Извлечь звуковую дорожку"),
    ("trim", "trim", "Нарезка аудио", "Вырезать фрагмент"),
    ("dev", "dev", "Dev-карман", "JSON, Diff, пароли и хеши"),
    ("pipette", "pipette", "Пипетка", "Цвет с экрана в HEX, RGB и HSL"),
)


def _narrow_label(text, role):
    result = label(text, role)
    result.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    return result


class CaptureCard(SilkHeroBanner):
    requested = Signal(str)

    def __init__(self, video: bool):
        super().__init__()
        self.video = video
        self.setMinimumHeight(159)
        self.setMaximumHeight(202)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        column = QVBoxLayout(self)
        column.setContentsMargins(13, 11, 13, 13)
        column.setSpacing(4)
        head = QHBoxLayout()
        head.addWidget(SkeuoIconLabel("record" if video else "shots", 48))
        head.addStretch()
        self.key = label("", "Keycap")
        head.addWidget(self.key)
        column.addLayout(head)
        column.addStretch()
        column.addWidget(label("Запись экрана" if video else "Снимок экрана", "CaptureTitle"))
        self.note = label("Видео MP4 или GIF" if video else "В буфер или в редактор", "QuickHint")
        column.addWidget(self.note)
        column.addStretch()
        row = QHBoxLayout()
        row.setSpacing(7)
        self.area = command("Область", "record_area" if video else "area",
                            lambda: self.requested.emit("area"),
                            role="RecordQuick" if video else "ShotQuick", variant="on_accent",
                            tip="Записать область" if video else "Выделить область")
        self.full = command("Весь экран", "record_screen" if video else "screen",
                            lambda: self.requested.emit("full"),
                            tip="Записать весь экран" if video else "Скриншот всего экрана")
        for btn, weight in ((self.area, 10), (self.full, 11)):
            btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            btn.setFixedHeight(38)
            row.addWidget(btn, weight)
        column.addLayout(row)

    def set_theme(self, theme_name, accent_name=None):
        super().set_theme(theme_name, accent_name)
        if self.video:
            dark = self._theme["is_dark"]
            self._theme.update(
                hero_bg_1="#191827" if dark else "#f7f4fd",
                hero_bg_2="#272039" if dark else "#f0eafa",
                accent="#b687f0" if dark else "#8851cf", accent_2="#f2b75c",
            )

    def set_recording(self, active):
        self.area.setText("  Стоп" if active else "  Область")
        self.area.setToolTip("Остановить запись" if active else "Записать область")
        bind_icon(self.area, "record_stop" if active else "record_area", 18, "on_accent")
        self.full.setEnabled(not active)


class OverviewPage(QWidget):
    navigate_requested = Signal(str)
    capture_requested = Signal(str)
    record_requested = Signal(str)
    pick_color_requested = Signal()
    open_folder_requested = Signal(str)
    configure_modules = Signal()
    configure_keys = Signal()
    module_menu = Signal(str, QWidget, object)

    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._conflicts = {}
        self.setObjectName("QuickStart")
        self.body = QHBoxLayout(self)
        self.body.setSpacing(16)
        self.left = QVBoxLayout()
        self.body.addLayout(self.left, 63)
        title = QHBoxLayout()
        title.addWidget(label("Быстрый старт", "StartTitle"))
        title.addStretch()
        title.addWidget(SkeuoIconLabel("screens", 18))
        self.monitors = label("", "QuickHint")
        title.addWidget(self.monitors)
        self.left.addLayout(title)

        self.capture_row = QHBoxLayout()
        self.capture_row.setSpacing(12)
        self.shots = CaptureCard(False)
        self.video = CaptureCard(True)
        self.shots.requested.connect(self.capture_requested)
        self.video.requested.connect(self.record_requested)
        self.capture_row.addWidget(self.shots, 1)
        self.capture_row.addWidget(self.video, 1)
        self.left.addLayout(self.capture_row, 4)
        self._build_shortcuts()
        self._build_history()
        self._build_tools()
        self._adapt()
        self.apply_enabled_modules()

    def _build_shortcuts(self):
        self.shortcuts = QFrame()
        self.shortcuts.setObjectName("QuickSection")
        deck = QHBoxLayout(self.shortcuts)
        deck.setContentsMargins(13, 10, 13, 10)
        deck.setSpacing(12)
        library = QVBoxLayout()
        library.setSpacing(5)
        library.addWidget(label("Рабочие папки", "QuickSectionTitle"))
        self.folder_grid = QGridLayout()
        self.folder_grid.setVerticalSpacing(1)
        self.folder_grid.setHorizontalSpacing(5)
        self.folder_buttons = {}
        for category, module, name in FOLDERS:
            btn = FolderButton(category, name)
            btn.clicked.connect(lambda checked=False, key=category: self.open_folder_requested.emit(key))
            self.folder_buttons[category] = btn
        library.addLayout(self.folder_grid)
        library.addStretch()
        deck.addLayout(library)
        deck.addStretch()
        self.split = QFrame()
        self.split.setObjectName("QuickDivider")
        self.split.setFixedWidth(1)
        deck.addWidget(self.split)
        self.key_box = QFrame()
        self.key_box.setObjectName("ClearFrame")
        keys = QVBoxLayout(self.key_box)
        keys.setContentsMargins(0, 0, 0, 0)
        keys.setSpacing(3)
        head = QHBoxLayout()
        head.addWidget(label("Горячие клавиши", "QuickSectionTitle"))
        head.addStretch()
        edit = command("", "settings", self.configure_keys.emit, role="QuickIcon",
                       tip="Настроить горячие клавиши", size=16)
        edit.setFixedSize(24, 24)
        head.addWidget(edit)
        keys.addLayout(head)
        self.key_rows = {}
        for action, module, attr, title in SHORTCUTS:
            row = QFrame()
            row.setObjectName("ClearFrame")
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(6)
            line.addWidget(label(title, "QuickHint"))
            line.addStretch()
            cap = label("", "Keycap")
            line.addWidget(cap)
            self.key_rows[action] = (row, cap)
            keys.addWidget(row)
        keys.addStretch()
        deck.addWidget(self.key_box)
        self.left.addWidget(self.shortcuts)

    def _build_history(self):
        card, column, header = section("Последние действия", pad=12, spacing=4)
        self.clear_act_btn = command("Очистить", "clear", self._clear_activity, role="QuickLink", size=16)
        self.clear_act_btn.setFixedHeight(26)
        header.addWidget(self.clear_act_btn)
        column.addWidget(make_divider())
        self.activity_scroll = QScrollArea()
        self.activity_scroll.setObjectName("ActivityScroll")
        self.activity_scroll.setWidgetResizable(True)
        self.activity_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.activity_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.activity_scroll.setMinimumHeight(74)
        body = QWidget()
        body.setObjectName("ActivityBody")
        self.activity_layout = QVBoxLayout(body)
        self.activity_layout.setContentsMargins(0, 0, 0, 0)
        self.activity_layout.setSpacing(0)
        self.empty = label("Здесь появятся результаты работы с инструментами.", "QuickHint")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.activity_layout.addWidget(self.empty)
        self.activity_scroll.setWidget(body)
        self.clear_act_btn.setEnabled(False)
        column.addWidget(self.activity_scroll, 1)
        self.left.addWidget(card, 6)

    def _build_tools(self):
        self.panel, column, _ = section("Инструменты", spacing=3)
        self.panel.setMaximumWidth(395)
        self.panel.setMinimumWidth(288)
        self.panel.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.tools = {}
        for key, icon, title, desc in TOOLS:
            btn = RowButton(title, spacing=11)
            btn.line.addWidget(SkeuoIconLabel(icon, 40))
            text = QVBoxLayout()
            text.setSpacing(3)
            text.addWidget(label(title, "ToolTitle"))
            text.addWidget(_narrow_label(desc, "ToolHint"))
            btn.line.addLayout(text, 1)
            btn.line.addWidget(SkeuoIconLabel("right", 15))
            btn.setMaximumHeight(66)
            btn.setToolTip(desc)
            btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            btn.customContextMenuRequested.connect(
                lambda pos, k=key, b=btn: self.module_menu.emit(k, b, pos))
            if key == "pipette":
                btn.clicked.connect(self.pick_color_requested.emit)
            else:
                btn.clicked.connect(lambda checked=False, k=key: self.navigate_requested.emit(k))
            self.tools[key] = btn
            column.addWidget(btn, 1)
        self.restore = command("Настроить модули", "modules", self.configure_modules.emit)
        column.addWidget(self.restore)
        column.addStretch()
        column.addWidget(make_divider())
        self.root_button = RowButton("Рабочая папка", margins=(7, 7, 7, 4))
        self.root_button.line.addWidget(SkeuoIconLabel("folder", 29))
        details = QVBoxLayout()
        details.setSpacing(2)
        details.addWidget(label("Рабочая папка", "ToolHint"))
        self.root_label = _narrow_label("", "PathLabel")
        details.addWidget(self.root_label)
        self.root_button.line.addLayout(details, 1)
        self.root_button.line.addWidget(SkeuoIconLabel("external", 18))
        self.root_button.clicked.connect(lambda: self.open_folder_requested.emit("workspace"))
        column.addWidget(self.root_button)
        self.body.addWidget(self.panel, 37)

    def _adapt(self):
        small = self.height() < 645
        self.body.setContentsMargins(14 if small else 22, 8 if small else 16,
                                     14 if small else 22, 9 if small else 18)
        self.left.setSpacing(8 if small else 12)
        self.key_box.setMinimumWidth(205 if self.width() < 980 else 247)
        self.root_label.setText(self.root_label.fontMetrics().elidedText(
            self.settings.get_workspace_root(), Qt.TextElideMode.ElideMiddle,
            max(160, self.panel.width() - 124)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._adapt()

    def apply_enabled_modules(self):
        enabled = self.settings.is_module_enabled
        self.shots.setVisible(enabled("shots"))
        self.video.setVisible(enabled("video"))
        for key, button in self.tools.items():
            button.setVisible(enabled(key))
        self.restore.setVisible(not any(enabled(key) for key in self.tools))
        for button in self.folder_buttons.values():
            self.folder_grid.removeWidget(button)
        i = 0
        for category, module, _ in FOLDERS:
            button = self.folder_buttons[category]
            if enabled(module):
                self.folder_grid.addWidget(button, i // 2, i % 2)
                i += 1
            else:
                button.setParent(self.shortcuts)
            button.setVisible(enabled(module))
        for action, module, _, _ in SHORTCUTS:
            self.key_rows[action][0].setVisible(enabled(module))
        has_keys = any(enabled(m) for _, m, _, _ in SHORTCUTS)
        self.split.setVisible(has_keys)
        self.key_box.setVisible(has_keys)
        self.shortcuts.setVisible(i > 0 or has_keys)
        self.refresh_from_settings()

    def apply_theme(self, theme_name, accent_name):
        self.shots.set_theme(theme_name, accent_name)
        self.video.set_theme(theme_name, accent_name)

    def set_hotkey_errors(self, errors):
        self._conflicts = errors
        self.refresh_from_settings()

    def refresh_from_settings(self):
        count = len(QGuiApplication.screens())
        unit = "монитор" if count == 1 else "монитора" if 2 <= count <= 4 else "мониторов"
        self.monitors.setText(f"{count} {unit}")
        for action, module, attr, _ in SHORTCUTS:
            preset = getattr(self.settings, attr)
            error = self._conflicts.get(action, "")
            set_keycap(self.key_rows[action][1], preset, error)
            if action in ("area", "rec"):
                cap = self.shots.key if action == "area" else self.video.key
                set_keycap(cap, preset, error)
                cap.setVisible(preset != "none")
        for button in self.folder_buttons.values():
            button.refresh_path(self.settings)
        self.root_button.setToolTip(self.settings.get_workspace_root())
        self._adapt()

    def set_shots_count(self, count):
        self.tools["shots"].setToolTip(tr("Скриншоты") + f"  ·  {count}")

    def set_yt_dlp_version(self, version):
        self.tools["yt"].setToolTip(tr("Скачать видео или музыку") + "  ·  yt-dlp " + version)

    def add_activity(self, icon, title, tool_label, meta="", callback=None):
        """Only tool result signals reach this slot. Navigation never adds history."""
        key = {"✂": "shots", "▶": "youtube", "♫": "mp3", "〰": "trim"}.get(icon, icon)
        if key not in {"shots", "record", "video", "images", "youtube", "mp3", "trim", "dev", "pipette"}:
            return
        row = RowButton(title, margins=(4, 0, 5, 0), spacing=10, role="HistoryRow")
        row.setFixedHeight(38)
        row.line.addWidget(SkeuoIconLabel(key, 18))
        row.line.addWidget(_narrow_label(title, "PathLabel"), 1)
        if meta:
            row.line.addWidget(label(meta, "QuickHint"))
        row.line.addWidget(label(datetime.now().strftime("%H:%M"), "QuickHint"))
        row.setToolTip(tr(tool_label) + "\n" + tr(title))
        if callback:
            row.line.addWidget(SkeuoIconLabel("edit" if key == "shots" else "external", 15))
            row.clicked.connect(lambda: callback())
        else:
            row.setCursor(Qt.CursorShape.ArrowCursor)
            row.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.empty.hide()
        self.activity_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.activity_layout.insertWidget(0, row)
        self.clear_act_btn.setEnabled(True)
        self.activity_scroll.verticalScrollBar().setValue(0)

    def _clear_activity(self):
        while self.activity_layout.count() > 1:
            item = self.activity_layout.takeAt(0).widget()
            item.hide()
            item.deleteLater()
        self.activity_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.empty.show()
        self.clear_act_btn.setEnabled(False)
