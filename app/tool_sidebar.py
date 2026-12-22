"""Persistent tool navigation shared by Quick Start, tools and settings."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from .config import AppSettings
from .i18n import tr
from .icons import SkeuoIconLabel
from .quick_controls import RowButton, command, label
from .styles import make_divider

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


class ToolSidebar(QFrame):
    navigate_requested = Signal(str)
    pick_color_requested = Signal()
    open_folder_requested = Signal(str)
    configure_modules = Signal()
    module_menu = Signal(str, QWidget, object)

    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setObjectName("QuickSection")
        self._compact = None
        column = QVBoxLayout(self)
        column.setContentsMargins(12, 12, 12, 12)
        column.setSpacing(3)
        self.home_button = command("Быстрый старт", "overview", lambda: self.navigate_requested.emit("overview"),
                                   role="QuickLink", variant="tile", size=17, tip="Быстрый старт")
        self.home_button.setFixedHeight(28)
        column.addWidget(self.home_button, alignment=Qt.AlignmentFlag.AlignLeft)

        self.tools = {}
        self._icons = []
        self._details = []
        self._counts = {}
        for key, icon, title, desc in TOOLS:
            btn = RowButton(title, spacing=11)
            mark = SkeuoIconLabel(icon, 40)
            mark.setScaledContents(True)
            self._icons.append(mark)
            btn.line.addWidget(mark)
            text = QVBoxLayout()
            text.setSpacing(3)
            heading = QHBoxLayout()
            heading.setSpacing(6)
            heading.addWidget(label(title, "ToolTitle"))
            if key in ("shots", "mp3"):
                count = label("", "QuickHint")
                count.hide()
                self._counts[key] = count
                heading.addWidget(count)
            heading.addStretch()
            text.addLayout(heading)
            hint = label(desc, "ToolHint")
            hint.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            text.addWidget(hint)
            btn.line.addLayout(text, 1)
            arrow = SkeuoIconLabel("right", 15)
            btn.line.addWidget(arrow)
            self._details.extend((hint, arrow))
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
        self.root_label = label("", "PathLabel")
        self.root_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        details.addWidget(self.root_label)
        self.root_button.line.addLayout(details, 1)
        self.root_button.line.addWidget(SkeuoIconLabel("external", 18))
        self.root_button.clicked.connect(lambda: self.open_folder_requested.emit("workspace"))
        column.addWidget(self.root_button)
        self.refresh_path()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.width() < 310
        if compact != self._compact:
            self._compact = compact
            inset = 6 if compact else 12
            self.layout().setContentsMargins(inset, 12, inset, 12)
            for mark in self._icons:
                size = 30 if compact else 40
                mark.setFixedSize(size, size)
            for item in self._details:
                item.setVisible(not compact)
            for btn in self.tools.values():
                margin = 4 if compact else 6
                btn.line.setContentsMargins(margin, 4, margin, 4)
                btn.line.setSpacing(5 if compact else 11)
        self._elide_path()

    def refresh_path(self):
        self.root_button.setToolTip(self.settings.get_workspace_root())
        self._elide_path()

    def _elide_path(self):
        self.root_label.setText(self.root_label.fontMetrics().elidedText(
            self.root_button.toolTip(), Qt.TextElideMode.ElideMiddle, max(0, self.width() - 116)))

    def apply_enabled_modules(self):
        for key, button in self.tools.items():
            button.setVisible(self.settings.is_module_enabled(key))
        self.restore.setVisible(not any(self.settings.is_module_enabled(k) for k in self.tools))

    def set_current_page(self, page_key: str):
        for key, button in self.tools.items():
            active = key == page_key
            if button.property("active") != active:
                button.setProperty("active", active)
                button.style().unpolish(button)
                button.style().polish(button)
                button.update()

    def set_count(self, key: str, value: int):
        counter = self._counts[key]
        counter.setText(str(value))
        counter.setVisible(value > 0)

    def set_yt_dlp_version(self, version):
        self.tools["yt"].setToolTip(tr("Скачать видео или музыку") + "  ·  yt-dlp " + version)
