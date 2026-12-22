"""Native MCP configuration and per-tool instructions."""

from dataclasses import replace

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox,
    QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget,
)

from .config import AppSettings, MCP_FOLDERS, MCP_TOOLS, save_settings
from .i18n import tr
from .mcp_access import SKILL_URI, client_config
from .mcp_setup import ConfigConflict, apply_codex_setup, codex_config_path, plan_codex_setup
from .quick_controls import command, label, section
from .styles import SegmentedControl, ToggleSwitch, apply_windows_titlebar_theme, get_app_stylesheet, make_divider, set_banner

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


class McpPanel(QWidget):
    """The same permissions and connection controls in Settings and the tool dialog."""

    changed = Signal()

    def __init__(self, settings: AppSettings, tool="", parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setObjectName("McpPanel")
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        col.setAlignment(Qt.AlignmentFlag.AlignTop)
        if tool in TOOLS:
            title, function, description = TOOLS[tool]
            col.addWidget(label(f"{tr(title)}  ·  {function}", "SectionTitle"))
            col.addWidget(note(description))

        access, layout, top = section("Доступ агентов по MCP", pad=14, spacing=8)
        self.enabled = ToggleSwitch(settings.mcp_enabled)
        self.enabled.setAccessibleName(tr("Разрешить доступ по MCP"))
        top.addWidget(self.enabled)
        self.state = note("")
        layout.addWidget(self.state)
        self.tools = {}
        self.folders = {}
        self._make_group(layout, "Инструменты", self.tools, {k: TOOLS[k][0] for k in MCP_TOOLS})
        layout.addWidget(make_divider())
        self._make_group(layout, "Рабочие папки", self.folders, FOLDERS)
        layout.addWidget(note("Выберите папки с исходниками и результатами. Наведите курсор на название, чтобы увидеть путь. Подпапки не сканируются."))
        layout.addWidget(note("Если у двух категорий один путь, достаточно открыть доступ к одной из них."))
        col.addWidget(access)

        setup, content, _ = section("Подключение и навык", pad=14, spacing=9)
        content.addWidget(note("Codex запустит PrismTools MCP на этом компьютере через stdio. Кнопка добавит сервер в config.toml и установит общий навык prismtools."))
        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.connect_btn = command("Подключить Codex", "mcp", self.connect_codex, role="SoftSmallButton")
        self.prompt_btn = command("Скопировать запрос", "copy", self.copy_prompt, role="SmallButton",
                                  tip="Отправьте этот текст агенту, который может настраивать свой MCP-клиент.")
        self.manual_btn = command("Вручную", "", self.toggle_manual, role="SmallButton")
        self.manual_btn.setCheckable(True)
        for button in (self.connect_btn, self.prompt_btn, self.manual_btn):
            actions.addWidget(button)
        actions.addStretch()
        content.addLayout(actions)
        self.feedback = note("")
        content.addWidget(self.feedback)
        self.feedback.hide()
        self.manual = QWidget()
        extra = QVBoxLayout(self.manual)
        extra.setContentsMargins(0, 2, 0, 0)
        self.format = SegmentedControl([("toml", "Codex"), ("json", "JSON")])
        extra.addWidget(self.format, alignment=Qt.AlignmentFlag.AlignLeft)
        self.hint = note("")
        extra.addWidget(self.hint)
        self.code = QPlainTextEdit()
        self.code.setObjectName("CodeEdit")
        self.code.setReadOnly(True)
        self.code.setFixedHeight(112)
        extra.addWidget(self.code)
        self.copy_btn = command("Копировать конфигурацию", "copy", self.copy_config, role="SoftSmallButton")
        extra.addWidget(self.copy_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        extra.addWidget(note("После подключения агент может получить SKILL.md командой get_skill. Для проверки доступа вызовите list_folders."))
        content.addWidget(self.manual)
        self.manual.hide()
        col.addWidget(setup)
        self.format.changed.connect(self.set_format)
        self.set_format("toml")
        self.refresh()
        for check in [self.enabled, *self.tools.values(), *self.folders.values()]:
            check.toggled.connect(self.save)

    def _make_group(self, layout, title, checks, names):
        row = QHBoxLayout()
        row.addWidget(label(title, "SectionTitle"))
        row.addStretch()
        for caption, value in (("Выбрать все", True), ("Снять выбор", False)):
            row.addWidget(command(caption, "", lambda _, flag=value: self.select_group(checks, flag),
                                  role="QuickLink"))
        layout.addLayout(row)
        grid = QGridLayout()
        grid.setVerticalSpacing(8)
        for index, (key, name) in enumerate(names.items()):
            check = QCheckBox(name)
            checks[key] = check
            grid.addWidget(check, index // 3, index % 3)
            grid.setColumnStretch(index % 3, 1)
        layout.addLayout(grid)

    def select_group(self, checks, value):
        for check in checks.values():
            if check.isEnabled() or not value:
                with QSignalBlocker(check):
                    check.setChecked(value)
        self.save()

    def refresh(self):
        with QSignalBlocker(self.enabled):
            self.enabled.setChecked(self.settings.mcp_enabled)
        for key, check in self.tools.items():
            _, function, description = TOOLS[key]
            available = self.settings.is_module_enabled(key)
            check.setEnabled(available)
            check.setToolTip(function + "\n" + tr(description) if available else
                             "Сначала включите инструмент в разделе «Модули».")
            with QSignalBlocker(check):
                check.setChecked(key in self.settings.mcp_tools)
        for key, check in self.folders.items():
            check.setToolTip(self.settings.get_category_dir(key))
            with QSignalBlocker(check):
                check.setChecked(key in self.settings.mcp_folders)
        if not self.settings.mcp_enabled:
            self.state.setText("Доступ выключен. Включите его, чтобы агент мог работать с выбранными файлами.")
        elif not self.settings.mcp_folders:
            self.state.setText("Выберите хотя бы одну папку.")
        else:
            self.state.setText("Доступ включён. Изменения действуют со следующего запроса.")

    def save(self):
        candidate = replace(
            self.settings, mcp_enabled=self.enabled.isChecked(),
            mcp_tools=[key for key, check in self.tools.items() if check.isChecked()],
            mcp_folders=[key for key, check in self.folders.items() if check.isChecked()],
        )
        if not save_settings(candidate):
            self.refresh()
            self.state.setText("Не удалось сохранить права MCP. Проверьте доступ к файлу настроек.")
            return
        self.settings.mcp_enabled = candidate.mcp_enabled
        self.settings.mcp_tools = candidate.mcp_tools
        self.settings.mcp_folders = candidate.mcp_folders
        self.refresh()
        self.changed.emit()

    def message(self, text, kind="success"):
        set_banner(self.feedback, text, kind)
        self.feedback.show()

    def connect_codex(self):
        try:
            changes = plan_codex_setup()
            replaced = [str(change.path) for change in changes if change.replaces]
            if replaced:
                question = tr("Уже есть подключение или навык prismtools. Заменить только настройки запуска и файлы навыка из списка?")
                answer = QMessageBox.question(self, "PrismTools", question + "\n\n" + "\n".join(replaced),
                                              QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                              QMessageBox.StandardButton.No)
                if answer != QMessageBox.StandardButton.Yes:
                    return
            apply_codex_setup(changes)
        except ConfigConflict:
            self.message("Не удалось обновить настройки Codex. Проверьте config.toml и существующее подключение prismtools.", "error")
        except (OSError, ImportError):
            self.message("Не удалось установить подключение и навык. Проверьте файлы приложения и права на запись или скопируйте запрос агенту.", "error")
        else:
            if not self.settings.mcp_enabled:
                self.message("Сервер и навык настроены. Включите доступ выше и перезапустите Codex.", "warning")
            elif changes:
                self.message("Сервер и навык настроены. Перезапустите Codex и попросите агента вызвать list_folders.")
            else:
                self.message("Сервер и навык уже настроены. Для проверки попросите агента вызвать list_folders.")

    def copy_prompt(self):
        prompt = tr("Подключи локальный сервер PrismTools по MCP через stdio на этом компьютере. Проверь путь, добавь или обнови только запись prismtools в настройках своего клиента. Сохрани остальные серверы и мои ограничения. Если настройки недоступны, объясни, что нужно сделать.")
        verify = tr("После подключения получи общий навык через get_skill или прочитай ресурс ниже. Если клиент поддерживает навыки, установи его как prismtools. Проверь доступ через list_folders. Если нужен перезапуск, сообщи об этом.")
        QApplication.clipboard().setText("\n\n".join((prompt, client_config("json"), verify, SKILL_URI)))
        self.message("Запрос скопирован. Отправьте его агенту на этом компьютере.")

    def toggle_manual(self, checked):
        self.manual.setVisible(checked)

    def set_format(self, fmt):
        self.hint.setText(
            tr("Файл настроек Codex") + "  ·  " + str(codex_config_path()) if fmt == "toml" else
            "Включите доступ выше. Добавьте prismtools в раздел mcpServers вашего клиента. Сохраните остальные серверы.")
        self.code.setPlainText(client_config(fmt))
        self.copy_btn.setText("  " + tr("Копировать конфигурацию"))

    def copy_config(self):
        QApplication.clipboard().setText(self.code.toPlainText())
        self.copy_btn.setText("  " + tr("Скопировано"))


class McpDialog(QDialog):
    def __init__(self, settings: AppSettings, tool="", parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Доступ агентов по MCP")
        self.setStyleSheet(get_app_stylesheet(settings.ui_theme, settings.ui_accent))
        self.resize(690, min(630, self.screen().availableGeometry().height() - 60))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 14)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.panel = McpPanel(settings, tool)
        scroll.setWidget(self.panel)
        outer.addWidget(scroll)
        outer.addWidget(command("Закрыть", "", self.accept, role="SmallButton"), alignment=Qt.AlignmentFlag.AlignRight)

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_titlebar_theme(self, self.settings.ui_theme == "dark")
