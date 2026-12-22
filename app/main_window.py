"""Main WhiteKit desktop multitool window with Dark-First sidebar navigation and ShiftApp-style mini tray."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCloseEvent, QIcon, QMouseEvent, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .changelog_dialog import ChangelogDialog
from .color_picker import ColorPickedToast, MultiScreenColorPicker, format_color_formats
from .config import (
    APP_NAME,
    APP_VERSION,
    OPTIONAL_MODULES,
    ensure_and_open_dir,
    find_ffmpeg,
    find_ffprobe,
    find_yt_dlp,
    get_assets_dir,
    load_settings,
    open_in_explorer,
    safe_is_dir,
    save_settings,
)
from .hotkeys import GlobalHotkeyManager, get_hotkey_label
from .i18n import install_qt_i18n_hooks, set_language
from .icons import SkeuoIconLabel, bind_icon, get_icon, set_icon_theme
from .media_library import MediaLibraryService
from .modules_dialog import ModulesDialog
from .styles import (
    WhiteKitBrandMark,
    apply_windows_titlebar_theme,
    build_app_palette,
    get_app_stylesheet,
    get_theme,
    make_divider,
)
from .tab_dev import DevPocketTab
from .tab_images import ImageConverterTab
from .tab_mp3 import VideoToMp3Tab
from .tab_overview import OverviewPage
from .tab_screenshot import ScreenshotTab
from .tab_settings import SettingsPage
from .tab_trim import AudioTrimTab
from .tab_video import VideoStudioTab
from .tab_youtube import YouTubeTab
from .toast import ToastManager
from .tray_popover import TrayPopoverWidget
from .workspace_dialog import WorkspaceSetupDialog


class _ClickableStatusPill(QFrame):
    """Bottom-left sidebar status card that opens the floating Mini Tray Popover on click."""

    clicked = Signal_placeholder = None  # assigned below cleanly

    def __init__(self, on_click, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._on_click = on_click
        self.setObjectName("SidebarStatus")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Открыть мини-панель трея (быстрые скриншоты и подсказки горячих клавиш)")

        lay = QHBoxLayout(self)
        lay.setContentsMargins(9, 7, 10, 7)
        lay.setSpacing(8)

        self.icon_lbl = SkeuoIconLabel("tray", 28)
        lay.addWidget(self.icon_lbl)

        self.label = QLabel("Мини-трей")
        self.label.setObjectName("SectionTitle")
        self.label.setStyleSheet("font-size: 12.5px; background: transparent;")
        lay.addWidget(self.label, stretch=1)

        self.dot = QLabel("●")
        self.dot.setStyleSheet("font-size: 8px; background: transparent;")
        lay.addWidget(self.dot)

        arrow = QLabel("↗")
        arrow.setObjectName("MutedLabel")
        arrow.setStyleSheet("font-size: 12px; background: transparent;")
        lay.addWidget(arrow)

    def set_dot_color(self, hex_color: str) -> None:
        self.dot.setStyleSheet(f"color: {hex_color}; font-size: 9px; background: transparent;")

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self._on_click()
            event.accept()
            return
        super().mouseReleaseEvent(event)


PAGE_TITLES: dict[str, str] = {
    "overview": "Обзор",
    "shots": "Скриншоты",
    "video": "Запись и видео",
    "images": "Изображения",
    "yt": "Загрузчик",
    "mp3": "Видео → MP3",
    "trim": "Нарезка аудио",
    "dev": "Dev-карман",
    "settings": "Настройки",
}


class MainWindow(QMainWindow):
    """Main WhiteKit desktop window with left sidebar, dark-first theming, global hotkeys, and mini tray."""

    language_reload_requested = Signal()

    def __init__(self, enable_tray: bool = True, prompt_workspace: bool = True) -> None:
        super().__init__()
        install_qt_i18n_hooks()
        self.settings = load_settings()
        set_language(self.settings.ui_language)
        set_icon_theme(self.settings.ui_theme, self.settings.ui_accent)
        self._titlebar_synced = False
        self._prompt_workspace = prompt_workspace
        self._workspace_prompted = False
        self._force_quit = False
        self._reloading = False
        self._tray_hint_shown = False
        self._tray: Optional[QSystemTrayIcon] = None
        self._current_page: str = "overview"
        self._active_color_picker: Optional[MultiScreenColorPicker] = None
        self._active_color_toast: Optional[ColorPickedToast] = None
        self._hid_window_for_picker = False
        self._active_qss: str = ""
        self._page_theme_stamp: dict[str, tuple[str, str]] = {}
        self._dirty_settings_tabs: set[str] = set()
        self._sidebar: Optional[QFrame] = None
        self._header: Optional[QFrame] = None
        self._warn_wrap: Optional[QWidget] = None
        self._tray_menu: Optional[QMenu] = None

        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.setMinimumSize(880, 620)
        self.resize(1040, 740)

        icon_path = get_assets_dir() / "icon.ico"
        self._app_icon = QIcon(str(icon_path)) if icon_path.is_file() else QIcon()
        if not self._app_icon.isNull():
            self.setWindowIcon(self._app_icon)

        # Shared cross-tool media library service
        self.media_library = MediaLibraryService(self.settings, self)

        # Build pages (defer heavy hidden-tab disk scans & thumbnail decodes until first visit!)
        self.overview_page = OverviewPage(self.settings, self.media_library, self)
        self.screenshot_tab = ScreenshotTab(self.settings, self, defer_library=True)
        self.video_tab = VideoStudioTab(self.settings, self.media_library, self, defer_library=True)
        self.images_tab = ImageConverterTab(self.settings, self.media_library, self, defer_library=True)
        self.youtube_tab = YouTubeTab(self.settings, self)
        self.mp3_tab = VideoToMp3Tab(self.settings, self.media_library, self, defer_library=True)
        self.trim_tab = AudioTrimTab(self.settings, self.media_library, self, defer_library=True)
        self.dev_tab = DevPocketTab(self.settings, self)
        self.settings_page = SettingsPage(self.settings, self)

        self._pages: dict[str, QWidget] = {
            "overview": self.overview_page,
            "shots": self.screenshot_tab,
            "video": self.video_tab,
            "images": self.images_tab,
            "yt": self.youtube_tab,
            "mp3": self.mp3_tab,
            "trim": self.trim_tab,
            "dev": self.dev_tab,
            "settings": self.settings_page,
        }
        self._nav_buttons: dict[str, QPushButton] = {}
        self._nav_base_labels: dict[str, str] = {
            "overview": " Обзор",
            "shots": " Скриншоты",
            "video": " Запись и видео",
            "images": " Изображения",
            "yt": " Загрузчик",
            "mp3": " Видео → MP3",
            "trim": " Нарезка аудио",
            "dev": " Dev-карман",
            "settings": " Настройки",
        }
        self._nav_icons: dict[str, str] = {
            "overview": "overview",
            "shots": "shots",
            "video": "record",
            "images": "images",
            "yt": "youtube",
            "mp3": "mp3",
            "trim": "trim",
            "dev": "dev",
            "settings": "settings",
        }

        # Floating ShiftApp-style Mini Tray Popover (no CPU/RAM)
        self.tray_popover = TrayPopoverWidget(self.settings, parent=None)
        self._connect_tray_popover()

        self._build_shell()
        self._apply_scoped_shell_qss(self.settings.ui_theme, self.settings.ui_accent)
        self.toasts = ToastManager(self, self.settings.ui_theme, self.settings.ui_accent)
        self._connect_pages()
        self.navigate_to("overview")
        self._update_theme_toggle_icon()
        self._sync_status_dot()

        # Global Windows hotkeys (0% idle CPU)
        self.hotkeys = GlobalHotkeyManager(self)
        self.hotkeys.triggered.connect(self._on_global_hotkey)

        # System tray icon
        if enable_tray and QSystemTrayIcon.isSystemTrayAvailable():
            self._setup_tray()

        # Apply optional module visibility (all 8 enabled by default) & sync hotkeys
        self._apply_enabled_modules()

        # Initial library badge & tray info sync
        self._on_shots_library_changed(self.screenshot_tab.get_latest_shot_summary()[2])

        # Optional one-shot silent GitHub Releases check (0% idle CPU after firing)
        if self.settings.update_auto_check and self.settings.update_repo.strip():
            QTimer.singleShot(4500, self._check_updates_silently)

    def _check_updates_silently(self) -> None:
        def _notify(ver: str) -> None:
            self.toasts.show_toast(
                f"Доступно обновление {APP_NAME} v{ver}",
                "Откройте «Настройки → Обновления», чтобы скачать и установить.",
                kind="info",
                duration_ms=7500,
                action_label="Обновить",
                on_action=lambda: (self.navigate_to("settings"), self.settings_page.focus_section("updates")),
            )

        self.settings_page.check_app_updates(silent=True, on_available=_notify)

    def _build_shell(self) -> None:
        central = QWidget()
        shell_h = QHBoxLayout(central)
        shell_h.setContentsMargins(0, 0, 0, 0)
        shell_h.setSpacing(0)

        # ------------------------------------------------------------------
        # 1. Left Sidebar
        # ------------------------------------------------------------------
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(238)
        self._sidebar = sidebar
        sb = QVBoxLayout(sidebar)
        sb.setContentsMargins(12, 14, 12, 12)
        sb.setSpacing(4)

        # Brand header
        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(4, 2, 4, 10)
        brand_row.setSpacing(10)
        self.brand_mark = SkeuoIconLabel("brand", 40)
        brand_row.addWidget(self.brand_mark)

        brand_name = QLabel(APP_NAME)
        brand_name.setObjectName("BrandName")
        brand_row.addWidget(brand_name)

        brand_ver = QPushButton(f"v{APP_VERSION}")
        brand_ver.setObjectName("BrandVer")
        brand_ver.setFlat(True)
        brand_ver.setCursor(Qt.CursorShape.PointingHandCursor)
        brand_ver.setToolTip("Открыть историю изменений")
        brand_ver.setStyleSheet("padding: 1px 4px; border: none; background: transparent;")
        brand_ver.clicked.connect(self.open_changelog_dialog)
        brand_row.addWidget(brand_ver, alignment=Qt.AlignmentFlag.AlignBottom)
        brand_row.addStretch()
        sb.addLayout(brand_row)

        # Primary overview nav
        sb.addWidget(self._make_nav_button("overview"))

        # Tools group
        grp = QLabel("ИНСТРУМЕНТЫ")
        grp.setObjectName("NavGroupLabel")
        sb.addWidget(grp)

        for key in ("shots", "video", "images", "yt", "mp3", "trim", "dev"):
            btn = self._make_nav_button(key)
            btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            btn.customContextMenuRequested.connect(
                lambda pos, k=key, b=btn: self._show_nav_context_menu(k, b, pos)
            )
            sb.addWidget(btn)

        self.modules_btn = QPushButton("+ Модули")
        self.modules_btn.setObjectName("GhostButton")
        self.modules_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.modules_btn.setToolTip("Включить или скрыть инструменты в меню и мини-трее")
        self.modules_btn.setStyleSheet("text-align: left; padding: 6px 12px; font-size: 12px;")
        self.modules_btn.clicked.connect(self.open_modules_dialog)
        sb.addWidget(self.modules_btn)

        sb.addStretch(1)
        sb.addWidget(make_divider())
        sb.addSpacing(4)

        # Footer nav
        sb.addWidget(self._make_nav_button("settings"))

        self.to_tray_btn = QPushButton(" В трей")
        self.to_tray_btn.setObjectName("NavItem")
        bind_icon(self.to_tray_btn, "tray", 30)
        self.to_tray_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.to_tray_btn.setToolTip("Свернуть окно в системный трей")
        self.to_tray_btn.clicked.connect(self._minimize_to_tray)
        sb.addWidget(self.to_tray_btn)

        sb.addSpacing(4)
        self.status_pill = _ClickableStatusPill(self._toggle_tray_popover)
        sb.addWidget(self.status_pill)

        shell_h.addWidget(sidebar)

        # ------------------------------------------------------------------
        # 2. Right Workspace Column (Top Header + Stacked Pages)
        # ------------------------------------------------------------------
        right_col = QWidget()
        rc = QVBoxLayout(right_col)
        rc.setContentsMargins(0, 0, 0, 0)
        rc.setSpacing(0)

        # Top workspace header
        header = QFrame()
        header.setObjectName("AppHeader")
        self._header = header
        hl = QHBoxLayout(header)
        hl.setContentsMargins(20, 11, 18, 11)
        hl.setSpacing(10)

        self.page_title_lbl = QLabel("Обзор")
        self.page_title_lbl.setObjectName("PageTitle")
        hl.addWidget(self.page_title_lbl)

        hl.addStretch()

        self.quick_rec_btn = QPushButton(" Запись")
        self.quick_rec_btn.setObjectName("SmallButton")
        bind_icon(self.quick_rec_btn, "record", 22)
        self.quick_rec_btn.setToolTip("Записать область экрана в MP4 или GIF")
        self.quick_rec_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.quick_rec_btn.clicked.connect(lambda: self.video_tab.trigger_record("area", from_ui=True))
        hl.addWidget(self.quick_rec_btn)

        self.quick_picker_btn = QPushButton(" Пипетка")
        self.quick_picker_btn.setObjectName("SmallButton")
        bind_icon(self.quick_picker_btn, "pipette", 22)
        self.quick_picker_btn.setToolTip("Взять цвет любого пикселя на экране (лупа 11×11)")
        self.quick_picker_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.quick_picker_btn.clicked.connect(lambda: self.trigger_color_picker(from_ui=True))
        hl.addWidget(self.quick_picker_btn)

        self.quick_shot_btn = QPushButton(" Скриншот")
        self.quick_shot_btn.setObjectName("SoftSmallButton")
        bind_icon(self.quick_shot_btn, "shots", 22)
        self.quick_shot_btn.setToolTip("Быстро выделить область экрана")
        self.quick_shot_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.quick_shot_btn.clicked.connect(
            lambda: self.screenshot_tab.trigger_capture("area", from_ui=True)
        )
        hl.addWidget(self.quick_shot_btn)

        self.theme_toggle_btn = QPushButton()
        self.theme_toggle_btn.setObjectName("IconButton")
        self.theme_toggle_btn.setFixedSize(38, 38)
        self.theme_toggle_btn.setIconSize(QSize(28, 28))
        self.theme_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_toggle_btn.clicked.connect(self._toggle_dark_light)
        hl.addWidget(self.theme_toggle_btn)

        rc.addWidget(header)

        # Optional missing engines warning
        missing = self._check_missing_engines()
        if missing:
            warn_wrap = QWidget()
            self._warn_wrap = warn_wrap
            wl = QVBoxLayout(warn_wrap)
            wl.setContentsMargins(18, 10, 18, 0)
            warn = QLabel(
                f"Внимание: не найдены движки ({', '.join(missing)}) в папке bin/. "
                "Часть функций может не работать."
            )
            warn.setObjectName("BannerWarning")
            warn.setWordWrap(True)
            wl.addWidget(warn)
            rc.addWidget(warn_wrap)

        # Stacked workspace pages
        self.stack = QStackedWidget()
        for page in self._pages.values():
            self.stack.addWidget(page)
        rc.addWidget(self.stack, stretch=1)

        shell_h.addWidget(right_col, stretch=1)
        self.setCentralWidget(central)

    def _make_nav_button(self, key: str) -> QPushButton:
        btn = QPushButton(self._nav_base_labels[key])
        btn.setObjectName("NavItem")
        icon_name = self._nav_icons.get(key)
        if icon_name:
            bind_icon(btn, icon_name, 30)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setProperty("active", False)
        btn.clicked.connect(lambda _c=False, k=key: self.navigate_to(k))
        self._nav_buttons[key] = btn
        return btn

    def _connect_pages(self) -> None:
        # Overview navigation & quick capture
        self.overview_page.navigate_requested.connect(self.navigate_to)
        self.overview_page.capture_requested.connect(
            lambda mode: self.screenshot_tab.trigger_capture(mode, from_ui=True)
        )
        self.overview_page.record_requested.connect(
            lambda mode: self.video_tab.trigger_record(mode, from_ui=True)
        )
        self.overview_page.pick_color_requested.connect(lambda: self.trigger_color_picker(from_ui=True))

        # Dev pocket & color picker
        self.dev_tab.pick_color_requested.connect(lambda: self.trigger_color_picker(from_ui=True))
        self.dev_tab.open_settings_requested.connect(self._open_settings_section)

        # Cross-tool handoffs
        self.mp3_tab.send_to_trim_requested.connect(self._open_in_trimmer)
        self.youtube_tab.send_to_trim_requested.connect(self._open_in_trimmer)
        self.youtube_tab.send_to_video_requested.connect(self._open_in_video_studio)

        # Open Settings focused on relevant section
        self.screenshot_tab.open_settings_requested.connect(self._open_settings_section)
        self.video_tab.open_settings_requested.connect(self._open_settings_section)
        self.images_tab.open_settings_requested.connect(self._open_settings_section)
        self.youtube_tab.open_settings_requested.connect(self._open_settings_section)
        self.mp3_tab.open_settings_requested.connect(self._open_settings_section)
        self.trim_tab.open_settings_requested.connect(self._open_settings_section)

        # Window hide/restore during capture & recording
        self.screenshot_tab.hide_main_window_requested.connect(self.hide)
        self.screenshot_tab.restore_main_window_requested.connect(self._restore_from_tray)
        self.video_tab.hide_main_window_requested.connect(self.hide)
        self.video_tab.restore_main_window_requested.connect(self._restore_from_tray)

        # Live badges & activity feed
        self.screenshot_tab.library_changed.connect(self._on_shots_library_changed)
        self.mp3_tab.queue_count_changed.connect(self._on_mp3_queue_changed)
        self.video_tab.recording_state_changed.connect(self._on_recording_state_changed)

        self.screenshot_tab.activity_logged.connect(self.overview_page.add_activity)
        self.video_tab.activity_logged.connect(self.overview_page.add_activity)
        self.images_tab.activity_logged.connect(self.overview_page.add_activity)
        self.youtube_tab.activity_logged.connect(self.overview_page.add_activity)
        self.mp3_tab.activity_logged.connect(self.overview_page.add_activity)
        self.trim_tab.activity_logged.connect(self.overview_page.add_activity)

        # Cross-tool MediaLibrary sync
        self.screenshot_tab.media_created.connect(self.media_library.register_file)
        self.video_tab.media_created.connect(self.media_library.register_file)
        self.images_tab.media_created.connect(self.media_library.register_file)
        self.youtube_tab.media_created.connect(self.media_library.register_file)
        self.mp3_tab.media_created.connect(self.media_library.register_file)
        self.trim_tab.media_created.connect(self.media_library.register_file)
        self.media_library.library_changed.connect(self._on_media_library_changed)

        # Settings live propagation
        self.settings_page.theme_changed.connect(self.set_theme)
        self.settings_page.language_changed.connect(self._on_language_changed)
        self.settings_page.hotkeys_changed.connect(self._sync_global_hotkeys)
        self.settings_page.settings_updated.connect(self._on_settings_updated)
        self.settings_page.open_changelog_requested.connect(self.open_changelog_dialog)
        self.settings_page.open_modules_requested.connect(self.open_modules_dialog)
        self.settings_page.screenshots_dir_changed.connect(self.screenshot_tab.reload_library)
        self.settings_page.storage_paths_changed.connect(self.media_library.notify_changed)
        self.settings_page.yt_dlp_version_changed.connect(self.overview_page.set_yt_dlp_version)
        self.settings_page.quit_for_update_requested.connect(self.quit_application)

    def _connect_tray_popover(self) -> None:
        self.tray_popover.capture_requested.connect(
            lambda mode: self.screenshot_tab.trigger_capture(mode, from_ui=False)
        )
        self.tray_popover.record_area_requested.connect(
            lambda: self.video_tab.trigger_record("area", from_ui=False)
        )
        self.tray_popover.pick_color_requested.connect(
            lambda: self.trigger_color_picker(from_ui=False)
        )
        self.tray_popover.open_main_requested.connect(self._restore_from_tray)
        self.tray_popover.open_settings_requested.connect(self._open_settings_from_tray)
        self.tray_popover.edit_last_requested.connect(self.screenshot_tab.edit_latest_screenshot)
        self.tray_popover.youtube_from_clipboard_requested.connect(self._youtube_from_tray_clipboard)
        self.tray_popover.open_folder_requested.connect(self._open_tray_folder)
        self.tray_popover.quit_requested.connect(self.quit_application)

    # ---------- Navigation ----------
    def _apply_scoped_shell_qss(self, theme_name: str, accent_name: str) -> None:
        """Apply QSS only to visible chrome (sidebar + header + tray menu) for ~15ms instant switching."""
        qss = get_app_stylesheet(theme_name, accent_name)
        self._active_qss = qss
        if self._sidebar is not None:
            self._sidebar.setStyleSheet(qss)
        if self._header is not None:
            self._header.setStyleSheet(qss)
        if self._warn_wrap is not None:
            self._warn_wrap.setStyleSheet(qss)
        if self._tray_menu is not None:
            self._tray_menu.setStyleSheet(qss)

    def _ensure_page_themed(self, page_key: str, force: bool = False) -> None:
        """Lazily apply QSS & theme tokens to a stacked page only when it becomes visible."""
        page = self._pages.get(page_key)
        if page is None:
            return
        stamp = (self.settings.ui_theme, self.settings.ui_accent)
        if not force and self._page_theme_stamp.get(page_key) == stamp:
            return
        if not self._active_qss:
            self._active_qss = get_app_stylesheet(stamp[0], stamp[1])
        page.setStyleSheet(self._active_qss)
        if hasattr(page, "apply_theme"):
            page.apply_theme(stamp[0], stamp[1])
        self._page_theme_stamp[page_key] = stamp

    def navigate_to(self, page_key: str) -> None:
        if page_key not in self._pages:
            return
        self._current_page = page_key
        self._ensure_page_themed(page_key)
        self.stack.setCurrentWidget(self._pages[page_key])
        self.page_title_lbl.setText(PAGE_TITLES.get(page_key, APP_NAME))

        for k, btn in self._nav_buttons.items():
            active = k == page_key
            if btn.property("active") != active:
                btn.setProperty("active", active)
                btn.style().unpolish(btn)
                btn.style().polish(btn)

        if page_key in self._dirty_settings_tabs:
            self._dirty_settings_tabs.discard(page_key)
            page = self._pages.get(page_key)
            if page is not None and hasattr(page, "sync_from_settings"):
                page.sync_from_settings()

        if page_key == "settings":
            self.settings_page.sync_from_settings()
        elif page_key == "overview":
            self.overview_page.refresh_from_settings()
        elif page_key == "shots":
            self.screenshot_tab.ensure_library_loaded()
        elif page_key == "video":
            self.video_tab.refresh_recordings_list()
            self.video_tab.refresh_library_suggestions()
        elif page_key == "images":
            self.images_tab.refresh_library_suggestions()
        elif page_key == "mp3":
            self.mp3_tab.refresh_library_suggestions()
        elif page_key == "trim":
            self.trim_tab.refresh_library_suggestions()

    def _open_settings_section(self, section_key: str) -> None:
        self.navigate_to("settings")
        self.settings_page.focus_section(section_key)

    def _open_in_trimmer(self, file_path: str) -> None:
        self.navigate_to("trim")
        self.trim_tab.load_file(file_path)

    def _open_in_video_studio(self, file_path: str) -> None:
        self.navigate_to("video")
        self.video_tab.load_video_for_compress(file_path, switch_tab=True)

    # ---------- Live Counters & Settings Sync ----------
    def _on_shots_library_changed(self, count: int) -> None:
        base = self._nav_base_labels["shots"]
        self._nav_buttons["shots"].setText(f"{base}  ({count})" if count > 0 else base)
        self.overview_page.set_shots_count(count)
        self._refresh_tray_popover()

    def _on_mp3_queue_changed(self, count: int) -> None:
        base = self._nav_base_labels["mp3"]
        self._nav_buttons["mp3"].setText(f"{base}  ({count})" if count > 0 else base)

    def _on_recording_state_changed(self, active: bool) -> None:
        self.quick_rec_btn.setText(" ■ Стоп" if active else " Запись")
        self.quick_rec_btn.setObjectName("DangerButton" if active else "SmallButton")
        self.quick_rec_btn.style().unpolish(self.quick_rec_btn)
        self.quick_rec_btn.style().polish(self.quick_rec_btn)

    def _on_media_library_changed(self) -> None:
        """Refresh only the currently visible page; hidden tabs refresh lazily on navigate_to()."""
        cur = self._current_page
        if cur == "video":
            self.video_tab.refresh_recordings_list()
            self.video_tab.refresh_library_suggestions()
        elif cur == "images":
            self.images_tab.refresh_library_suggestions()
        elif cur == "mp3":
            self.mp3_tab.refresh_library_suggestions()
        elif cur == "trim":
            self.trim_tab.refresh_library_suggestions()
        elif cur == "overview":
            self.overview_page.refresh_from_settings()

    def _on_settings_updated(self) -> None:
        sync_pages = ("shots", "video", "images", "yt", "mp3", "trim", "dev")
        for key in sync_pages:
            if key == self._current_page:
                page = self._pages.get(key)
                if page is not None and hasattr(page, "sync_from_settings"):
                    page.sync_from_settings()
            else:
                self._dirty_settings_tabs.add(key)
        if self._current_page == "overview":
            self.overview_page.refresh_from_settings()
        self._refresh_tray_popover()

    def _show_workspace_setup_dialog(self) -> None:
        has_existing = any(
            [
                self.settings.shot_use_custom_dir,
                self.settings.yt_use_custom_dir,
                self.settings.mp3_output_mode == "custom",
                self.settings.trim_output_mode == "custom",
            ]
        )
        dlg = WorkspaceSetupDialog(
            self.settings,
            has_existing_overrides=has_existing,
            parent=self,
        )
        dlg.exec()
        save_settings(self.settings)
        self.settings_page.sync_from_settings()
        self._on_settings_updated()
        self.screenshot_tab.reload_library()
        self.media_library.notify_changed()

    # ---------- System Tray & Mini Popover ----------
    def _setup_tray(self) -> None:
        tray = QSystemTrayIcon(self._app_icon, self)
        tray.setToolTip(f"{APP_NAME} — быстрые скриншоты и медиа")
        tray.activated.connect(self._on_tray_activated)

        menu = QMenu()
        if self._active_qss:
            menu.setStyleSheet(self._active_qss)
        self._tray_menu = menu
        self._tray_area_action = QAction("Скриншот области", self)
        bind_icon(self._tray_area_action, "shots", 18)
        self._tray_area_action.triggered.connect(
            lambda: self.screenshot_tab.trigger_capture("area", from_ui=False)
        )
        menu.addAction(self._tray_area_action)

        self._tray_full_action = QAction("Скриншот всего экрана", self)
        bind_icon(self._tray_full_action, "screen", 18)
        self._tray_full_action.triggered.connect(
            lambda: self.screenshot_tab.trigger_capture("full", from_ui=False)
        )
        menu.addAction(self._tray_full_action)

        self._tray_rec_action = QAction("Запись области экрана", self)
        bind_icon(self._tray_rec_action, "record", 20)
        self._tray_rec_action.triggered.connect(
            lambda: self.video_tab.trigger_record("area", from_ui=False)
        )
        menu.addAction(self._tray_rec_action)

        self._tray_picker_action = QAction("Пипетка цвета", self)
        bind_icon(self._tray_picker_action, "pipette", 20)
        self._tray_picker_action.triggered.connect(
            lambda: self.trigger_color_picker(from_ui=False)
        )
        menu.addAction(self._tray_picker_action)

        menu.addSeparator()

        open_action = QAction(f"Открыть {APP_NAME}", self)
        bind_icon(open_action, "brand", 18)
        open_action.triggered.connect(self._restore_from_tray)
        menu.addAction(open_action)

        settings_action = QAction("Настройки", self)
        bind_icon(settings_action, "settings", 18)
        settings_action.triggered.connect(self._open_settings_from_tray)
        menu.addAction(settings_action)

        menu.addSeparator()

        quit_action = QAction("Выход", self)
        bind_icon(quit_action, "power", 18)
        quit_action.triggered.connect(self.quit_application)
        menu.addAction(quit_action)

        tray.setContextMenu(menu)
        tray.show()
        self._tray = tray
        self._refresh_tray_labels()

    def _refresh_tray_labels(self) -> None:
        if self._tray is not None:
            area_hk = get_hotkey_label(self.settings.shot_hotkey_area)
            full_hk = get_hotkey_label(self.settings.shot_hotkey_full)
            rec_hk = get_hotkey_label(self.settings.rec_hotkey)
            pick_hk = get_hotkey_label(self.settings.picker_hotkey)
            self._tray_area_action.setText(
                f"Скриншот области ({area_hk})" if area_hk else "Скриншот области"
            )
            self._tray_full_action.setText(
                f"Скриншот всего экрана ({full_hk})" if full_hk else "Скриншот всего экрана"
            )
            self._tray_rec_action.setText(
                f"Запись области ({rec_hk})" if rec_hk else "Запись области"
            )
            self._tray_picker_action.setText(
                f"Пипетка цвета ({pick_hk})" if pick_hk else "Пипетка цвета"
            )
        self._refresh_tray_popover()

    def _refresh_tray_popover(self, force: bool = False) -> None:
        if not force and not self.tray_popover.isVisible():
            return
        summary, has_shot, count = self.screenshot_tab.get_latest_shot_summary()
        self.tray_popover.refresh_info(
            last_shot_summary=summary,
            has_last_shot=has_shot,
            shots_count=count,
        )

    def _toggle_tray_popover(self) -> None:
        if self.tray_popover.isVisible():
            self.tray_popover.hide()
            return
        self._refresh_tray_popover(force=True)
        self.tray_popover.show_near_tray()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._toggle_tray_popover()
        elif reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.tray_popover.hide()
            self._restore_from_tray()

    def _minimize_to_tray(self) -> None:
        if self._tray is not None and self._tray.isVisible():
            self.hide()
        else:
            self.showMinimized()

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _open_settings_from_tray(self) -> None:
        self._restore_from_tray()
        self.navigate_to("settings")
        self.settings_page.focus_section("all")

    def _youtube_from_tray_clipboard(self) -> None:
        self._restore_from_tray()
        self.navigate_to("yt")
        self.youtube_tab.paste_and_focus()

    def _open_tray_folder(self, category: str) -> None:
        if category == "workspace":
            self.settings.ensure_workspace_folders()
        target = self.settings.get_category_dir(category)
        ensure_and_open_dir(target)

    # ---------- Optional Modules & Changelog ----------
    def open_modules_dialog(self) -> None:
        dlg = ModulesDialog(self.settings, self)
        dlg.modules_changed.connect(self._apply_enabled_modules)
        dlg.exec()

    def open_changelog_dialog(self) -> None:
        dlg = ChangelogDialog(
            theme_name=self.settings.ui_theme,
            accent_name=self.settings.ui_accent,
            repo=self.settings.update_repo,
            parent=self,
        )
        dlg.exec()

    def _show_nav_context_menu(self, key: str, btn: QPushButton, pos) -> None:
        menu = QMenu(btn)
        if self._active_qss:
            menu.setStyleSheet(self._active_qss)
        hide_act = QAction("Скрыть из меню", menu)
        hide_act.triggered.connect(lambda: self._hide_module_quick(key))
        menu.addAction(hide_act)

        cfg_act = QAction("Настроить модули...", menu)
        cfg_act.triggered.connect(self.open_modules_dialog)
        menu.addAction(cfg_act)
        menu.exec(btn.mapToGlobal(pos))

    def _hide_module_quick(self, key: str) -> None:
        self.settings.set_module_enabled(key, False)
        save_settings(self.settings)
        self._apply_enabled_modules()
        self.toasts.show_toast(
            "Модуль скрыт",
            "Вернуть его можно через «+ Модули» в боковом меню.",
            kind="info",
            duration_ms=3400,
        )

    def _apply_enabled_modules(self) -> None:
        for key in ("shots", "video", "images", "yt", "mp3", "trim", "dev"):
            btn = self._nav_buttons.get(key)
            if btn is not None:
                btn.setVisible(self.settings.is_module_enabled(key))

        # Top header quick buttons
        self.quick_shot_btn.setVisible(self.settings.is_module_enabled("shots"))
        self.quick_rec_btn.setVisible(self.settings.is_module_enabled("video"))
        self.quick_picker_btn.setVisible(self.settings.is_module_enabled("pipette"))

        # Update "+ Модули" subtle counter when any tool is hidden
        total = len(OPTIONAL_MODULES)
        active = sum(1 for m in OPTIONAL_MODULES if self.settings.is_module_enabled(m[0]))
        if active < total:
            self.modules_btn.setText(f"+ Модули ({active}/{total})")
        else:
            self.modules_btn.setText("+ Модули")

        # If currently viewing a module that was just hidden, return to Overview
        if self._current_page not in ("overview", "settings") and not self.settings.is_module_enabled(
            self._current_page
        ):
            self.navigate_to("overview")

        # Sync Overview cards & Mini Tray & system tray context menu
        self.overview_page.apply_enabled_modules()
        self.tray_popover.apply_enabled_modules()
        if self._tray is not None:
            self._tray_area_action.setVisible(self.settings.is_module_enabled("shots"))
            self._tray_full_action.setVisible(self.settings.is_module_enabled("shots"))
            self._tray_rec_action.setVisible(self.settings.is_module_enabled("video"))
            self._tray_picker_action.setVisible(self.settings.is_module_enabled("pipette"))

        # Sync global hotkeys (automatically frees hotkeys of disabled modules!)
        self._sync_global_hotkeys()

    # ---------- Global Hotkeys & Color Picker ----------
    def _sync_global_hotkeys(self) -> None:
        if self.settings.is_module_enabled("shots"):
            a_ok, a_txt = self.hotkeys.register_action("area", self.settings.shot_hotkey_area)
            f_ok, f_txt = self.hotkeys.register_action("full", self.settings.shot_hotkey_full)
        else:
            self.hotkeys.unregister_action("area")
            self.hotkeys.unregister_action("full")
            a_ok, a_txt = True, "Скрыт модуль"
            f_ok, f_txt = True, "Скрыт модуль"

        if self.settings.is_module_enabled("video"):
            r_ok, r_txt = self.hotkeys.register_action("rec", self.settings.rec_hotkey)
        else:
            self.hotkeys.unregister_action("rec")
            r_ok, r_txt = True, "Скрыт модуль"

        if self.settings.is_module_enabled("pipette"):
            p_ok, p_txt = self.hotkeys.register_action("picker", self.settings.picker_hotkey)
        else:
            self.hotkeys.unregister_action("picker")
            p_ok, p_txt = True, "Скрыт модуль"

        self.settings_page.set_hotkey_status(a_ok, a_txt, f_ok, f_txt, p_ok, p_txt, r_ok, r_txt)
        self.screenshot_tab.sync_from_settings()
        self.video_tab.sync_from_settings()
        self.dev_tab.sync_from_settings()
        self.overview_page.refresh_from_settings()
        self._refresh_tray_labels()

    def _on_global_hotkey(self, action: str) -> None:
        if action in ("area", "full"):
            self.tray_popover.hide()
            self.screenshot_tab.trigger_capture(action, from_ui=False)
        elif action == "rec":
            self.tray_popover.hide()
            self.video_tab.trigger_record("area", from_ui=False)
        elif action == "picker":
            self.tray_popover.hide()
            self.trigger_color_picker(from_ui=False)

    def trigger_color_picker(self, from_ui: bool = False) -> None:
        if self._active_color_picker is not None:
            return
        if self._active_color_toast is not None:
            try:
                self._active_color_toast.close()
            except Exception:
                pass
            self._active_color_toast = None

        self._hid_window_for_picker = False
        delay_ms = 20
        if from_ui and self.settings.shot_hide_window:
            self._hid_window_for_picker = True
            self.hide()
            delay_ms = 220

        QTimer.singleShot(delay_ms, self._execute_color_picker)

    def _execute_color_picker(self) -> None:
        picker = MultiScreenColorPicker(
            theme_name=self.settings.ui_theme,
            accent_name=self.settings.ui_accent,
            parent=self,
        )
        picker.picked.connect(self._on_color_picked)
        picker.cancelled.connect(self._on_color_pick_cancelled)
        self._active_color_picker = picker
        picker.start()

    def _on_color_pick_cancelled(self) -> None:
        self._active_color_picker = None
        if self._hid_window_for_picker:
            self._hid_window_for_picker = False
            self._restore_from_tray()

    def _on_color_picked(self, color, fmt: str, screen) -> None:
        self._active_color_picker = None
        fmts = format_color_formats(color)
        copied_val = fmts.get(fmt, fmts["hex"])
        QApplication.clipboard().setText(copied_val)
        self.dev_tab.record_picked_color(color)

        def _open_palette() -> None:
            self._restore_from_tray()
            self.navigate_to("dev")
            self.dev_tab.open_subtool("colors")

        self.overview_page.add_activity(
            "pipette",
            fmts["hex"].upper(),
            "Пипетка",
            fmts["rgb"],
            _open_palette,
        )

        toast = ColorPickedToast(
            color=color,
            initial_format=fmt,
            theme_name=self.settings.ui_theme,
            accent_name=self.settings.ui_accent,
        )
        toast.destroyed.connect(self._on_color_toast_destroyed)
        self._active_color_toast = toast
        toast.show_on_screen(screen)

    def _on_color_toast_destroyed(self) -> None:
        self._active_color_toast = None

    # ---------- Theme & Accent ----------
    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._titlebar_synced:
            self._titlebar_synced = True
            apply_windows_titlebar_theme(
                self, get_theme(self.settings.ui_theme, self.settings.ui_accent)["is_dark"]
            )
        if (
            self._prompt_workspace
            and not self._workspace_prompted
            and not self.settings.workspace_configured
        ):
            self._workspace_prompted = True
            QTimer.singleShot(140, self._show_workspace_setup_dialog)

    def _toggle_dark_light(self) -> None:
        next_theme = "light" if self.settings.ui_theme == "dark" else "dark"
        self.set_theme(next_theme, self.settings.ui_accent)

    def _update_theme_toggle_icon(self) -> None:
        is_dark = self.settings.ui_theme == "dark"
        self.theme_toggle_btn.setIcon(
            get_icon("sun" if is_dark else "moon", 28, self.settings.ui_theme, self.settings.ui_accent)
        )
        self.theme_toggle_btn.setToolTip(
            "Переключить на светлую тему" if is_dark else "Переключить на тёмную тему"
        )

    def _sync_status_dot(self) -> None:
        t = get_theme(self.settings.ui_theme, self.settings.ui_accent)
        self.status_pill.set_dot_color(t["success"])

    def set_theme(self, theme_name: str, accent_name: Optional[str] = None) -> None:
        """Apply Dark/Light theme and accent preset live (~20ms) via scoped QSS + lazy hidden pages."""
        tn = "light" if theme_name == "light" else "dark"
        an = accent_name or self.settings.ui_accent
        self.settings.ui_theme = tn
        self.settings.ui_accent = an
        save_settings(self.settings)
        set_icon_theme(tn, an)

        self.setUpdatesEnabled(False)
        try:
            app = QApplication.instance()
            if app is not None:
                app.setPalette(build_app_palette(tn, an))

            self._apply_scoped_shell_qss(tn, an)
            self._ensure_page_themed(self._current_page, force=True)

            self._update_theme_toggle_icon()
            self._sync_status_dot()
            self.settings_page.sync_theme_controls(tn, an)
            # Keep active screenshot editor windows synced if open
            if self._current_page != "shots":
                self.screenshot_tab.apply_theme(tn, an)
            self.tray_popover.apply_theme(tn, an)
            self.toasts.apply_theme(tn, an)
            apply_windows_titlebar_theme(self, get_theme(tn, an)["is_dark"])
        finally:
            self.setUpdatesEnabled(True)

    # ---------- Lifecycle & Close ----------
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
        self.tray_popover.hide()
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _on_language_changed(self, _lang: str) -> None:
        self.language_reload_requested.emit()

    def prepare_for_reload(self) -> None:
        """Release tray icon, hotkeys, and auxiliary popovers before rebuilding window in a new language."""
        self._reloading = True
        self._force_quit = True
        self.hotkeys.unregister_all()
        self.tray_popover.hide()
        self.tray_popover.close()
        if self._tray is not None:
            self._tray.hide()
            self._tray.deleteLater()
            self._tray = None

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._reloading:
            event.accept()
            return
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
                hint = (
                    f"{APP_NAME} свёрнут в трей. Скриншот области: {area_hk}. Нажмите на иконку в трее для мини-панели."
                    if area_hk
                    else f"{APP_NAME} свёрнут в трей. Нажмите на иконку в трее для быстрого доступа."
                )
                self._tray.showMessage(APP_NAME, hint, self._app_icon, 2500)
            return

        if (
            self.video_tab.is_busy()
            or self.images_tab.is_busy()
            or self.mp3_tab.is_busy()
            or self.youtube_tab.is_busy()
            or self.trim_tab.is_busy()
            or self.dev_tab.is_busy()
            or self.settings_page.is_busy()
        ):
            reply = QMessageBox.question(
                self,
                f"Закрыть {APP_NAME}?",
                "Сейчас выполняется конвертация, загрузка, нарезка или обновление yt-dlp.\n"
                "Остановить операцию и закрыть приложение?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                self._force_quit = False
                event.ignore()
                return

        self.hotkeys.unregister_all()
        self.tray_popover.hide()
        self.tray_popover.close()
        if self._active_color_toast is not None:
            try:
                self._active_color_toast.close()
            except Exception:
                pass
            self._active_color_toast = None
        self.screenshot_tab.close_aux_windows()
        if self._tray is not None:
            self._tray.hide()
        self.video_tab.wait_for_stop()
        self.images_tab.wait_for_stop()
        self.mp3_tab.wait_for_stop()
        self.youtube_tab.wait_for_stop()
        self.trim_tab.wait_for_stop()
        self.dev_tab.wait_for_stop()
        self.settings_page.wait_for_stop()
        event.accept()
        app = QApplication.instance()
        if app is not None:
            app.quit()
