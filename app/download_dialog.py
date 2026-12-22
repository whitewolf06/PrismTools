"""Explicit consent before using account sessions or starting a large playlist."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFileDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .config import AppSettings, BROWSER_COOKIES_OPTIONS, safe_is_file, save_settings
from .i18n import tr
from .styles import apply_windows_titlebar_theme, get_app_stylesheet
from .toast import show_toast


class DownloadConfirmation(QDialog):
    def __init__(self, parent, settings, title, heading, explanation, action):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle(tr(title))
        self.setStyleSheet(get_app_stylesheet(settings.ui_theme, settings.ui_accent))
        self.setFixedWidth(min(470, self.screen().availableGeometry().width() - 40))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        for text, role in ((heading, "SectionTitle"), (explanation, "")):
            label = QLabel(tr(text))
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            label.setObjectName(role)
            layout.addWidget(label)
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addStretch()
        self.cancel = QPushButton(tr("Отмена"))
        self.cancel.clicked.connect(self.reject)
        self.cancel.setDefault(True)
        self.confirm = QPushButton(tr(action))
        self.confirm.setObjectName("SoftButton")
        self.confirm.setAutoDefault(False)
        self.confirm.clicked.connect(self.accept)
        buttons.addWidget(self.cancel)
        buttons.addWidget(self.confirm)
        layout.addLayout(buttons)
        self.cancel.setFocus()

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_titlebar_theme(self, self.settings.ui_theme == "dark")


def choose_cookie_source(parent, settings: AppSettings, mode: str) -> bool:
    options = dict(BROWSER_COOKIES_OPTIONS)
    if mode not in options or (mode == settings.yt_cookies_browser and mode != "file"):
        return False
    filename = settings.yt_cookies_file
    if mode == "file":
        filename, _ = QFileDialog.getOpenFileName(
            parent, "Выберите файл cookies.txt", filename or str(Path.home() / "Downloads"),
            "Cookies (*.txt);;Все файлы (*.*)",
        )
        if not filename or not safe_is_file(filename):
            return False
    if mode != "none":
        dialog = DownloadConfirmation(
            parent, settings, f"Включить cookies из {options[mode]}?",
            "Сервис может временно или навсегда заблокировать ваш аккаунт.",
            "При проверке ссылок и скачивании сервис сможет связать запросы с вашим аккаунтом. "
            "Если материал доступен без входа, оставьте cookies выключенными. "
            "Выбор сохранится до отключения. Не передавайте файл cookies другим людям.",
            "Включить cookies",
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
    before = settings.yt_cookies_browser, settings.yt_cookie_consent, settings.yt_cookies_file
    settings.yt_cookies_browser = settings.yt_cookie_consent = mode
    settings.yt_cookies_file = filename
    if not save_settings(settings):
        if mode != "none":
            settings.yt_cookies_browser, settings.yt_cookie_consent, settings.yt_cookies_file = before
        show_toast("Не удалось сохранить настройки cookies", kind="error")
        return mode == "none"
    return True


def confirm_playlist(parent, settings: AppSettings, count: int) -> bool:
    heading = f"В плейлисте {count} элементов." if count else "Размер плейлиста неизвестен."
    text = tr("Файлы будут загружаться по одному. Большое число запросов может привести к ограничению доступа.")
    if settings.yt_cookies_browser != "none":
        text += "\n\n" + tr("Включены cookies. Сервис может заблокировать аккаунт.")
    return DownloadConfirmation(parent, settings, "Скачать весь плейлист?", heading, text,
                                "Скачать плейлист").exec() == QDialog.DialogCode.Accepted
