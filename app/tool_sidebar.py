"""Persistent tool navigation shared by Quick Start, tools and settings."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from .config import APP_VERSION, AppSettings, MCP_TOOLS
from .i18n import tr
from .icons import SkeuoIconLabel
from .quick_controls import RowButton, command, label
from .styles import make_divider

TOOL_GROUPS = ((
    ("shots", "shots", "Скриншоты", "Область, весь экран и редактор"),
    ("video", "record", "Запись экрана", "Запись в MP4 и GIF"),
), (
    ("compress", "video", "Сжатие видео", "Размер, качество, звук и GIF"),
    ("video_trim", "video_cut", "Нарезка видео", "Выбрать фрагмент и сохранить в MP4"),
    ("mp3", "mp3", "Видео → MP3", "Извлечь звуковую дорожку"),
    ("trim", "trim", "Нарезка аудио", "Вырезать фрагмент"),
), (
    ("yt", "youtube", "YouTube, VK и другие", "Скачать видео или музыку"),
), (
    ("images", "images", "Изображения", "Сжатие и смена формата"),
    ("dev", "dev", "Dev-карман", "JSON, Diff, пароли и хеши"),
    ("pipette", "pipette", "Пипетка", "Цвет с экрана в HEX, RGB и HSL"),
))


TOOL_HELP = {
    "shots": "Выделите область, снимите один монитор или все сразу. Откройте снимок в редакторе, чтобы добавить стрелки, текст или размытие. По правому клику доступны копирование и сохранение.",
    "video": "Запишите область или весь экран в MP4 или GIF. Перед стартом можно включить звук компьютера и микрофон для MP4. Частоту кадров и запись курсора можно изменить в настройках.",
    "compress": "Выберите ролик с компьютера или из библиотеки. Уменьшите размер файла, уберите звук или сохраните GIF. Для отдельного фрагмента откройте «Нарезку видео».",
    "images": "Добавьте файлы с компьютера или скриншоты из библиотеки. Выберите размер, качество и формат для всей очереди. После конвертации в списке останутся только необработанные файлы.",
    "yt": "Для YouTube, VK и Rutube сначала проверьте ссылку без cookies. У каждого сервиса свои правила. Сохраняйте только то, что вам разрешено скачивать. Сайт видит ваш IP, а с cookies может связать запросы с аккаунтом и заблокировать его. В настройках загрузчика можно изменить паузу и порог подтверждения плейлиста.",
    "mp3": "Выберите одно или несколько видео и задайте битрейт. Звуковая дорожка каждого ролика сохранится в отдельный MP3. Исходные видео останутся без изменений.",
    "trim": "Откройте аудио или видео. Перетащите маркеры на звуковой волне или введите время начала и конца. Прослушайте фрагмент и сохраните его в отдельный MP3.",
    "video_trim": "Выберите видео и задайте начало и конец фрагмента на шкале времени. Посмотрите отрывок и сохраните его в новый MP4 со звуком или без него. Исходник останется без изменений.",
    "dev": "Сравнивайте тексты, форматируйте JSON, работайте с Base64 и JWT, создавайте пароли, считайте хеши и переводите метки времени. Данные обрабатываются на компьютере.",
    "pipette": "Наведите лупу на точку экрана и щёлкните, чтобы скопировать цвет. В Dev-кармане можно посмотреть его в HEX, RGB и HSL.",
}


class ToolSidebar(QFrame):
    navigate_requested = Signal(str)
    pick_color_requested = Signal()
    open_folder_requested = Signal(str)
    configure_modules = Signal()
    update_requested = Signal()
    mcp_requested = Signal(str)
    module_menu = Signal(str, QWidget, object)

    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setObjectName("QuickSection")
        self._compact = None
        column = QVBoxLayout(self)
        column.setContentsMargins(12, 12, 12, 12)
        column.setSpacing(3)
        self.home_button = RowButton("Быстрый старт", margins=(10, 3, 10, 3), spacing=10)
        self.home_button.line.addWidget(SkeuoIconLabel("overview", 21))
        self.home_button.line.addWidget(label("Быстрый старт", "ToolTitle"))
        self.home_button.line.addStretch()
        self.home_button.setFixedHeight(36)
        self.home_button.clicked.connect(lambda: self.navigate_requested.emit("overview"))
        column.addWidget(self.home_button)
        self.group_lines = {}
        self.tools = {}
        self._titles = []
        self._icons = []
        self._details = []
        self._counts = {}
        self.help_buttons = {}
        self.mcp_buttons = {}
        for group in TOOL_GROUPS:
            line = make_divider()
            line.setFixedHeight(1)
            self.group_lines[tuple(item[0] for item in group)] = line
            column.addWidget(line)
            for key, icon, title, desc in group:
                self._add_tool(key, icon, title, desc)
        column.addStretch()
        self._build_footer(column)

    def _add_tool(self, key, icon, title, desc):
        btn = RowButton(title, spacing=11)
        mark = SkeuoIconLabel(icon, 40)
        mark.setScaledContents(True)
        self._icons.append(mark)
        btn.line.addWidget(mark)
        text = QVBoxLayout()
        text.setSpacing(3)
        heading = QHBoxLayout()
        heading.setSpacing(6)
        tool_title = label(title, "ToolTitle")
        self._titles.append(tool_title)
        heading.addWidget(tool_title)
        if key == "yt":
            self.yt_title = tool_title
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
        if key in MCP_TOOLS:
            mcp = command("", "mcp", lambda checked=False, k=key: self.mcp_requested.emit(k),
                          role="QuickIcon", tip="Доступ агентов по MCP")
            mcp.setAccessibleName("MCP · " + tr(title))
            mcp.setFixedSize(24, 26)
            self.mcp_buttons[key] = mcp
            btn.line.addWidget(mcp)
        info = command("", "info", lambda checked=False, k=key: self._show_help(k),
                       role="QuickIcon", tip="Что умеет инструмент?")
        info.setAccessibleName(tr("Что умеет инструмент?") + " " + tr(title))
        info.setFixedSize(26, 26)
        self.help_buttons[key] = info
        btn.line.addWidget(info)
        self._details.append(hint)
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
        self.layout().addWidget(btn, 1)

    def _build_footer(self, column):
        self.update_panel = QFrame()
        self.update_panel.setObjectName("UpdatePanel")
        update_layout = QVBoxLayout(self.update_panel)
        update_layout.setContentsMargins(6, 5, 6, 6)
        update_layout.setSpacing(4)
        self.update_label = label("", "FolderName")
        self.update_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        update_layout.addWidget(self.update_label)
        self.update_btn = command("", "update", self.update_requested.emit, role="UpdateAction", size=16)
        update_layout.addWidget(self.update_btn)
        column.addWidget(self.update_panel)
        self.show_update("", False, False, -1)
        self.modules_btn = command("Настроить модули", "modules", self.configure_modules.emit,
                                   role="QuickLink", tip="Включить или скрыть инструменты в меню и мини-трее")
        self.modules_btn.setFixedHeight(32)
        column.addWidget(self.modules_btn)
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
        self.refresh_mcp()

    def refresh_mcp(self):
        for key, button in self.mcp_buttons.items():
            active = self.settings.mcp_enabled and key in self.settings.mcp_tools
            button.setToolTip("MCP включён. Настроить доступ" if active else "Подключить агента по MCP")
            button.setProperty("connected", active)
            button.style().unpolish(button)
            button.style().polish(button)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_rows()
        self._elide_path()

    def show_update(self, version: str, has_asset: bool, checking: bool, progress: int, status: str = "") -> None:
        title = tr(status or "Обновления") + f"  ·  v{APP_VERSION}"
        action = tr("Проверить обновления")
        if version:
            title = tr(f"Доступно обновление v{version}")
            action = tr("Начать обновление" if has_asset else "Открыть релиз")
        if checking:
            action = tr("Проверка…")
        elif progress >= 0:
            action = tr("Загрузка") + f"  {progress}%"
        self.update_label.setText(title)
        self.update_btn.setText("  " + action)
        self.update_btn.setAccessibleName(action)
        self.update_btn.setEnabled(progress < 0 and not checking)
        self.update_btn.setProperty("available", bool(version))
        self.update_btn.style().unpolish(self.update_btn)
        self.update_btn.style().polish(self.update_btn)

    def _fit_rows(self):
        compact = self.width() < 310 or self.height() < 646
        self.layout().setSpacing(1 if self.height() < 720 else 3)
        if compact != self._compact:
            self._compact = compact
            self.yt_title.setText("YouTube, VK…" if compact else "YouTube, VK и другие")
            inset = 6 if compact else 12
            self.layout().setContentsMargins(inset, 8, inset, 8)
            for title in self._titles:
                title.setProperty("compact", compact)
                title.style().unpolish(title)
                title.style().polish(title)
                title.updateGeometry()
            self._counts["mp3"].setVisible(not compact and bool(self._counts["mp3"].text()))
            for mark in self._icons:
                size = 26 if compact else 36
                mark.setFixedSize(size, size)
            for item in self._details:
                item.setVisible(not compact)
            for btn in self.tools.values():
                margin = 4 if compact else 6
                btn.line.setContentsMargins(margin, 2, margin, 2)
                btn.line.setSpacing(3 if compact else 9)

    def _show_help(self, key):
        anchor = self.help_buttons[key]
        popup = QFrame(self, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        popup.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        popup.setObjectName("QuickSection")
        popup.setStyleSheet(self.styleSheet())
        popup.setFixedWidth(338)
        content = QVBoxLayout(popup)
        content.setContentsMargins(16, 12, 14, 16)
        content.setSpacing(9)
        head = QHBoxLayout()
        head.addWidget(label(self.tools[key].accessibleName(), "QuickSectionTitle"))
        head.addStretch()
        close = command("", "close", popup.close, role="QuickIcon", tip="Закрыть")
        close.setFixedSize(26, 26)
        head.addWidget(close)
        content.addLayout(head)
        description = QLabel(TOOL_HELP[key])
        description.setWordWrap(True)
        content.addWidget(description)
        popup.adjustSize()
        bounds = anchor.screen().availableGeometry()
        point = anchor.mapToGlobal(QPoint(-popup.width() - 8, -8))
        popup.move(max(bounds.left(), point.x()), max(bounds.top(), min(point.y(), bounds.bottom() - popup.height())))
        popup.show()

    def refresh_path(self):
        self.root_button.setToolTip(self.settings.get_workspace_root())
        self._elide_path()

    def _elide_path(self):
        self.root_label.setText(self.root_label.fontMetrics().elidedText(
            self.root_button.toolTip(), Qt.TextElideMode.ElideMiddle, max(0, self.width() - 116)))

    def apply_enabled_modules(self):
        for key, button in self.tools.items():
            button.setVisible(self.settings.is_module_enabled(key))
        for keys, line in self.group_lines.items():
            line.setVisible(any(self.settings.is_module_enabled(k) for k in keys))
        active = sum(self.settings.is_module_enabled(k) for k in self.tools)
        self.modules_btn.setText("  " + tr("Модули") + f"  {active}/{len(self.tools)}")

    def set_current_page(self, page_key: str):
        for key, button in {"overview": self.home_button, **self.tools}.items():
            active = key == page_key
            if button.property("active") != active:
                button.setProperty("active", active)
                button.style().unpolish(button)
                button.style().polish(button)
                button.update()

    def set_count(self, key: str, value: int):
        counter = self._counts[key]
        counter.setText(str(value) if value > 0 else "")
        counter.setVisible(value > 0 and not (key == "mp3" and self._compact))

    def set_yt_dlp_version(self, version):
        self.tools["yt"].setToolTip(tr("Скачать видео или музыку") + "  ·  yt-dlp " + version)
