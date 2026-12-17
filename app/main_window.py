"""Main desktop window styled with Legato UI (Legato & Legato Dark themes)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QIcon, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .config import (
    APP_NAME,
    find_ffmpeg,
    find_ffprobe,
    find_yt_dlp,
    get_assets_dir,
    load_settings,
    save_settings,
)
from .styles import (
    LegatoBrandMark,
    SegmentedControl,
    apply_windows_titlebar_theme,
    get_app_stylesheet,
    get_theme,
)
from .tab_mp3 import VideoToMp3Tab
from .tab_trim import AudioTrimTab
from .tab_youtube import YouTubeTab


class MainWindow(QMainWindow):
    """Main application window with Legato UI styling and live theme switching."""

    def __init__(self) -> None:
        super().__init__()
        self.settings = load_settings()
        self._titlebar_synced = False

        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(760, 680)
        self.resize(840, 810)

        icon_path = get_assets_dir() / "icon.ico"
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Top Legato App Header with brand mark and live theme switcher
        header = QFrame()
        header.setObjectName("AppHeader")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(16, 10, 16, 10)
        h_layout.setSpacing(10)

        self.brand_mark = LegatoBrandMark(size=28, theme_name=self.settings.ui_theme)
        h_layout.addWidget(self.brand_mark)

        title = QLabel(APP_NAME)
        title.setObjectName("AppTitle")
        h_layout.addWidget(title)

        badge = QLabel("Legato UI")
        badge.setObjectName("ThemeBadge")
        badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        h_layout.addWidget(badge, alignment=Qt.AlignmentFlag.AlignVCenter)

        h_layout.addStretch()

        self.theme_switcher = SegmentedControl(
            [("legato", "Legato"), ("legato-dark", "Legato Dark")]
        )
        self.theme_switcher.set_value(self.settings.ui_theme, emit=False)
        self.theme_switcher.changed.connect(self.set_theme)
        h_layout.addWidget(self.theme_switcher)
        layout.addWidget(header)

        missing = self._check_missing_engines()
        if missing:
            warn_wrap = QWidget()
            wl = QVBoxLayout(warn_wrap)
            wl.setContentsMargins(16, 10, 16, 0)
            warn = QLabel(
                f"Внимание: не найдены движки ({', '.join(missing)}) в папке bin/. "
                "Часть функций может не работать."
            )
            warn.setObjectName("BannerWarning")
            warn.setWordWrap(True)
            wl.addWidget(warn)
            layout.addWidget(warn_wrap)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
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

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._titlebar_synced:
            self._titlebar_synced = True
            apply_windows_titlebar_theme(self, get_theme(self.settings.ui_theme)["is_dark"])

    def set_theme(self, theme_name: str) -> None:
        """Apply 'legato' or 'legato-dark' live across the entire window."""
        if theme_name not in ("legato", "legato-dark"):
            theme_name = "legato"
        self.settings.ui_theme = theme_name
        save_settings(self.settings)

        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(get_app_stylesheet(theme_name))

        self.theme_switcher.set_value(theme_name, emit=False)
        self.brand_mark.set_theme(theme_name)
        self.mp3_tab.apply_theme(theme_name)
        self.youtube_tab.apply_theme(theme_name)
        self.trim_tab.apply_theme(theme_name)
        apply_windows_titlebar_theme(self, get_theme(theme_name)["is_dark"])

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
