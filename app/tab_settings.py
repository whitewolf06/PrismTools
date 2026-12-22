"""Dedicated Settings page: Unified Workspace storage, Appearance, Screenshots, YouTube, and Audio rules."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSize, QSignalBlocker, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .config import (
    APP_NAME,
    APP_VERSION,
    BITRATE_OPTIONS,
    BROWSER_COOKIES_OPTIONS,
    PLAYLIST_PAUSES,
    PLAYLIST_THRESHOLDS,
    SHOT_FORMAT_OPTIONS,
    SHOT_NAMING_OPTIONS,
    WORKSPACE_SUBDIRS,
    AppSettings,
    ensure_and_open_dir,
    save_settings,
)
from .download_dialog import choose_cookie_source
from .hotkeys import (
    AREA_HOTKEY_PRESETS,
    FULL_HOTKEY_PRESETS,
    PICKER_HOTKEY_PRESETS,
    REC_HOTKEY_PRESETS,
)
from .i18n import LANGUAGE_OPTIONS
from .icons import SkeuoIconLabel, get_icon
from .mcp_dialog import McpPanel
from .screenshot_capture import format_screenshot_filename
from .styles import FlowLayout, SegmentedControl, ToggleSwitch, make_card, make_divider, set_banner
from .toast import show_toast
from .releases import normalize_github_repo, release_page
from .updater import (
    UpdateCheckWorker,
    UpdateDownloadWorker,
    launch_downloaded_installer,
)
from .wasapi_capture import list_microphones
from .workers import YtDlpUpdateWorker, get_yt_dlp_version


class _VersionCheckWorker(QThread):
    version_ready = Signal(str)

    def run(self) -> None:
        self.version_ready.emit(get_yt_dlp_version())


def _make_setting_row(
    title: str,
    subtitle: str,
    control: QWidget,
) -> QWidget:
    """Clean horizontal setting row: wrapping title + subtitle on the left, control on the right."""
    row = QWidget()
    lay = QHBoxLayout(row)
    lay.setContentsMargins(0, 2, 0, 2)
    lay.setSpacing(12)

    text_v = QVBoxLayout()
    text_v.setContentsMargins(0, 0, 0, 0)
    text_v.setSpacing(2)

    lbl = QLabel(title)
    lbl.setObjectName("SectionTitle")
    lbl.setWordWrap(True)
    lbl.setMinimumWidth(0)
    text_v.addWidget(lbl)

    if subtitle:
        sub = QLabel(subtitle)
        sub.setObjectName("MutedLabel")
        sub.setWordWrap(True)
        sub.setMinimumWidth(0)
        text_v.addWidget(sub)

    lay.addLayout(text_v, stretch=1)
    lay.addWidget(control, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return row


class SettingsPage(QWidget):
    """Unified Settings page with base workspace directory + independent per-tool overrides."""

    theme_changed = Signal(str, str)  # theme_name, accent_name
    language_changed = Signal(str)  # "auto" | "ru" | "en"
    hotkeys_changed = Signal()
    settings_updated = Signal()
    screenshots_dir_changed = Signal()
    storage_paths_changed = Signal()
    yt_dlp_version_changed = Signal(str)
    quit_for_update_requested = Signal()
    app_update_changed = Signal(str, bool, bool, int, str)  # version, asset, checking, progress, status
    open_changelog_requested = Signal()
    open_modules_requested = Signal()

    def __init__(self, settings: AppSettings, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self._loading = False
        self._version_worker: Optional[_VersionCheckWorker] = None
        self._update_worker: Optional[YtDlpUpdateWorker] = None
        self._app_update_check_worker: Optional[UpdateCheckWorker] = None
        self._app_update_dl_worker: Optional[UpdateDownloadWorker] = None
        self._latest_release_info: dict = {}
        self._app_check_failed = False
        self.app_check_attempted = False
        self._yt_dlp_version: str = ""

        self._section_cards: dict[str, QWidget] = {}

        self._build_ui()
        self._load_from_settings()
        # Defer yt-dlp --version subprocess so startup stays snappy with zero disk/CPU contention
        QTimer.singleShot(1600, self._check_yt_dlp_version_async)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(18, 16, 18, 18)
        root.setSpacing(14)
        self.scroll.setWidget(content)
        outer.addWidget(self.scroll)

        self.category_filter = SegmentedControl(
            [
                ("all", "Все"),
                ("storage", "Хранилище"),
                ("appearance", "Оформление"),
                ("shots", "Скриншоты"),
                ("video", "Видео и фото"),
                ("yt", "Загрузчик"),
                ("audio", "Аудио и MP3"),
                ("mcp", "MCP"),
                ("updates", "Обновления"),
            ],
            wrap=True,
        )
        self.category_filter.changed.connect(self._on_category_changed)
        root.addWidget(self.category_filter)

        # ------------------------------------------------------------------
        # Section 0: Unified WhiteKit Workspace Root
        # ------------------------------------------------------------------
        ws_card = make_card()
        wc = QVBoxLayout(ws_card)
        wc.setContentsMargins(16, 14, 16, 14)
        wc.setSpacing(11)

        ws_head = QHBoxLayout()
        ws_head.setSpacing(10)
        ws_head.addWidget(SkeuoIconLabel("folder", 36))
        ws_title = QLabel(f"Общая рабочая папка {APP_NAME}")
        ws_title.setObjectName("DropTitle")
        ws_head.addWidget(ws_title)
        ws_head.addStretch()

        self.reset_all_ws_btn = QPushButton("Перевести все тулы в общую")
        self.reset_all_ws_btn.setObjectName("SmallButton")
        self.reset_all_ws_btn.setToolTip(
            "Сбросить индивидуальные пути и сохранять все категории внутри общей папки"
        )
        self.reset_all_ws_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_all_ws_btn.clicked.connect(self._reset_all_to_workspace)
        ws_head.addWidget(self.reset_all_ws_btn)
        wc.addLayout(ws_head)

        ws_desc = QLabel(
            "Базовая директория, внутри которой автоматически зарезервированы подпапки по категориям "
            "(Screenshots, Recordings, Images, YouTube, MP3, Clips). Ниже любой инструмент можно переназначить на отдельную папку."
        )
        ws_desc.setObjectName("MutedLabel")
        ws_desc.setWordWrap(True)
        wc.addWidget(ws_desc)

        ws_row = QHBoxLayout()
        ws_row.setSpacing(8)
        self.ws_root_edit = QLineEdit()
        self.ws_root_edit.setReadOnly(True)
        ws_row.addWidget(self.ws_root_edit, stretch=1)

        ws_browse = QPushButton("Обзор...")
        ws_browse.setObjectName("SoftButton")
        ws_browse.setCursor(Qt.CursorShape.PointingHandCursor)
        ws_browse.clicked.connect(self._choose_workspace_root)
        ws_row.addWidget(ws_browse)

        ws_open = QPushButton("Открыть папку")
        ws_open.setCursor(Qt.CursorShape.PointingHandCursor)
        ws_open.clicked.connect(lambda: self._open_storage_folder("workspace"))
        ws_row.addWidget(ws_open)
        wc.addLayout(ws_row)

        # Live category badges inside workspace card (2x3 grid so Settings never overflows horizontally)
        cat_grid = QGridLayout()
        cat_grid.setContentsMargins(0, 0, 0, 0)
        cat_grid.setHorizontalSpacing(8)
        cat_grid.setVerticalSpacing(6)
        self._ws_cat_badges: dict[str, QLabel] = {}
        cat_specs = (
            ("shots", "Скриншоты"),
            ("rec", "Записи"),
            ("img", "Изображения"),
            ("yt", "Загрузчик"),
            ("mp3", "MP3"),
            ("trim", "Нарезка"),
        )
        for idx, (key, label) in enumerate(cat_specs):
            b = QLabel(f"{label}: …")
            b.setObjectName("TagNeutral")
            cat_grid.addWidget(b, idx // 3, idx % 3, alignment=Qt.AlignmentFlag.AlignLeft)
            self._ws_cat_badges[key] = b
        cat_grid.setColumnStretch(3, 1)
        wc.addLayout(cat_grid)

        root.addWidget(ws_card)
        self._section_cards["storage"] = ws_card

        # ------------------------------------------------------------------
        # Section 1: Appearance & Tray Behavior
        # ------------------------------------------------------------------
        app_card = make_card()
        ac = QVBoxLayout(app_card)
        ac.setContentsMargins(16, 14, 16, 14)
        ac.setSpacing(12)

        ac_head = QHBoxLayout()
        ac_head.setSpacing(10)
        ac_head.addWidget(SkeuoIconLabel("settings", 36))
        ac_title = QLabel("Оформление и окно")
        ac_title.setObjectName("DropTitle")
        ac_head.addWidget(ac_title)
        ac_head.addStretch()
        ac.addLayout(ac_head)

        self.lang_segmented = SegmentedControl(LANGUAGE_OPTIONS)
        self.lang_segmented.changed.connect(self._on_language_changed)
        ac.addWidget(
            _make_setting_row(
                "Язык интерфейса",
                "По умолчанию определяется по языку Windows (русский для RU, английский для остальных). Переключается мгновенно.",
                self.lang_segmented,
            )
        )

        ac.addWidget(make_divider())

        self.theme_segmented = SegmentedControl([("dark", "Тёмная"), ("light", "Светлая")])
        self.theme_segmented.changed.connect(self._on_appearance_changed)
        ac.addWidget(
            _make_setting_row(
                "Тема интерфейса",
                "Тёмная тема по умолчанию в стиле WhiteWolf, можно мгновенно переключить на светлую.",
                self.theme_segmented,
            )
        )

        ac.addWidget(make_divider())

        self.accent_segmented = SegmentedControl(
            [("mint", "Mint"), ("cyan", "Cyan"), ("blue", "Blue"), ("indigo", "Indigo")]
        )
        self.accent_segmented.changed.connect(self._on_appearance_changed)
        ac.addWidget(
            _make_setting_row(
                "Цветовой акцент",
                "Выберите фирменный оттенок: ShiftApp Mint, Fono Cyan, WhiteVPN Blue или Legato Indigo.",
                self.accent_segmented,
            )
        )

        ac.addWidget(make_divider())

        self.tray_on_close_switch = ToggleSwitch()
        self.tray_on_close_switch.toggled.connect(self._save_general_settings)
        ac.addWidget(
            _make_setting_row(
                "Сворачивать в трей при закрытии окна",
                "Окно скрывается в системный трей, а глобальные горячие клавиши и мини-трей продолжают работать.",
                self.tray_on_close_switch,
            )
        )

        root.addWidget(app_card)
        self._section_cards["appearance"] = app_card

        # ------------------------------------------------------------------
        # Section 2: Screenshots (Storage Mode, Naming, Behavior & Hotkeys)
        # ------------------------------------------------------------------
        shots_card = make_card()
        sc = QVBoxLayout(shots_card)
        sc.setContentsMargins(16, 14, 16, 14)
        sc.setSpacing(12)

        sc_head = QHBoxLayout()
        sc_head.setSpacing(10)
        sc_head.addWidget(SkeuoIconLabel("shots", 36))
        sc_title = QLabel("Скриншоты: хранение, поведение и клавиши")
        sc_title.setObjectName("DropTitle")
        sc_head.addWidget(sc_title)
        sc_head.addStretch()
        sc.addLayout(sc_head)

        self.shot_storage_mode = SegmentedControl(
            [
                ("workspace", f"Общая (\\{WORKSPACE_SUBDIRS['shots']})"),
                ("custom", "Своя папка"),
            ]
        )
        self.shot_storage_mode.changed.connect(self._on_storage_mode_changed)
        sc.addWidget(
            _make_setting_row(
                "Хранение скриншотов",
                "По умолчанию сохраняются в подпапку общей директории; можно указать отдельную папку в любом месте.",
                self.shot_storage_mode,
            )
        )

        shot_dir_row = QHBoxLayout()
        shot_dir_row.setSpacing(8)
        self.shot_dir_edit = QLineEdit()
        self.shot_dir_edit.setReadOnly(True)
        shot_dir_row.addWidget(self.shot_dir_edit, stretch=1)

        self.shot_browse_btn = QPushButton("Обзор...")
        self.shot_browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.shot_browse_btn.clicked.connect(self._choose_shot_dir)
        shot_dir_row.addWidget(self.shot_browse_btn)

        self.shot_open_btn = QPushButton("Открыть папку")
        self.shot_open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.shot_open_btn.clicked.connect(lambda: self._open_storage_folder("shots"))
        shot_dir_row.addWidget(self.shot_open_btn)
        sc.addLayout(shot_dir_row)

        sc.addWidget(make_divider())

        # Format + Naming template
        fmt_row = QHBoxLayout()
        fmt_row.setSpacing(14)

        fmt_col = QVBoxLayout()
        fmt_col.setSpacing(4)
        fmt_lbl = QLabel("Формат файла")
        fmt_lbl.setObjectName("SectionTitle")
        fmt_col.addWidget(fmt_lbl)
        self.shot_format_combo = QComboBox()
        self.shot_format_combo.setMinimumWidth(190)
        for code, title in SHOT_FORMAT_OPTIONS:
            self.shot_format_combo.addItem(title, code)
        self.shot_format_combo.currentIndexChanged.connect(self._on_shot_naming_changed)
        fmt_col.addWidget(self.shot_format_combo)
        fmt_row.addLayout(fmt_col)

        naming_col = QVBoxLayout()
        naming_col.setSpacing(4)
        naming_lbl = QLabel("Шаблон имени файла")
        naming_lbl.setObjectName("SectionTitle")
        naming_col.addWidget(naming_lbl)
        self.shot_naming_combo = QComboBox()
        self.shot_naming_combo.setMinimumWidth(270)
        for code, title in SHOT_NAMING_OPTIONS:
            self.shot_naming_combo.addItem(title, code)
        self.shot_naming_combo.currentIndexChanged.connect(self._on_shot_naming_changed)
        naming_col.addWidget(self.shot_naming_combo)
        fmt_row.addLayout(naming_col, stretch=1)
        sc.addLayout(fmt_row)

        self.shot_name_preview = QLabel("")
        self.shot_name_preview.setObjectName("MutedLabel")
        sc.addWidget(self.shot_name_preview)

        sc.addWidget(make_divider())

        # Post-capture behavior
        self.after_segmented = SegmentedControl(
            [("toast", "Уведомление внизу"), ("editor", "Сразу редактор")]
        )
        self.after_segmented.changed.connect(self._save_general_settings)
        sc.addWidget(
            _make_setting_row(
                "Действие после съёмки",
                "Скриншот всегда мгновенно копируется в буфер (Ctrl+V). Выберите, что показывать поверх.",
                self.after_segmented,
            )
        )

        self.shot_auto_save_switch = ToggleSwitch()
        self.shot_auto_save_switch.toggled.connect(self._save_general_settings)
        sc.addWidget(
            _make_setting_row(
                "Автосохранение сразу при съёмке",
                "Если выключено — файл не засоряет диск, пока вы не нажмёте «Сохранить».",
                self.shot_auto_save_switch,
            )
        )

        self.shot_hide_window_switch = ToggleSwitch()
        self.shot_hide_window_switch.toggled.connect(self._save_general_settings)
        sc.addWidget(
            _make_setting_row(
                f"Скрывать окно {APP_NAME} при съёмке кнопкой",
                "Временно прячет главное окно перед захватом, если вы запускаете скриншот из интерфейса.",
                self.shot_hide_window_switch,
            )
        )

        self.shot_delay_combo = QComboBox()
        self.shot_delay_combo.setMinimumWidth(160)
        self.shot_delay_combo.addItem("Без задержки", 0)
        self.shot_delay_combo.addItem("3 секунды", 3)
        self.shot_delay_combo.addItem("5 секунд", 5)
        self.shot_delay_combo.currentIndexChanged.connect(self._save_general_settings)
        sc.addWidget(
            _make_setting_row(
                "Задержка перед захватом (из окна)",
                "Удобно, если нужно успеть открыть выпадающее меню перед съёмкой.",
                self.shot_delay_combo,
            )
        )

        sc.addWidget(make_divider())

        # Global hotkeys
        hk_head_row = QHBoxLayout()
        hk_title = QLabel("Глобальные горячие клавиши")
        hk_title.setObjectName("SectionTitle")
        hk_head_row.addWidget(hk_title)
        hk_head_row.addStretch()

        self.retry_hk_btn = QPushButton(" Перепроверить")
        self.retry_hk_btn.setObjectName("SmallButton")
        self.retry_hk_btn.setIcon(get_icon("refresh", 20, self.settings.ui_theme, self.settings.ui_accent))
        self.retry_hk_btn.setIconSize(QSize(20, 20))
        self.retry_hk_btn.setToolTip(
            "Повторно зарегистрировать горячие клавиши (например, после закрытия другой программы)"
        )
        self.retry_hk_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.retry_hk_btn.clicked.connect(self.hotkeys_changed.emit)
        hk_head_row.addWidget(self.retry_hk_btn)
        sc.addLayout(hk_head_row)

        area_wrap = QWidget()
        aw_l = QVBoxLayout(area_wrap)
        aw_l.setContentsMargins(0, 0, 0, 0)
        aw_l.setSpacing(4)
        self.area_hk_combo = QComboBox()
        self.area_hk_combo.setMinimumWidth(165)
        for key, label, _m, _v in AREA_HOTKEY_PRESETS:
            self.area_hk_combo.addItem(label, key)
        self.area_hk_combo.currentIndexChanged.connect(self._on_hotkey_changed)
        aw_l.addWidget(self.area_hk_combo, alignment=Qt.AlignmentFlag.AlignRight)
        self.area_hk_status = QLabel("")
        self.area_hk_status.setObjectName("MutedLabel")
        aw_l.addWidget(self.area_hk_status, alignment=Qt.AlignmentFlag.AlignRight)
        sc.addWidget(
            _make_setting_row(
                "Скриншот выделенной области",
                "Запускает мгновенное выделение на любом мониторе.",
                area_wrap,
            )
        )

        full_wrap = QWidget()
        fw_l = QVBoxLayout(full_wrap)
        fw_l.setContentsMargins(0, 0, 0, 0)
        fw_l.setSpacing(4)
        self.full_hk_combo = QComboBox()
        self.full_hk_combo.setMinimumWidth(165)
        for key, label, _m, _v in FULL_HOTKEY_PRESETS:
            self.full_hk_combo.addItem(label, key)
        self.full_hk_combo.currentIndexChanged.connect(self._on_hotkey_changed)
        fw_l.addWidget(self.full_hk_combo, alignment=Qt.AlignmentFlag.AlignRight)
        self.full_hk_status = QLabel("")
        self.full_hk_status.setObjectName("MutedLabel")
        fw_l.addWidget(self.full_hk_status, alignment=Qt.AlignmentFlag.AlignRight)
        sc.addWidget(
            _make_setting_row(
                "Скриншот всего экрана",
                "Моментально снимает активный монитор под курсором.",
                full_wrap,
            )
        )

        pick_wrap = QWidget()
        pw_l = QVBoxLayout(pick_wrap)
        pw_l.setContentsMargins(0, 0, 0, 0)
        pw_l.setSpacing(4)
        self.pick_hk_combo = QComboBox()
        self.pick_hk_combo.setMinimumWidth(165)
        for key, label, _m, _v in PICKER_HOTKEY_PRESETS:
            self.pick_hk_combo.addItem(label, key)
        self.pick_hk_combo.currentIndexChanged.connect(self._on_hotkey_changed)
        pw_l.addWidget(self.pick_hk_combo, alignment=Qt.AlignmentFlag.AlignRight)
        self.pick_hk_status = QLabel("")
        self.pick_hk_status.setObjectName("MutedLabel")
        pw_l.addWidget(self.pick_hk_status, alignment=Qt.AlignmentFlag.AlignRight)
        sc.addWidget(
            _make_setting_row(
                "Пипетка цвета с лупой",
                "Запускает пиксельную лупу 11×11 для копирования HEX/RGB.",
                pick_wrap,
            )
        )

        rec_hk_wrap = QWidget()
        rw_l = QVBoxLayout(rec_hk_wrap)
        rw_l.setContentsMargins(0, 0, 0, 0)
        rw_l.setSpacing(4)
        self.rec_hk_combo = QComboBox()
        self.rec_hk_combo.setMinimumWidth(165)
        for key, label, _m, _v in REC_HOTKEY_PRESETS:
            self.rec_hk_combo.addItem(label, key)
        self.rec_hk_combo.currentIndexChanged.connect(self._on_hotkey_changed)
        rw_l.addWidget(self.rec_hk_combo, alignment=Qt.AlignmentFlag.AlignRight)
        self.rec_hk_status = QLabel("")
        self.rec_hk_status.setObjectName("MutedLabel")
        rw_l.addWidget(self.rec_hk_status, alignment=Qt.AlignmentFlag.AlignRight)
        sc.addWidget(
            _make_setting_row(
                "Запись области экрана (старт / стоп)",
                "Запускает выделение области для записи, а при повторном нажатии — завершает запись.",
                rec_hk_wrap,
            )
        )

        root.addWidget(shots_card)
        self._section_cards["shots"] = shots_card

        # ------------------------------------------------------------------
        # Section 2.5: Screen Recording & Video Studio Storage
        # ------------------------------------------------------------------
        video_card = make_card()
        vc = QVBoxLayout(video_card)
        vc.setContentsMargins(16, 14, 16, 14)
        vc.setSpacing(12)

        vc_head = QHBoxLayout()
        vc_head.setSpacing(10)
        vc_head.addWidget(SkeuoIconLabel("record", 36))
        vc_title = QLabel("Запись экрана и обработка видео")
        vc_title.setObjectName("DropTitle")
        vc_head.addWidget(vc_title)
        vc_head.addStretch()
        vc.addLayout(vc_head)

        self.rec_storage_mode = SegmentedControl(
            [
                ("workspace", f"Общая (\\{WORKSPACE_SUBDIRS['rec']})"),
                ("custom", "Своя папка"),
            ]
        )
        self.rec_storage_mode.changed.connect(self._on_storage_mode_changed)
        vc.addWidget(
            _make_setting_row(
                "Хранение записей экрана",
                "Готовые MP4 и GIF-записи экрана; автоматически видны в «Сжатии видео» и «Видео → MP3».",
                self.rec_storage_mode,
            )
        )

        rec_dir_row = QHBoxLayout()
        rec_dir_row.setSpacing(8)
        self.rec_dir_edit = QLineEdit()
        self.rec_dir_edit.setReadOnly(True)
        rec_dir_row.addWidget(self.rec_dir_edit, stretch=1)

        rec_browse = QPushButton("Обзор...")
        rec_browse.setCursor(Qt.CursorShape.PointingHandCursor)
        rec_browse.clicked.connect(self._choose_rec_dir)
        rec_dir_row.addWidget(rec_browse)

        rec_open = QPushButton("Открыть папку")
        rec_open.setCursor(Qt.CursorShape.PointingHandCursor)
        rec_open.clicked.connect(lambda: self._open_storage_folder("rec"))
        rec_dir_row.addWidget(rec_open)
        vc.addLayout(rec_dir_row)

        vc.addWidget(make_divider())

        self.rec_format = SegmentedControl([("mp4", "MP4"), ("gif", "GIF")])
        self.rec_format.changed.connect(self._save_general_settings)
        vc.addWidget(_make_setting_row("Формат записи", "", self.rec_format))
        self.rec_fps = QComboBox()
        for fps in (15, 24, 30, 60):
            self.rec_fps.addItem(f"{fps} fps", fps)
        self.rec_fps.currentIndexChanged.connect(self._save_general_settings)
        vc.addWidget(_make_setting_row("Частота кадров", "", self.rec_fps))
        self.rec_cursor = ToggleSwitch()
        self.rec_cursor.toggled.connect(self._save_general_settings)
        vc.addWidget(_make_setting_row("Записывать курсор", "", self.rec_cursor))
        vc.addWidget(make_divider())

        # Screen Recording Audio Controls (System Audio Loopback + Microphone Device)
        self.rec_sys_audio_switch = ToggleSwitch()
        self.rec_sys_audio_switch.toggled.connect(self._save_general_settings)
        vc.addWidget(
            _make_setting_row(
                "Записывать звук экрана (ПК)",
                "Системный звук Windows (WASAPI Loopback) — работает без «Стереомикшера». Можно переключать перед стартом.",
                self.rec_sys_audio_switch,
            )
        )

        self.rec_mic_switch = ToggleSwitch()
        self.rec_mic_switch.toggled.connect(self._save_general_settings)
        vc.addWidget(
            _make_setting_row(
                "Записывать микрофон по умолчанию",
                "Включает запись голоса с микрофона (также можно включать/выключать прямо на панели перед стартом).",
                self.rec_mic_switch,
            )
        )

        mic_wrap = QWidget()
        mw_l = QHBoxLayout(mic_wrap)
        mw_l.setContentsMargins(0, 0, 0, 0)
        mw_l.setSpacing(6)
        self.rec_mic_combo = QComboBox()
        self.rec_mic_combo.setMinimumWidth(185)
        self.rec_mic_combo.setMaximumWidth(280)
        self.rec_mic_combo.currentIndexChanged.connect(self._save_general_settings)
        mw_l.addWidget(self.rec_mic_combo)

        self.refresh_mics_btn = QPushButton()
        self.refresh_mics_btn.setObjectName("SmallButton")
        self.refresh_mics_btn.setFixedSize(34, 30)
        self.refresh_mics_btn.setIcon(get_icon("refresh", 20, self.settings.ui_theme, self.settings.ui_accent))
        self.refresh_mics_btn.setIconSize(QSize(20, 20))
        self.refresh_mics_btn.setToolTip("Обновить список подключённых микрофонов")
        self.refresh_mics_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_mics_btn.clicked.connect(self._populate_microphones)
        mw_l.addWidget(self.refresh_mics_btn)
        vc.addWidget(
            _make_setting_row(
                "Микрофон для записи экрана",
                "По умолчанию используется системный микрофон Windows.",
                mic_wrap,
            )
        )

        vc.addWidget(make_divider())

        self.video_folder_mode = SegmentedControl(
            [
                ("workspace", f"Общая (\\{WORKSPACE_SUBDIRS['rec']})"),
                ("source", "Исходник"),
                ("custom", "Своя"),
            ]
        )
        self.video_folder_mode.changed.connect(self._on_storage_mode_changed)
        vc.addWidget(
            _make_setting_row(
                "Сохранение сжатых и обрезанных видео",
                "Сюда сохраняются сжатые видео и фрагменты MP4.",
                self.video_folder_mode,
            )
        )

        self.video_dir_wrap = QWidget()
        self.video_dir_wrap.setStyleSheet("background: transparent;")
        vd_row = QHBoxLayout(self.video_dir_wrap)
        vd_row.setContentsMargins(0, 0, 0, 0)
        vd_row.setSpacing(8)
        self.video_dir_edit = QLineEdit()
        self.video_dir_edit.setReadOnly(True)
        vd_row.addWidget(self.video_dir_edit, stretch=1)
        video_browse = QPushButton("Обзор...")
        video_browse.setCursor(Qt.CursorShape.PointingHandCursor)
        video_browse.clicked.connect(self._choose_video_dir)
        vd_row.addWidget(video_browse)
        video_open = QPushButton("Открыть")
        video_open.setCursor(Qt.CursorShape.PointingHandCursor)
        video_open.clicked.connect(lambda: self._open_storage_folder("video"))
        vd_row.addWidget(video_open)
        vc.addWidget(self.video_dir_wrap)

        vc.addWidget(make_divider())

        self.img_folder_mode = SegmentedControl(
            [
                ("workspace", f"Общая (\\{WORKSPACE_SUBDIRS['img']})"),
                ("source", "Исходник"),
                ("custom", "Своя"),
            ]
        )
        self.img_folder_mode.changed.connect(self._on_storage_mode_changed)
        vc.addWidget(
            _make_setting_row(
                "Сохранение «Конвертер изображений»",
                "Куда сохранять оптимизированные WebP, JPG, PNG и ICO.",
                self.img_folder_mode,
            )
        )

        self.img_dir_wrap = QWidget()
        self.img_dir_wrap.setStyleSheet("background: transparent;")
        id_row = QHBoxLayout(self.img_dir_wrap)
        id_row.setContentsMargins(0, 0, 0, 0)
        id_row.setSpacing(8)
        self.img_dir_edit = QLineEdit()
        self.img_dir_edit.setReadOnly(True)
        id_row.addWidget(self.img_dir_edit, stretch=1)
        img_browse = QPushButton("Обзор...")
        img_browse.setCursor(Qt.CursorShape.PointingHandCursor)
        img_browse.clicked.connect(self._choose_img_dir)
        id_row.addWidget(img_browse)
        img_open = QPushButton("Открыть")
        img_open.setCursor(Qt.CursorShape.PointingHandCursor)
        img_open.clicked.connect(lambda: self._open_storage_folder("img"))
        id_row.addWidget(img_open)
        vc.addWidget(self.img_dir_wrap)

        root.addWidget(video_card)
        self._section_cards["video"] = video_card

        # ------------------------------------------------------------------
        # Section 3: YouTube Downloader
        # ------------------------------------------------------------------
        yt_card = make_card()
        yc = QVBoxLayout(yt_card)
        yc.setContentsMargins(16, 14, 16, 14)
        yc.setSpacing(12)

        yc_head = QHBoxLayout()
        yc_head.setSpacing(10)
        yc_head.addWidget(SkeuoIconLabel("youtube", 36))
        yc_title = QLabel("Загрузчик: папка, прокси, cookies и yt-dlp")
        yc_title.setObjectName("DropTitle")
        yc_title.setWordWrap(True)
        yc_head.addWidget(yc_title, stretch=1)
        yc.addLayout(yc_head)

        self.yt_storage_mode = SegmentedControl(
            [
                ("workspace", f"Общая (\\{WORKSPACE_SUBDIRS['yt']})"),
                ("custom", "Своя папка"),
            ]
        )
        self.yt_storage_mode.changed.connect(self._on_storage_mode_changed)
        yc.addWidget(
            _make_setting_row(
                "Хранение загрузок YouTube",
                "Скачанные ролики автоматически подхватываются в «Видео → MP3» и «Нарезке аудио».",
                self.yt_storage_mode,
            )
        )

        yt_dir_row = QHBoxLayout()
        yt_dir_row.setSpacing(8)
        self.yt_dir_edit = QLineEdit()
        self.yt_dir_edit.setReadOnly(True)
        yt_dir_row.addWidget(self.yt_dir_edit, stretch=1)

        self.yt_browse_btn = QPushButton("Обзор...")
        self.yt_browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.yt_browse_btn.clicked.connect(self._choose_yt_dir)
        yt_dir_row.addWidget(self.yt_browse_btn)

        self.yt_open_btn = QPushButton("Открыть папку")
        self.yt_open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.yt_open_btn.clicked.connect(lambda: self._open_storage_folder("yt"))
        yt_dir_row.addWidget(self.yt_open_btn)
        yc.addLayout(yt_dir_row)

        yc.addWidget(make_divider())

        proxy_lbl = QLabel("Прокси-сервер (опционально)")
        proxy_lbl.setObjectName("SectionTitle")
        yc.addWidget(proxy_lbl)

        self.yt_proxy_edit = QLineEdit()
        self.yt_proxy_edit.setPlaceholderText("Например: http://127.0.0.1:10808 или socks5://127.0.0.1:1080")
        self.yt_proxy_edit.setClearButtonEnabled(True)
        self.yt_proxy_edit.editingFinished.connect(self._save_general_settings)
        self.yt_proxy_edit.textChanged.connect(self._save_general_settings)
        yc.addWidget(self.yt_proxy_edit)

        yc.addWidget(make_divider())
        security = QLabel("Безопасность загрузок")
        security.setObjectName("SectionTitle")
        yc.addWidget(security)
        rules = QLabel(
            "Ссылки проверяются с вашего компьютера. Сайт видит IP даже без входа. "
            "Скачивайте только разрешённые материалы. Одновременно работает одна загрузка или проверка ссылки, включая MCP. "
            "При ошибке 429 или CAPTCHA загрузка останавливается. Внешние настройки yt-dlp не используются."
        )
        rules.setObjectName("MutedLabel")
        rules.setWordWrap(True)
        yc.addWidget(rules)
        self.yt_pause_combo = QComboBox()
        for seconds in PLAYLIST_PAUSES:
            self.yt_pause_combo.addItem(f"{seconds} с", seconds)
        self.yt_pause_combo.currentIndexChanged.connect(self._save_general_settings)
        yc.addWidget(_make_setting_row("Пауза в плейлисте", "Перед каждой загрузкой, включая первую.", self.yt_pause_combo))
        self.yt_confirm_combo = QComboBox()
        for size in PLAYLIST_THRESHOLDS:
            self.yt_confirm_combo.addItem("Всегда" if size == 1 else f"От {size}", size)
        self.yt_confirm_combo.currentIndexChanged.connect(self._save_general_settings)
        yc.addWidget(_make_setting_row("Подтверждение плейлиста", "Если размер неизвестен, спросим в любом случае.", self.yt_confirm_combo))

        self.yt_cookies_combo = QComboBox()
        self.yt_cookies_combo.setMinimumWidth(190)
        for code, title in BROWSER_COOKIES_OPTIONS:
            self.yt_cookies_combo.addItem(title, code)
        self.yt_cookies_combo.currentIndexChanged.connect(self._on_cookies_mode_changed)
        yc.addWidget(
            _make_setting_row(
                "Cookies для авторизации",
                "Для открытых ссылок оставьте cookies выключенными. При входе есть риск блокировки аккаунта.",
                self.yt_cookies_combo,
            )
        )

        self.yt_cookies_file_wrap = QWidget()
        self.yt_cookies_file_wrap.setObjectName("SubRowWrap")
        cfl = QHBoxLayout(self.yt_cookies_file_wrap)
        cfl.setContentsMargins(0, 0, 0, 0)
        cfl.setSpacing(8)
        self.yt_cookies_file_edit = QLineEdit()
        self.yt_cookies_file_edit.setReadOnly(True)
        self.yt_cookies_file_edit.setPlaceholderText("Выберите экспортированный файл cookies.txt (Netscape format)…")
        cfl.addWidget(self.yt_cookies_file_edit, stretch=1)

        self.yt_cookies_browse_btn = QPushButton("Выбрать cookies.txt…")
        self.yt_cookies_browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.yt_cookies_browse_btn.clicked.connect(self._choose_cookies_file)
        cfl.addWidget(self.yt_cookies_browse_btn)

        self.yt_cookies_clear_btn = QPushButton("Очистить")
        self.yt_cookies_clear_btn.setObjectName("SmallButton")
        self.yt_cookies_clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.yt_cookies_clear_btn.clicked.connect(self._clear_cookies_file)
        cfl.addWidget(self.yt_cookies_clear_btn)
        yc.addWidget(self.yt_cookies_file_wrap)

        yc.addWidget(make_divider())

        yt_eng_row = QHBoxLayout()
        yt_eng_row.setSpacing(10)

        eng_v = QVBoxLayout()
        eng_v.setSpacing(2)
        eng_title = QLabel("Движок yt-dlp")
        eng_title.setObjectName("SectionTitle")
        eng_v.addWidget(eng_title)
        self.yt_dlp_ver_label = QLabel("Версия: проверка...")
        self.yt_dlp_ver_label.setObjectName("MutedLabel")
        eng_v.addWidget(self.yt_dlp_ver_label)
        yt_eng_row.addLayout(eng_v, stretch=1)

        self.update_ytdlp_btn = QPushButton("Обновить yt-dlp")
        self.update_ytdlp_btn.setObjectName("SoftButton")
        self.update_ytdlp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_ytdlp_btn.clicked.connect(self._start_yt_dlp_update)
        yt_eng_row.addWidget(self.update_ytdlp_btn)
        yc.addLayout(yt_eng_row)

        self.yt_update_banner = QLabel("")
        self.yt_update_banner.setObjectName("BannerNormal")
        self.yt_update_banner.setWordWrap(True)
        self.yt_update_banner.setVisible(False)
        yc.addWidget(self.yt_update_banner)

        root.addWidget(yt_card)
        self._section_cards["yt"] = yt_card

        # ------------------------------------------------------------------
        # Section 4: Audio & MP3 Defaults
        # ------------------------------------------------------------------
        audio_card = make_card()
        auc = QVBoxLayout(audio_card)
        auc.setContentsMargins(16, 14, 16, 14)
        auc.setSpacing(12)

        auc_head = QHBoxLayout()
        auc_head.setSpacing(10)
        auc_head.addWidget(SkeuoIconLabel("mp3", 36))
        auc_title = QLabel("Видео → MP3 и Нарезка аудио")
        auc_title.setObjectName("DropTitle")
        auc_head.addWidget(auc_title)
        auc_head.addStretch()
        auc.addLayout(auc_head)

        self.mp3_bitrate_combo = QComboBox()
        self.mp3_bitrate_combo.setMinimumWidth(190)
        for br in BITRATE_OPTIONS:
            suffix = " (по умолчанию)" if br == 192 else ""
            self.mp3_bitrate_combo.addItem(f"{br} кбит/с{suffix}", br)
        self.mp3_bitrate_combo.currentIndexChanged.connect(self._save_audio_bitrate)
        auc.addWidget(
            _make_setting_row(
                "Битрейт MP3 по умолчанию",
                "Используется в инструментах «Видео → MP3» и «Нарезка аудио».",
                self.mp3_bitrate_combo,
            )
        )

        auc.addWidget(make_divider())

        # Video -> MP3 output mode (workspace / source / custom)
        self.mp3_folder_mode = SegmentedControl(
            [
                ("workspace", f"Общая (\\{WORKSPACE_SUBDIRS['mp3']})"),
                ("source", "Исходник"),
                ("custom", "Своя"),
            ]
        )
        self.mp3_folder_mode.changed.connect(self._on_storage_mode_changed)
        auc.addWidget(
            _make_setting_row(
                "Сохранение «Видео → MP3»",
                f"Общая категория {APP_NAME}, папка исходного видео или произвольная директория.",
                self.mp3_folder_mode,
            )
        )

        self.mp3_dir_wrap = QWidget()
        self.mp3_dir_wrap.setStyleSheet("background: transparent;")
        md_row = QHBoxLayout(self.mp3_dir_wrap)
        md_row.setContentsMargins(0, 0, 0, 0)
        md_row.setSpacing(8)
        self.mp3_dir_edit = QLineEdit()
        self.mp3_dir_edit.setReadOnly(True)
        md_row.addWidget(self.mp3_dir_edit, stretch=1)
        self.mp3_browse_btn = QPushButton("Обзор...")
        self.mp3_browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mp3_browse_btn.clicked.connect(self._choose_mp3_dir)
        md_row.addWidget(self.mp3_browse_btn)
        mp3_open = QPushButton("Открыть")
        mp3_open.setCursor(Qt.CursorShape.PointingHandCursor)
        mp3_open.clicked.connect(lambda: self._open_storage_folder("mp3"))
        md_row.addWidget(mp3_open)
        auc.addWidget(self.mp3_dir_wrap)

        auc.addWidget(make_divider())

        # Trim output mode (workspace / source / custom)
        self.trim_folder_mode = SegmentedControl(
            [
                ("workspace", f"Общая (\\{WORKSPACE_SUBDIRS['trim']})"),
                ("source", "Исходник"),
                ("custom", "Своя"),
            ]
        )
        self.trim_folder_mode.changed.connect(self._on_storage_mode_changed)
        auc.addWidget(
            _make_setting_row(
                "Сохранение «Нарезка аудио»",
                "Куда сохранять вырезанные аудиофрагменты.",
                self.trim_folder_mode,
            )
        )

        self.trim_dir_wrap = QWidget()
        self.trim_dir_wrap.setStyleSheet("background: transparent;")
        td_row = QHBoxLayout(self.trim_dir_wrap)
        td_row.setContentsMargins(0, 0, 0, 0)
        td_row.setSpacing(8)
        self.trim_dir_edit = QLineEdit()
        self.trim_dir_edit.setReadOnly(True)
        td_row.addWidget(self.trim_dir_edit, stretch=1)
        self.trim_browse_btn = QPushButton("Обзор...")
        self.trim_browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.trim_browse_btn.clicked.connect(self._choose_trim_dir)
        td_row.addWidget(self.trim_browse_btn)
        trim_open = QPushButton("Открыть")
        trim_open.setCursor(Qt.CursorShape.PointingHandCursor)
        trim_open.clicked.connect(lambda: self._open_storage_folder("trim"))
        td_row.addWidget(trim_open)
        auc.addWidget(self.trim_dir_wrap)

        root.addWidget(audio_card)
        self._section_cards["audio"] = audio_card

        self.mcp_panel = McpPanel(self.settings)
        root.addWidget(self.mcp_panel)
        self._section_cards["mcp"] = self.mcp_panel

        # ------------------------------------------------------------------
        # Section 5: About & GitHub Releases Auto-Updater
        # ------------------------------------------------------------------
        upd_card = make_card()
        uc = QVBoxLayout(upd_card)
        uc.setContentsMargins(16, 14, 16, 14)
        uc.setSpacing(12)

        upd_head = QHBoxLayout()
        upd_head.setSpacing(10)
        upd_head.addWidget(SkeuoIconLabel("brand", 36))
        upd_title_v = QVBoxLayout()
        upd_title_v.setContentsMargins(0, 0, 0, 0)
        upd_title_v.setSpacing(1)
        upd_title = QLabel(f"О программе и обновления {APP_NAME}")
        upd_title.setObjectName("DropTitle")
        upd_title.setWordWrap(True)
        upd_title_v.addWidget(upd_title)
        upd_sub = QLabel(f"Текущая версия: v{APP_VERSION} · Автообновление через GitHub Releases")
        upd_sub.setObjectName("MutedLabel")
        upd_title_v.addWidget(upd_sub)
        upd_head.addLayout(upd_title_v, stretch=1)
        uc.addLayout(upd_head)

        self.upd_auto_switch = ToggleSwitch()
        self.upd_auto_switch.toggled.connect(self._save_general_settings)
        uc.addWidget(
            _make_setting_row(
                "Проверять обновления при запуске",
                "Проверка идёт в фоне. При повторном запуске результат хранится 15 минут.",
                self.upd_auto_switch,
            )
        )

        repo_lbl = QLabel("Репозиторий GitHub для обновлений (owner/repo)")
        repo_lbl.setObjectName("SectionTitle")
        uc.addWidget(repo_lbl)

        self.upd_repo_edit = QLineEdit()
        self.upd_repo_edit.setMinimumWidth(0)
        self.upd_repo_edit.setPlaceholderText("Например: whitewolf06/PrismTools или https://github.com/whitewolf06/PrismTools")
        self.upd_repo_edit.setClearButtonEnabled(True)
        self.upd_repo_edit.editingFinished.connect(self._save_general_settings)
        uc.addWidget(self.upd_repo_edit)

        upd_btn_row = FlowLayout(h_spacing=8, v_spacing=8)
        self.check_app_upd_btn = QPushButton("Проверить обновления")
        self.check_app_upd_btn.setObjectName("SoftButton")
        self.check_app_upd_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.check_app_upd_btn.clicked.connect(lambda: self.check_app_updates(silent=False))
        upd_btn_row.addWidget(self.check_app_upd_btn)

        self.install_app_upd_btn = QPushButton("Скачать и установить")
        self.install_app_upd_btn.setObjectName("PrimaryButton")
        self.install_app_upd_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.install_app_upd_btn.clicked.connect(self.start_app_update)
        self.install_app_upd_btn.setVisible(False)
        upd_btn_row.addWidget(self.install_app_upd_btn)

        self.open_release_btn = QPushButton("Открыть релиз на GitHub")
        self.open_release_btn.setObjectName("GhostButton")
        self.open_release_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_release_btn.clicked.connect(self._open_latest_release_page)
        upd_btn_row.addWidget(self.open_release_btn)

        self.changelog_btn = QPushButton("История изменений")
        self.changelog_btn.setObjectName("GhostButton")
        self.changelog_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.changelog_btn.clicked.connect(self.open_changelog_requested.emit)
        upd_btn_row.addWidget(self.changelog_btn)

        self.manage_modules_btn = QPushButton("Настроить модули...")
        self.manage_modules_btn.setObjectName("GhostButton")
        self.manage_modules_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.manage_modules_btn.clicked.connect(self.open_modules_requested.emit)
        upd_btn_row.addWidget(self.manage_modules_btn)
        uc.addLayout(upd_btn_row)

        self.app_upd_progress = QProgressBar()
        self.app_upd_progress.setRange(0, 100)
        self.app_upd_progress.setValue(0)
        self.app_upd_progress.setTextVisible(False)
        self.app_upd_progress.setVisible(False)
        uc.addWidget(self.app_upd_progress)

        self.app_upd_banner = QLabel("")
        self.app_upd_banner.setObjectName("BannerNormal")
        self.app_upd_banner.setWordWrap(True)
        self.app_upd_banner.setVisible(False)
        uc.addWidget(self.app_upd_banner)

        root.addWidget(upd_card)
        self._section_cards["updates"] = upd_card
        root.addStretch(1)

    # ---------- Load / Sync ----------
    def _load_from_settings(self) -> None:
        self._loading = True
        try:
            self.ws_root_edit.setText(self.settings.workspace_root)

            self.lang_segmented.set_value(self.settings.ui_language, emit=False)
            self.theme_segmented.set_value(self.settings.ui_theme, emit=False)
            self.accent_segmented.set_value(self.settings.ui_accent, emit=False)
            self.tray_on_close_switch.setChecked(self.settings.shot_tray_on_close)

            # Screenshots
            self.shot_storage_mode.set_value(
                "custom" if self.settings.shot_use_custom_dir else "workspace", emit=False
            )
            f_idx = self.shot_format_combo.findData(self.settings.shot_format)
            if f_idx >= 0:
                self.shot_format_combo.setCurrentIndex(f_idx)
            n_idx = self.shot_naming_combo.findData(self.settings.shot_naming)
            if n_idx >= 0:
                self.shot_naming_combo.setCurrentIndex(n_idx)
            self.after_segmented.set_value(self.settings.shot_after_capture, emit=False)
            self.shot_auto_save_switch.setChecked(self.settings.shot_auto_save)
            self.shot_hide_window_switch.setChecked(self.settings.shot_hide_window)
            d_idx = self.shot_delay_combo.findData(self.settings.shot_delay_sec)
            if d_idx >= 0:
                self.shot_delay_combo.setCurrentIndex(d_idx)

            a_idx = self.area_hk_combo.findData(self.settings.shot_hotkey_area)
            if a_idx >= 0:
                self.area_hk_combo.setCurrentIndex(a_idx)
            fl_idx = self.full_hk_combo.findData(self.settings.shot_hotkey_full)
            if fl_idx >= 0:
                self.full_hk_combo.setCurrentIndex(fl_idx)
            pk_idx = self.pick_hk_combo.findData(self.settings.picker_hotkey)
            if pk_idx >= 0:
                self.pick_hk_combo.setCurrentIndex(pk_idx)
            rk_idx = self.rec_hk_combo.findData(self.settings.rec_hotkey)
            if rk_idx >= 0:
                self.rec_hk_combo.setCurrentIndex(rk_idx)

            # Recordings / Video / Images
            self.rec_storage_mode.set_value(
                "custom" if self.settings.rec_use_custom_dir else "workspace", emit=False
            )
            self.rec_format.set_value(self.settings.rec_format)
            self.rec_fps.setCurrentIndex(self.rec_fps.findData(self.settings.rec_fps))
            self.rec_cursor.setChecked(self.settings.rec_draw_mouse)
            self.rec_sys_audio_switch.setChecked(self.settings.rec_audio_system)
            self.rec_mic_switch.setChecked(self.settings.rec_audio_mic)
            self._populate_microphones(select_id=self.settings.rec_mic_device)
            self.video_folder_mode.set_value(self.settings.video_output_mode, emit=False)
            self.img_folder_mode.set_value(self.settings.img_output_mode, emit=False)

            # YouTube
            self.yt_storage_mode.set_value(
                "custom" if self.settings.yt_use_custom_dir else "workspace", emit=False
            )
            self.yt_proxy_edit.setText(self.settings.yt_proxy)
            self.yt_pause_combo.setCurrentIndex(self.yt_pause_combo.findData(self.settings.yt_playlist_pause))
            self.yt_confirm_combo.setCurrentIndex(self.yt_confirm_combo.findData(self.settings.yt_playlist_confirm))
            c_idx = self.yt_cookies_combo.findData(self.settings.yt_cookies_browser)
            if c_idx >= 0:
                self.yt_cookies_combo.setCurrentIndex(c_idx)
            self.yt_cookies_file_edit.setText(self.settings.yt_cookies_file)
            self.yt_cookies_file_wrap.setVisible(self.settings.yt_cookies_browser == "file")

            # Audio / MP3
            br_idx = self.mp3_bitrate_combo.findData(self.settings.mp3_bitrate)
            if br_idx >= 0:
                self.mp3_bitrate_combo.setCurrentIndex(br_idx)
            self.mp3_folder_mode.set_value(self.settings.mp3_output_mode, emit=False)
            self.trim_folder_mode.set_value(self.settings.trim_output_mode, emit=False)

            # Updates
            self.upd_auto_switch.setChecked(self.settings.update_auto_check)
            self.upd_repo_edit.setText(self.settings.update_repo)
        finally:
            self._loading = False

        self._refresh_shot_name_preview()
        self._sync_storage_path_displays()

    def sync_from_settings(self) -> None:
        self._load_from_settings()

    def sync_theme_controls(self, theme_name: str, accent_name: str) -> None:
        self._loading = True
        try:
            self.theme_segmented.set_value(theme_name, emit=False)
            self.accent_segmented.set_value(accent_name, emit=False)
        finally:
            self._loading = False

    def focus_section(self, key: str = "all") -> None:
        if key == "images":
            key = "video"
        if key != "all" and key not in self._section_cards:
            key = "all"
        self.category_filter.set_value(key, emit=False)
        self._on_category_changed(key)
        self.scroll.verticalScrollBar().setValue(0)

    def _on_category_changed(self, key: str) -> None:
        for sec_key, card in self._section_cards.items():
            card.setVisible(key == "all" or sec_key == key)

    def _refresh_shot_name_preview(self) -> None:
        ext = str(self.shot_format_combo.currentData() or "png")
        naming = str(self.shot_naming_combo.currentData() or "screenshot_ymd")
        sample = format_screenshot_filename(naming=naming, ext=ext)
        self.shot_name_preview.setText(f"Пример имени файла:  {sample}")

    def _sync_storage_path_displays(self) -> None:
        self.mcp_panel.refresh()
        self.ws_root_edit.setText(self.settings.workspace_root)

        self.shot_dir_edit.setText(self.settings.get_shots_dir())
        self.rec_dir_edit.setText(self.settings.get_recordings_dir())
        self.video_dir_wrap.setVisible(self.settings.video_output_mode != "source")
        self.video_dir_edit.setText(self.settings.get_video_out_dir())
        self.img_dir_wrap.setVisible(self.settings.img_output_mode != "source")
        self.img_dir_edit.setText(self.settings.get_images_dir())
        self.yt_dir_edit.setText(self.settings.get_youtube_dir())

        mp3_mode = self.settings.mp3_output_mode
        self.mp3_dir_wrap.setVisible(mp3_mode != "source")
        self.mp3_dir_edit.setText(self.settings.get_mp3_dir())

        trim_mode = self.settings.trim_output_mode
        self.trim_dir_wrap.setVisible(trim_mode != "source")
        self.trim_dir_edit.setText(self.settings.get_trim_dir())

        # Refresh workspace summary badges
        specs = [
            ("shots", "Скриншоты", not self.settings.shot_use_custom_dir, self.settings.get_shots_dir()),
            ("rec", "Записи", not self.settings.rec_use_custom_dir, self.settings.get_recordings_dir()),
            ("img", "Изображения", self.settings.img_output_mode == "workspace", self.settings.get_images_dir()),
            ("yt", "Загрузчик", not self.settings.yt_use_custom_dir, self.settings.get_youtube_dir()),
            ("mp3", "MP3", self.settings.mp3_output_mode == "workspace", self.settings.get_mp3_dir()),
            ("trim", "Нарезка", self.settings.trim_output_mode == "workspace", self.settings.get_trim_dir()),
        ]
        for key, label, is_ws, resolved in specs:
            b = self._ws_cat_badges[key]
            if is_ws:
                b.setText(f"{label}: \\{WORKSPACE_SUBDIRS[key]}")
                b.setObjectName("TagOk")
                b.setToolTip(resolved)
            elif key in ("mp3", "trim", "img") and (
                (key == "mp3" and self.settings.mp3_output_mode == "source")
                or (key == "trim" and self.settings.trim_output_mode == "source")
                or (key == "img" and self.settings.img_output_mode == "source")
            ):
                b.setText(f"{label}: исходник")
                b.setObjectName("TagNeutral")
                b.setToolTip("Сохраняется в папке исходного файла")
            else:
                b.setText(f"{label}: своя папка")
                b.setObjectName("TagNeutral")
                b.setToolTip(resolved)
            b.style().unpolish(b)
            b.style().polish(b)

    def _on_language_changed(self, lang: str) -> None:
        if self._loading:
            return
        if lang not in ("auto", "ru", "en"):
            lang = "auto"
        self.settings.ui_language = lang
        save_settings(self.settings)
        self.language_changed.emit(lang)

    def _on_appearance_changed(self, _val: str) -> None:
        if self._loading:
            return
        theme_name = self.theme_segmented.value()
        accent_name = self.accent_segmented.value()
        self.settings.ui_theme = theme_name
        self.settings.ui_accent = accent_name
        save_settings(self.settings)
        self.theme_changed.emit(theme_name, accent_name)

    def _on_shot_naming_changed(self) -> None:
        self._refresh_shot_name_preview()
        self._save_general_settings()

    def _on_hotkey_changed(self) -> None:
        if self._loading:
            return
        self.settings.shot_hotkey_area = str(self.area_hk_combo.currentData())
        self.settings.shot_hotkey_full = str(self.full_hk_combo.currentData())
        self.settings.picker_hotkey = str(self.pick_hk_combo.currentData())
        self.settings.rec_hotkey = str(self.rec_hk_combo.currentData())
        save_settings(self.settings)
        self.hotkeys_changed.emit()
        self.settings_updated.emit()

    def _save_audio_bitrate(self) -> None:
        if self._loading:
            return
        br = int(self.mp3_bitrate_combo.currentData())
        self.settings.mp3_bitrate = br
        self.settings.trim_bitrate = br
        save_settings(self.settings)
        self.settings_updated.emit()

    def _on_storage_mode_changed(self, _val: str) -> None:
        if self._loading:
            return
        prev_shots = self.settings.get_shots_dir()

        self.settings.shot_use_custom_dir = self.shot_storage_mode.value() == "custom"
        self.settings.rec_use_custom_dir = self.rec_storage_mode.value() == "custom"
        self.settings.video_output_mode = self.video_folder_mode.value()
        self.settings.img_output_mode = self.img_folder_mode.value()
        self.settings.yt_use_custom_dir = self.yt_storage_mode.value() == "custom"
        self.settings.mp3_output_mode = self.mp3_folder_mode.value()
        self.settings.mp3_use_source_dir = self.settings.mp3_output_mode == "source"
        self.settings.trim_output_mode = self.trim_folder_mode.value()
        self.settings.trim_use_source_dir = self.settings.trim_output_mode == "source"

        self.settings.ensure_workspace_folders()
        save_settings(self.settings)
        self._sync_storage_path_displays()
        self.settings_updated.emit()
        self.storage_paths_changed.emit()
        if self.settings.get_shots_dir() != prev_shots:
            self.screenshots_dir_changed.emit()

    def _save_general_settings(self, *_args) -> None:
        if self._loading:
            return
        self.settings.shot_tray_on_close = self.tray_on_close_switch.isChecked()
        self.settings.shot_format = str(self.shot_format_combo.currentData() or "png")
        self.settings.shot_naming = str(self.shot_naming_combo.currentData() or "screenshot_ymd")
        self.settings.shot_after_capture = self.after_segmented.value()
        self.settings.shot_auto_save = self.shot_auto_save_switch.isChecked()
        self.settings.shot_hide_window = self.shot_hide_window_switch.isChecked()
        self.settings.shot_delay_sec = int(self.shot_delay_combo.currentData() or 0)

        self.settings.rec_format = self.rec_format.value()
        self.settings.rec_fps = int(self.rec_fps.currentData() or 30)
        self.settings.rec_draw_mouse = self.rec_cursor.isChecked()
        self.settings.rec_audio_system = self.rec_sys_audio_switch.isChecked()
        self.settings.rec_audio_mic = self.rec_mic_switch.isChecked()
        mic_data = self.rec_mic_combo.currentData()
        if mic_data:
            self.settings.rec_mic_device = str(mic_data)

        self.settings.yt_proxy = self.yt_proxy_edit.text().strip()
        self.settings.yt_playlist_pause = int(self.yt_pause_combo.currentData() or 10)
        self.settings.yt_playlist_confirm = int(self.yt_confirm_combo.currentData() or 20)
        self.settings.update_auto_check = self.upd_auto_switch.isChecked()
        raw_repo = self.upd_repo_edit.text().strip()
        new_repo = normalize_github_repo(raw_repo) or raw_repo
        if new_repo != self.settings.update_repo:
            self.settings.update_repo = new_repo
            self._latest_release_info = {}
            self._app_check_failed = False
            self._set_app_upd_banner("")
            self._sync_app_update_actions()
        save_settings(self.settings)
        self.settings_updated.emit()

    def _on_cookies_mode_changed(self, *_args) -> None:
        if not self._loading:
            self._select_cookies(str(self.yt_cookies_combo.currentData() or "none"))

    def _select_cookies(self, mode: str) -> None:
        changed = choose_cookie_source(self, self.settings, mode)
        with QSignalBlocker(self.yt_cookies_combo):
            self.yt_cookies_combo.setCurrentIndex(self.yt_cookies_combo.findData(self.settings.yt_cookies_browser))
        self.yt_cookies_file_edit.setText(self.settings.yt_cookies_file)
        self.yt_cookies_file_wrap.setVisible(self.settings.yt_cookies_browser == "file")
        if changed:
            self.settings_updated.emit()

    def _choose_cookies_file(self) -> None:
        self._select_cookies("file")

    def _clear_cookies_file(self) -> None:
        self.settings.yt_cookies_file = ""
        self._select_cookies("none")

    # ---------- Folder Pickers ----------
    def _choose_workspace_root(self) -> None:
        start = self.settings.get_workspace_root()
        chosen = QFileDialog.getExistingDirectory(self, f"Выберите общую рабочую папку {APP_NAME}", start)
        if chosen:
            prev_shots = self.settings.get_shots_dir()
            self.settings.apply_workspace_root(chosen, reset_overrides=False)
            save_settings(self.settings)
            self._sync_storage_path_displays()
            self.settings_updated.emit()
            self.storage_paths_changed.emit()
            if self.settings.get_shots_dir() != prev_shots:
                self.screenshots_dir_changed.emit()

    def _open_storage_folder(self, category: str) -> None:
        if category == "workspace":
            self.settings.ensure_workspace_folders()
        target = self.settings.get_category_dir(category)
        if not ensure_and_open_dir(target):
            show_toast("Папка недоступна", target, kind="warning")

    def _reset_all_to_workspace(self) -> None:
        prev_shots = self.settings.get_shots_dir()
        self.settings.apply_workspace_root(self.settings.workspace_root, reset_overrides=True)
        save_settings(self.settings)
        self._load_from_settings()
        self.settings_updated.emit()
        self.storage_paths_changed.emit()
        if self.settings.get_shots_dir() != prev_shots:
            self.screenshots_dir_changed.emit()
        show_toast("Все инструменты переведены в общую папку", self.settings.workspace_root, kind="info")

    def _choose_shot_dir(self) -> None:
        start = self.settings.get_shots_dir()
        chosen = QFileDialog.getExistingDirectory(self, "Выберите папку для хранения скриншотов", start)
        if chosen:
            self.settings.shot_use_custom_dir = True
            self.settings.shot_output_dir = os.path.normpath(chosen)
            save_settings(self.settings)
            self._load_from_settings()
            self.settings_updated.emit()
            self.storage_paths_changed.emit()
            self.screenshots_dir_changed.emit()

    def _choose_rec_dir(self) -> None:
        start = self.settings.get_recordings_dir()
        chosen = QFileDialog.getExistingDirectory(self, "Выберите папку для записей экрана", start)
        if chosen:
            self.settings.rec_use_custom_dir = True
            self.settings.rec_output_dir = os.path.normpath(chosen)
            save_settings(self.settings)
            self._load_from_settings()
            self.settings_updated.emit()
            self.storage_paths_changed.emit()

    def _choose_video_dir(self) -> None:
        start = self.settings.get_video_out_dir()
        chosen = QFileDialog.getExistingDirectory(self, "Выберите папку для обработанных видео", start)
        if chosen:
            self.settings.video_output_mode = "custom"
            self.settings.video_custom_dir = os.path.normpath(chosen)
            save_settings(self.settings)
            self._load_from_settings()
            self.settings_updated.emit()
            self.storage_paths_changed.emit()

    def _choose_img_dir(self) -> None:
        start = self.settings.get_images_dir()
        chosen = QFileDialog.getExistingDirectory(self, "Выберите папку для конвертированных изображений", start)
        if chosen:
            self.settings.img_output_mode = "custom"
            self.settings.img_custom_dir = os.path.normpath(chosen)
            save_settings(self.settings)
            self._load_from_settings()
            self.settings_updated.emit()
            self.storage_paths_changed.emit()

    def _choose_yt_dir(self) -> None:
        start = self.settings.get_youtube_dir()
        chosen = QFileDialog.getExistingDirectory(self, "Выберите папку для загрузок с YouTube", start)
        if chosen:
            self.settings.yt_use_custom_dir = True
            self.settings.yt_output_dir = os.path.normpath(chosen)
            save_settings(self.settings)
            self._load_from_settings()
            self.settings_updated.emit()
            self.storage_paths_changed.emit()

    def _choose_mp3_dir(self) -> None:
        start = self.settings.get_mp3_dir()
        chosen = QFileDialog.getExistingDirectory(self, "Выберите папку для сохранения MP3", start)
        if chosen:
            self.settings.mp3_output_mode = "custom"
            self.settings.mp3_use_source_dir = False
            self.settings.mp3_custom_dir = os.path.normpath(chosen)
            save_settings(self.settings)
            self._load_from_settings()
            self.settings_updated.emit()
            self.storage_paths_changed.emit()

    def _choose_trim_dir(self) -> None:
        start = self.settings.get_trim_dir()
        chosen = QFileDialog.getExistingDirectory(self, "Выберите папку для фрагментов аудио", start)
        if chosen:
            self.settings.trim_output_mode = "custom"
            self.settings.trim_use_source_dir = False
            self.settings.trim_custom_dir = os.path.normpath(chosen)
            save_settings(self.settings)
            self._load_from_settings()
            self.settings_updated.emit()
            self.storage_paths_changed.emit()

    # ---------- Hotkeys Status ----------
    def set_hotkey_status(
        self,
        area_ok: bool,
        area_text: str,
        full_ok: bool,
        full_text: str,
        pick_ok: bool = True,
        pick_text: str = "",
        rec_ok: bool = True,
        rec_text: str = "",
    ) -> None:
        for lbl, ok, txt in (
            (self.area_hk_status, area_ok, area_text),
            (self.full_hk_status, full_ok, full_text),
            (self.pick_hk_status, pick_ok, pick_text),
            (self.rec_hk_status, rec_ok, rec_text),
        ):
            lbl.setText(f"✓ {txt}" if ok else f"⚠ {txt}")
            lbl.setObjectName("TagOk" if ok else "MutedLabel")
            lbl.style().unpolish(lbl)
            lbl.style().polish(lbl)

    # ---------- yt-dlp Version & Updater ----------
    def yt_dlp_version(self) -> str:
        return self._yt_dlp_version

    def _check_yt_dlp_version_async(self) -> None:
        self._version_worker = _VersionCheckWorker(self)
        self._version_worker.version_ready.connect(self._on_version_checked)
        self._version_worker.start()

    def _on_version_checked(self, version: str) -> None:
        self._yt_dlp_version = version
        if version:
            self.yt_dlp_ver_label.setText(f"Установлена версия: {version}")
        else:
            self.yt_dlp_ver_label.setText("yt-dlp.exe не найден в папке bin/")
        self.yt_dlp_version_changed.emit(version)

    def _set_yt_banner(self, text: str, kind: str = "normal") -> None:
        set_banner(self.yt_update_banner, text, kind)
        self.yt_update_banner.setVisible(bool(text))

    def _start_yt_dlp_update(self) -> None:
        if self.is_busy():
            return
        self._save_general_settings()
        self.update_ytdlp_btn.setEnabled(False)
        self.update_ytdlp_btn.setText("Обновление…")
        self._set_yt_banner("Проверяем и устанавливаем обновление yt-dlp...", "normal")

        self._update_worker = YtDlpUpdateWorker(proxy=self.settings.yt_proxy, parent=self)
        self._update_worker.finished_update.connect(self._on_yt_dlp_updated)
        self._update_worker.finished.connect(self._on_update_thread_done)
        self._update_worker.start()

    def _on_yt_dlp_updated(self, success: bool, message: str, new_version: str) -> None:
        if new_version:
            self._yt_dlp_version = new_version
            self.yt_dlp_ver_label.setText(f"Установлена версия: {new_version}")
            self.yt_dlp_version_changed.emit(new_version)
        self._set_yt_banner(message, "success" if success else "error")
        show_toast(
            "yt-dlp обновлён" if success else "Ошибка обновления yt-dlp",
            message,
            kind="success" if success else "error",
        )

    def _on_update_thread_done(self) -> None:
        self._update_worker = None
        self.update_ytdlp_btn.setEnabled(True)
        self.update_ytdlp_btn.setText("Обновить yt-dlp")

    def is_busy(self) -> bool:
        return (
            (self._update_worker is not None and self._update_worker.isRunning())
            or (self._app_update_dl_worker is not None and self._app_update_dl_worker.isRunning())
        )

    def wait_for_stop(self) -> None:
        if self._update_worker is not None and self._update_worker.isRunning():
            self._update_worker.wait(5000)
        if self._version_worker is not None and self._version_worker.isRunning():
            self._version_worker.wait(2000)
        if self._app_update_check_worker is not None and self._app_update_check_worker.isRunning():
            self._app_update_check_worker.wait(2000)
        if self._app_update_dl_worker is not None and self._app_update_dl_worker.isRunning():
            self._app_update_dl_worker.cancel()
            self._app_update_dl_worker.wait(3000)

    # ---------- PrismTools GitHub Releases Auto-Updater ----------
    def _set_app_upd_banner(self, text: str, kind: str = "normal") -> None:
        set_banner(self.app_upd_banner, text, kind)
        self.app_upd_banner.setVisible(bool(text))

    def _sync_app_update_actions(self) -> None:
        info = self._latest_release_info
        checking = self._app_update_check_worker is not None
        downloading = self._app_update_dl_worker is not None
        available = bool(info.get("has_update"))
        has_asset = bool(info.get("asset_url"))
        has_page = bool(info.get("html_url") or normalize_github_repo(self.upd_repo_edit.text()))
        version = str(info.get("latest_version") or "") if available and (has_asset or has_page) else ""
        self.check_app_upd_btn.setEnabled(not checking and not downloading)
        self.install_app_upd_btn.setVisible(available and has_asset)
        self.install_app_upd_btn.setEnabled(not checking and not downloading)
        self.open_release_btn.setVisible(has_page)
        self.upd_repo_edit.setEnabled(not downloading)
        self.app_upd_progress.setVisible(downloading)
        status = "Сбой проверки" if self._app_check_failed else ("Обновлений нет" if info else "")
        self.app_update_changed.emit(version, has_asset, checking,
                                     self.app_upd_progress.value() if downloading else -1, status)

    def sidebar_update_action(self) -> None:
        if self._latest_release_info.get("has_update"):
            self.start_app_update()
        else:
            self.check_app_updates()

    def check_app_updates(self, silent: bool = False, on_available=None) -> None:
        if self._app_update_check_worker is not None or self._app_update_dl_worker is not None:
            return
        self.app_check_attempted = True
        repo = normalize_github_repo(self.upd_repo_edit.text() or self.settings.update_repo)
        if not repo:
            self._app_check_failed = True
            self._latest_release_info = {}
            self._sync_app_update_actions()
            if not silent:
                show_toast("Ошибка проверки обновлений", "Укажите репозиторий GitHub в настройках обновлений.", kind="warning")
                self._set_app_upd_banner(
                    "Сначала укажите репозиторий GitHub (например: whitewolf/PrismTools).",
                    "warning",
                )
            return

        if not silent:
            self.check_app_upd_btn.setText("Проверка…")
            self._set_app_upd_banner(f"Проверяем релизы в {repo}…", "normal")

        self._app_check_failed = False
        w = UpdateCheckWorker(repo=repo, proxy=self.settings.yt_proxy, parent=self, automatic=silent)
        w.check_finished.connect(
            lambda ok, info, err, s=silent, cb=on_available: self._on_app_update_checked(ok, info, err, s, cb)
        )
        w.finished.connect(self._on_app_update_check_done)
        self._app_update_check_worker = w
        self._sync_app_update_actions()
        w.start()

    def _on_app_update_checked(
        self,
        ok: bool,
        info: dict,
        err: str,
        silent: bool,
        on_available=None,
    ) -> None:
        worker = self._app_update_check_worker
        if worker is not None and worker.repo != normalize_github_repo(self.upd_repo_edit.text() or self.settings.update_repo):
            return  # Ignore a response from a previously configured repository.
        self._app_check_failed = not ok
        if not ok:
            self._latest_release_info = {}
            self._sync_app_update_actions()
            if not silent:
                self._set_app_upd_banner(err, "error")
                show_toast("Ошибка проверки обновлений", err, kind="error")
            return

        self._latest_release_info = info
        latest_ver = info.get("latest_version", "")
        has_upd = bool(info.get("has_update"))
        self._sync_app_update_actions()

        if has_upd:
            self.install_app_upd_btn.setText(f"Скачать и установить v{latest_ver}")
            summary = f"Доступна новая версия {APP_NAME} v{latest_ver} (установлена v{APP_VERSION})."
            self._set_app_upd_banner(summary, "success")
            if on_available is not None:
                on_available(latest_ver)
            elif not silent:
                show_toast(
                    f"Доступно обновление v{latest_ver}",
                    "Подробности доступны в настройках.",
                    kind="info",
                )
        else:
            self._set_app_upd_banner("")
            if not silent:
                msg = f"Установлена актуальная версия {APP_NAME} v{APP_VERSION}."
                self._set_app_upd_banner(msg, "success")
                show_toast("Обновлений нет", msg, kind="success", duration_ms=2600)

    def _on_app_update_check_done(self) -> None:
        self._app_update_check_worker = None
        self._sync_app_update_actions()
        self.check_app_upd_btn.setText("Проверить обновления")

    def start_app_update(self) -> None:
        if (self._app_update_dl_worker is not None or self._app_update_check_worker is not None
                or not self._latest_release_info.get("has_update")):
            return
        asset_url = str(self._latest_release_info.get("asset_url") or "")
        asset_name = str(self._latest_release_info.get("asset_name") or "")
        if not asset_url:
            self._open_latest_release_page()
            return

        self.app_upd_progress.setValue(0)
        self._set_app_upd_banner(f"Скачиваем {asset_name}…", "normal")

        w = UpdateDownloadWorker(asset_url=asset_url, asset_name=asset_name, proxy=self.settings.yt_proxy, parent=self)
        w.progress_changed.connect(self._on_app_update_dl_progress)
        w.download_finished.connect(self._on_app_update_downloaded)
        w.finished.connect(self._on_app_update_dl_done)
        self._app_update_dl_worker = w
        self._sync_app_update_actions()
        w.start()

    def _on_app_update_dl_progress(self, pct: int, status: str) -> None:
        if pct != self.app_upd_progress.value():
            self.app_upd_progress.setValue(pct)
            self._sync_app_update_actions()
        self._set_app_upd_banner(status, "normal")

    def _on_app_update_downloaded(self, ok: bool, local_path: str, err: str) -> None:
        if not ok or not local_path:
            self._set_app_upd_banner(err or "Не удалось скачать обновление.", "error")
            show_toast("Ошибка загрузки обновления", err or "Повторите позже.", kind="error")
            return
        self.app_upd_progress.setValue(100)
        self._set_app_upd_banner("Обновление скачано — запускаем установщик…", "success")
        if launch_downloaded_installer(local_path):
            self.quit_for_update_requested.emit()
        else:
            self._set_app_upd_banner(f"Файл скачан: {local_path}", "warning")
            show_toast("Не удалось запустить установщик", local_path, kind="warning")

    def _on_app_update_dl_done(self) -> None:
        self._app_update_dl_worker = None
        self._sync_app_update_actions()

    def _open_latest_release_page(self) -> None:
        repo = normalize_github_repo(self.upd_repo_edit.text() or self.settings.update_repo)
        url = self._latest_release_info.get("html_url") or release_page(repo)
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def _populate_microphones(self, select_id: Optional[str] = None) -> None:
        target = select_id if select_id is not None else self.settings.rec_mic_device
        was_loading = self._loading
        self._loading = True
        try:
            self.rec_mic_combo.clear()
            for dev_id, label in list_microphones():
                self.rec_mic_combo.addItem(label, dev_id)
            idx = self.rec_mic_combo.findData(target)
            if idx < 0:
                idx = 0
            if self.rec_mic_combo.count() > 0:
                self.rec_mic_combo.setCurrentIndex(idx)
        finally:
            self._loading = was_loading

    def apply_theme(self, theme_name: str, accent_name: str) -> None:
        self.retry_hk_btn.setIcon(get_icon("refresh", 20, theme_name, accent_name))
        self.refresh_mics_btn.setIcon(get_icon("refresh", 20, theme_name, accent_name))
        self.tray_on_close_switch.update()
        self.shot_auto_save_switch.update()
        self.shot_hide_window_switch.update()
        self.rec_cursor.update()
        self.rec_sys_audio_switch.update()
        self.rec_mic_switch.update()
        self.upd_auto_switch.update()
