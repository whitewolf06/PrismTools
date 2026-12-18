"""Main desktop multitool window styled with Legato UI (Legato & Legato Dark themes)."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QCloseEvent, QIcon, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QSystemTrayIcon,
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
from .hotkeys import GlobalHotkeyManager, get_hotkey_label
from .styles import (
    LegatoBrandMark,
    SegmentedControl,
    apply_windows_titlebar_theme,
    get_app_stylesheet,
    get_theme,
)
from .tab_mp3 import VideoToMp3Tab
from .tab_screenshot import ScreenshotTab
from .tab_trim import AudioTrimTab
from .tab_youtube import YouTubeTab


class MainWindow(QMainWindow):
    """Main multitool window with Legato UI styling, global hotkeys, and system tray."""

    def __init__(self, enable_tray: bool = True) -> None:
        super().__init__()
        self.settings = load_settings()
        self._titlebar_synced = False
        self._force_quit = False
        self._tray_hint_shown = False
        self._tray: Optional[QSystemTrayIcon] = None

        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(760, 680)
        self.resize(860, 810)

        icon_path = get_assets_dir() / "icon.ico"
        self._app_icon = QIcon(str(icon_path)) if icon_path.is_file() else QIcon()
        if not self._app_icon.isNull():
            self.setWindowIcon(self._app_icon)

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
        self.screenshot_tab = ScreenshotTab(self.settings, self)

        self.mp3_tab.send_to_trim_requested.connect(self._open_in_trimmer)
        self.youtube_tab.send_to_trim_requested.connect(self._open_in_trimmer)
        self.screenshot_tab.hotkeys_changed.connect(self._sync_global_hotkeys)
        self.screenshot_tab.hide_main_window_requested.connect(self.hide)
        self.screenshot_tab.restore_main_window_requested.connect(self._restore_from_tray)

        self.tabs.addTab(self.mp3_tab, "Видео → MP3")
        self.tabs.addTab(self.youtube_tab, "Скачать с YouTube")
        self.tabs.addTab(self.trim_tab, "Нарезка аудио")
        self.tabs.addTab(self.screenshot_tab, "Скриншоты")
        layout.addWidget(self.tabs, stretch=1)

        self.setCentralWidget(central)

        # Global Windows hotkeys (0% idle CPU)
        self.hotkeys = GlobalHotkeyManager(self)
        self.hotkeys.triggered.connect(self._on_global_hotkey)
        self._sync_global_hotkeys()

        # System tray icon for instant background screenshots
        if enable_tray and QSystemTrayIcon.isSystemTrayAvailable():
            self._setup_tray()

    def _setup_tray(self) -> None:
        tray = QSystemTrayIcon(self._app_icon, self)
        tray.setToolTip(f"{APP_NAME} — быстрые скриншоты и медиа")
        tray.activated.connect(self._on_tray_activated)

        menu = QMenu()
        self._tray_area_action = QAction("✂  Скриншот области", self)
        self._tray_area_action.triggered.connect(lambda: self.screenshot_tab.trigger_capture("area", from_ui=False))
        menu.addAction(self._tray_area_action)

        self._tray_full_action = QAction("🖥  Скриншот всего экрана", self)
        self._tray_full_action.triggered.connect(lambda: self.screenshot_tab.trigger_capture("full", from_ui=False))
        menu.addAction(self._tray_full_action)

        menu.addSeparator()

        open_action = QAction("Открыть окно", self)
        open_action.triggered.connect(self._restore_from_tray)
        menu.addAction(open_action)

        quit_action = QAction("Выход", self)
        quit_action.triggered.connect(self.quit_application)
        menu.addAction(quit_action)

        tray.setContextMenu(menu)
        tray.show()
        self._tray = tray
        self._refresh_tray_labels()

    def _refresh_tray_labels(self) -> None:
        if self._tray is None:
            return
        area_hk = get_hotkey_label(self.settings.shot_hotkey_area)
        full_hk = get_hotkey_label(self.settings.shot_hotkey_full)
        self._tray_area_action.setText(
            f"✂  Скриншот области ({area_hk})" if area_hk else "✂  Скриншот области"
        )
        self._tray_full_action.setText(
            f"🖥  Скриншот всего экрана ({full_hk})" if full_hk else "🖥  Скриншот всего экрана"
        )

    def _sync_global_hotkeys(self) -> None:
        a_ok, a_txt = self.hotkeys.register_action("area", self.settings.shot_hotkey_area)
        f_ok, f_txt = self.hotkeys.register_action("full", self.settings.shot_hotkey_full)
        self.screenshot_tab.set_hotkey_status(a_ok, a_txt, f_ok, f_txt)
        self._refresh_tray_labels()

    def _on_global_hotkey(self, action: str) -> None:
        if action in ("area", "full"):
            self.screenshot_tab.trigger_capture(action, from_ui=False)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._restore_from_tray()

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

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
        self.screenshot_tab.apply_theme(theme_name)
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

    def quit_application(self) -> None:
        """Exit cleanly even when minimize-to-tray is enabled."""
        self._force_quit = True
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def closeEvent(self, event: QCloseEvent) -> None:
        if (
            not self._force_quit
            and self.settings.shot_tray_on_close
            and self._tray is not None
            and self._tray.isVisible()
        ):
            event.ignore()
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                area_hk = get_hotkey_label(self.settings.shot_hotkey_area)
                hint = f"Горячая клавиша скриншота: {area_hk}. Для полного выхода — ПКМ по иконке в трее." if area_hk else "Приложение работает в трее. Для выхода — ПКМ по иконке."
                self._tray.showMessage(APP_NAME, hint, self._app_icon, 2500)
            return

        if self.mp3_tab.is_busy() or self.youtube_tab.is_busy() or self.trim_tab.is_busy():
            reply = QMessageBox.question(
                self,
                "Закрыть приложение?",
                "Сейчас выполняется конвертация, загрузка или нарезка.\nОстановить операцию и закрыть окно?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                self._force_quit = False
                event.ignore()
                return

        self.hotkeys.unregister_all()
        self.screenshot_tab.close_aux_windows()
        if self._tray is not None:
            self._tray.hide()
        self.mp3_tab.wait_for_stop()
        self.youtube_tab.wait_for_stop()
        self.trim_tab.wait_for_stop()
        event.accept()
        app = QApplication.instance()
        if app is not None:
            app.quit()
