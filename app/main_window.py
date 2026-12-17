"""Main desktop window hosting both tabs."""

from __future__ import annotations

from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtWidgets import QLabel, QMainWindow, QMessageBox, QTabWidget, QVBoxLayout, QWidget

from .config import (
    APP_NAME,
    find_ffmpeg,
    find_ffprobe,
    find_yt_dlp,
    get_assets_dir,
    load_settings,
)
from .tab_mp3 import VideoToMp3Tab
from .tab_trim import AudioTrimTab
from .tab_youtube import YouTubeTab


class MainWindow(QMainWindow):
    """Main application window with MP3 extraction, YouTube download, and Audio Trimmer tabs."""

    def __init__(self) -> None:
        super().__init__()
        self.settings = load_settings()

        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(740, 660)
        self.resize(820, 790)

        icon_path = get_assets_dir() / "icon.ico"
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)

        missing = self._check_missing_engines()
        if missing:
            warn = QLabel(
                f"Внимание: не найдены движки ({', '.join(missing)}) в папке bin/. "
                "Часть функций может не работать."
            )
            warn.setObjectName("BannerWarning")
            warn.setWordWrap(True)
            layout.addWidget(warn)

        self.tabs = QTabWidget()
        self.mp3_tab = VideoToMp3Tab(self.settings, self)
        self.youtube_tab = YouTubeTab(self.settings, self)
        self.trim_tab = AudioTrimTab(self.settings, self)

        self.mp3_tab.send_to_trim_requested.connect(self._open_in_trimmer)
        self.youtube_tab.send_to_trim_requested.connect(self._open_in_trimmer)

        self.tabs.addTab(self.mp3_tab, "Видео → MP3")
        self.tabs.addTab(self.youtube_tab, "Скачать с YouTube")
        self.tabs.addTab(self.trim_tab, "Нарезка аудио")
        layout.addWidget(self.tabs, stretch=1)

        self.setCentralWidget(central)

    def _open_in_trimmer(self, file_path: str) -> None:
        self.tabs.setCurrentWidget(self.trim_tab)
        self.trim_tab.load_file(file_path)

    @staticmethod
    def _check_missing_engines() -> list[str]:
        missing: list[str] = []
        if not find_ffmpeg():
            missing.append("ffmpeg.exe")
        if not find_ffprobe():
            missing.append("ffprobe.exe")
        if not find_yt_dlp():
            missing.append("yt-dlp.exe")
        return missing

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.mp3_tab.is_busy() or self.youtube_tab.is_busy() or self.trim_tab.is_busy():
            reply = QMessageBox.question(
                self,
                "Закрыть приложение?",
                "Сейчас выполняется конвертация, загрузка или нарезка.\nОстановить операцию и закрыть окно?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return

        self.mp3_tab.wait_for_stop()
        self.youtube_tab.wait_for_stop()
        self.trim_tab.wait_for_stop()
        event.accept()
