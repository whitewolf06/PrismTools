"""Native MCP configuration and per-tool instructions."""

from dataclasses import replace

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget,
)

from .config import AppSettings, MCP_FOLDERS, MCP_TOOLS, save_settings
from .i18n import tr
from .mcp_access import client_config
from .quick_controls import command, label, section
from .styles import SegmentedControl, ToggleSwitch, apply_windows_titlebar_theme, get_app_stylesheet

TOOLS = {
    "compress": ("Сжатие видео", "compress_video", "Агент может сжать ролик, убрать звук или сделать GIF. Исходное видео останется на месте."),
    "mp3": ("Видео → MP3", "video_to_mp3", "Агент может сохранить всю звуковую дорожку видео в MP3 и выбрать битрейт от 128 до 320 кбит/с."),
    "trim": ("Нарезка аудио", "trim_audio", "Агент может вырезать звук из аудио или видео и сохранить фрагмент в MP3."),
    "video_trim": ("Нарезка видео", "trim_video", "Агент может вырезать фрагмент видео и сохранить новый MP4 со звуком или без него."),
    "yt": ("YouTube", "download_youtube", "Агент может скачать одно публичное видео с YouTube или его звук в MP3. Без плейлистов и cookies браузера."),
}
FOLDERS = {
    "workspace": "Рабочая папка", "shots": "Скриншоты", "rec": "Записи", "video": "Готовые видео",
    "img": "Изображения", "yt": "Загрузки", "mp3": "MP3", "trim": "Фрагменты",
}


def note(text):
    widget = QLabel(text)
    widget.setObjectName("MutedLabel")
    widget.setWordWrap(True)
    return widget


class McpDialog(QDialog):
    def __init__(self, settings: AppSettings, tool="", parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Доступ агентов по MCP")
        self.setStyleSheet(get_app_stylesheet(settings.ui_theme, settings.ui_accent))
        self.resize(690, min(704, self.screen().availableGeometry().height() - 60))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(10)
        head = QHBoxLayout()
        head.addWidget(label("Разрешить доступ по MCP", "DropTitle"))
        head.addStretch()
        self.enabled = ToggleSwitch(settings.mcp_enabled)
        self.enabled.setAccessibleName(tr("Разрешить доступ по MCP"))
        head.addWidget(self.enabled)
        outer.addLayout(head)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        col = QVBoxLayout(body)
        col.setContentsMargins(0, 0, 6, 0)
        col.setSpacing(10)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        if tool in TOOLS:
            title, function, description = TOOLS[tool]
            col.addWidget(label(f"{tr(title)}  ·  {function}", "SectionTitle"))
            col.addWidget(note(description))
        else:
            col.addWidget(note("Агент запускает локальный сервер через stdio. PrismTools можно закрыть. Доступ к экрану, микрофону и буферу обмена не предоставляется."))

        self.tools = {}
        self.folders = {}
        access, layout, _ = section("Инструменты и папки", pad=13, spacing=9)
        tools = QGridLayout()
        tools.setVerticalSpacing(8)
        for index, key in enumerate(MCP_TOOLS):
            name, function, description = TOOLS[key]
            check = QCheckBox(name)
            check.setToolTip(function + "\n" + tr(description))
            check.setChecked(key in settings.mcp_tools)
            if not settings.is_module_enabled(key):
                check.setEnabled(False)
                check.setToolTip("Сначала включите инструмент в разделе «Модули».")
            tools.addWidget(check, index // 3, index % 3)
            self.tools[key] = check
        layout.addLayout(tools)
        layout.addWidget(note("Агент видит названия медиафайлов и их свойства. Отметьте папки с исходниками и результатами. Наведите курсор на папку, чтобы увидеть путь."))
        folders = QGridLayout()
        folders.setVerticalSpacing(8)
        for index, key in enumerate(MCP_FOLDERS):
            check = QCheckBox(FOLDERS[key])
            check.setChecked(key in settings.mcp_folders)
            check.setToolTip(settings.get_category_dir(key))
            folders.addWidget(check, index // 4, index % 4)
            self.folders[key] = check
        layout.addLayout(folders)
        layout.addWidget(note("Права действуют на папку целиком. Если у двух категорий один путь, достаточно разрешить одну для просмотра. Подпапки не сканируются."))
        col.addWidget(access)

        setup, layout, top = section("Как подключить", pad=13, spacing=9)
        self.format = SegmentedControl([("toml", "Codex"), ("json", "JSON")])
        top.addWidget(self.format)
        self.hint = note("")
        layout.addWidget(self.hint)
        self.code = QPlainTextEdit()
        self.code.setObjectName("CodeEdit")
        self.code.setReadOnly(True)
        self.code.setFixedHeight(110)
        layout.addWidget(self.code)
        self.copy_btn = command("Копировать конфигурацию", "copy", self.copy_config, role="SoftSmallButton")
        layout.addWidget(self.copy_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(note("Переподключите клиент и попросите агента вызвать list_folders, затем list_media для rec. Для нарезки укажите файл, начало и конец в секундах."))
        col.addWidget(setup)
        col.addStretch()
        foot = QHBoxLayout()
        self.state = note("")
        foot.addWidget(self.state, 1)
        foot.addWidget(command("Закрыть", "", self.accept, role="SmallButton"))
        outer.addLayout(foot)
        self.format.changed.connect(self.set_format)
        self.set_format("toml")
        self.update_state()
        for check in [self.enabled, *self.tools.values(), *self.folders.values()]:
            check.toggled.connect(self.save)

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_titlebar_theme(self, self.settings.ui_theme == "dark")

    def set_format(self, fmt):
        self.hint.setText(
            "Включите доступ выше. Добавьте блок в ~/.codex/config.toml. Если секция prismtools уже есть, замените её."
            if fmt == "toml" else
            "Включите доступ выше. Добавьте prismtools в раздел mcpServers вашего клиента. Сохраните остальные серверы.")
        self.code.setPlainText(client_config(fmt))
        self.copy_btn.setText("  " + tr("Копировать конфигурацию"))

    def copy_config(self):
        QApplication.clipboard().setText(self.code.toPlainText())
        self.copy_btn.setText("  " + tr("Скопировано"))

    def update_state(self):
        if not self.enabled.isChecked():
            self.state.setText("Доступ выключен")
        elif not self.settings.mcp_folders:
            self.state.setText("Выберите хотя бы одну папку.")
        else:
            self.state.setText("Доступ включён. Изменения действуют со следующего запроса.")

    def save(self, checked):
        candidate = replace(
            self.settings, mcp_enabled=self.enabled.isChecked(),
            mcp_tools=[key for key, check in self.tools.items() if check.isChecked()],
            mcp_folders=[key for key, check in self.folders.items() if check.isChecked()],
        )
        if not save_settings(candidate):
            # The server reads its permissions from disk. Do not show an unsaved revocation.
            control = self.sender()
            with QSignalBlocker(control):
                control.setChecked(not checked)
            self.state.setText("Не удалось сохранить права MCP. Проверьте доступ к файлу настроек.")
            return
        self.settings.mcp_enabled = candidate.mcp_enabled
        self.settings.mcp_tools = candidate.mcp_tools
        self.settings.mcp_folders = candidate.mcp_folders
        self.update_state()
