"""Dedicated Settings page centralizing Appearance, Screenshots storage/hotkeys, YouTube, and Audio rules."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .config import (
    ACCENT_OPTIONS,
    BITRATE_OPTIONS,
    BROWSER_COOKIES_OPTIONS,
    SHOT_FORMAT_OPTIONS,
    SHOT_NAMING_OPTIONS,
    AppSettings,
    open_in_explorer,
    safe_is_dir,
    save_settings,
)
from .hotkeys import AREA_HOTKEY_PRESETS, FULL_HOTKEY_PRESETS
from .screenshot_capture import format_screenshot_filename
from .styles import SegmentedControl, ToggleSwitch, make_card, make_divider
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
    """Clean horizontal setting row: title + muted subtitle on the left, control on the right."""
    row = QWidget()
    row.setStyleSheet("background: transparent;")
    lay = QHBoxLayout(row)
    lay.setContentsMargins(0, 2, 0, 2)
    lay.setSpacing(14)

    text_v = QVBoxLayout()
    text_v.setContentsMargins(0, 0, 0, 0)
    text_v.setSpacing(2)

    lbl = QLabel(title)
    lbl.setObjectName("SectionTitle")
    text_v.addWidget(lbl)

    if subtitle:
        sub = QLabel(subtitle)
        sub.setObjectName("MutedLabel")
        sub.setWordWrap(True)
        text_v.addWidget(sub)

    lay.addLayout(text_v, stretch=1)
    lay.addWidget(control, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return row


class SettingsPage(QWidget):
    """Unified Settings page separating configuration from tool workspaces."""

    theme_changed = Signal(str, str)  # theme_name, accent_name
    hotkeys_changed = Signal()
    settings_updated = Signal()
    screenshots_dir_changed = Signal()
    yt_dlp_version_changed = Signal(str)

    def __init__(self, settings: AppSettings, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self._loading = False
        self._version_worker: Optional[_VersionCheckWorker] = None
        self._update_worker: Optional[YtDlpUpdateWorker] = None
        self._yt_dlp_version: str = ""

        self._section_cards: dict[str, QFrame] = {}

        self._build_ui()
        self._load_from_settings()
        self._check_yt_dlp_version_async()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(18, 16, 18, 18)
        root.setSpacing(14)
        self.scroll.setWidget(content)
        outer.addWidget(self.scroll)

        # Top category filter bar
        filter_row = QHBoxLayout()
        filter_row.setSpacing(10)
        self.category_filter = SegmentedControl(
            [
                ("all", "Все настройки"),
                ("appearance", "Оформление"),
                ("shots", "Скриншоты"),
                ("yt", "YouTube"),
                ("audio", "Аудио и MP3"),
            ]
        )
        self.category_filter.changed.connect(self._on_category_changed)
        filter_row.addWidget(self.category_filter)
        filter_row.addStretch()
        root.addLayout(filter_row)

        # ------------------------------------------------------------------
        # Section 1: Appearance & Tray Behavior
        # ------------------------------------------------------------------
        app_card = make_card()
        ac = QVBoxLayout(app_card)
        ac.setContentsMargins(16, 14, 16, 14)
        ac.setSpacing(12)

        ac_title = QLabel("Оформление и окно")
        ac_title.setObjectName("DropTitle")
        ac.addWidget(ac_title)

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

        accent_short = [
            ("mint", "Mint"),
            ("cyan", "Cyan"),
            ("blue", "Blue"),
            ("indigo", "Indigo"),
        ]
        self.accent_segmented = SegmentedControl(accent_short)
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
        # Section 2: Screenshots (Storage Rules, Naming, Behavior & Hotkeys)
        # ------------------------------------------------------------------
        shots_card = make_card()
        sc = QVBoxLayout(shots_card)
        sc.setContentsMargins(16, 14, 16, 14)
        sc.setSpacing(12)

        sc_title = QLabel("Скриншоты: хранение, поведение и клавиши")
        sc_title.setObjectName("DropTitle")
        sc.addWidget(sc_title)

        # Storage directory block
        dir_head = QLabel("Папка хранения скриншотов")
        dir_head.setObjectName("SectionTitle")
        sc.addWidget(dir_head)

        dir_sub = QLabel(
            "Сюда сохраняются скриншоты по кнопке «Сохранить» или автоматически, "
            "а библиотека скриншотов автоматически подтягивает файлы из этой директории."
        )
        dir_sub.setObjectName("MutedLabel")
        dir_sub.setWordWrap(True)
        sc.addWidget(dir_sub)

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
        self.shot_open_btn.clicked.connect(self._open_shot_dir)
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
                "Если выключено (рекомендуется) — файл не засоряет диск, пока вы не нажмёте «Сохранить».",
                self.shot_auto_save_switch,
            )
        )

        self.shot_hide_window_switch = ToggleSwitch()
        self.shot_hide_window_switch.toggled.connect(self._save_general_settings)
        sc.addWidget(
            _make_setting_row(
                "Скрывать окно WhiteKit при съёмке кнопкой",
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

        self.retry_hk_btn = QPushButton("↻  Перепроверить")
        self.retry_hk_btn.setObjectName("SmallButton")
        self.retry_hk_btn.setToolTip("Повторно зарегистрировать горячие клавиши (например, после закрытия другой программы)")
        self.retry_hk_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.retry_hk_btn.clicked.connect(self.hotkeys_changed.emit)
        hk_head_row.addWidget(self.retry_hk_btn)
        sc.addLayout(hk_head_row)

        area_wrap = QWidget()
        area_wrap.setStyleSheet("background: transparent;")
        aw_l = QHBoxLayout(area_wrap)
        aw_l.setContentsMargins(0, 0, 0, 0)
        aw_l.setSpacing(8)
        self.area_hk_status = QLabel("")
        self.area_hk_status.setObjectName("MutedLabel")
        aw_l.addWidget(self.area_hk_status)
        self.area_hk_combo = QComboBox()
        self.area_hk_combo.setMinimumWidth(185)
        for key, label, _m, _v in AREA_HOTKEY_PRESETS:
            self.area_hk_combo.addItem(label, key)
        self.area_hk_combo.currentIndexChanged.connect(self._on_hotkey_changed)
        aw_l.addWidget(self.area_hk_combo)
        sc.addWidget(
            _make_setting_row(
                "Скриншот выделенной области",
                "Запускает мгновенное выделение на любом мониторе.",
                area_wrap,
            )
        )

        full_wrap = QWidget()
        full_wrap.setStyleSheet("background: transparent;")
        fw_l = QHBoxLayout(full_wrap)
        fw_l.setContentsMargins(0, 0, 0, 0)
        fw_l.setSpacing(8)
        self.full_hk_status = QLabel("")
        self.full_hk_status.setObjectName("MutedLabel")
        fw_l.addWidget(self.full_hk_status)
        self.full_hk_combo = QComboBox()
        self.full_hk_combo.setMinimumWidth(185)
        for key, label, _m, _v in FULL_HOTKEY_PRESETS:
            self.full_hk_combo.addItem(label, key)
        self.full_hk_combo.currentIndexChanged.connect(self._on_hotkey_changed)
        fw_l.addWidget(self.full_hk_combo)
        sc.addWidget(
            _make_setting_row(
                "Скриншот всего экрана",
                "Моментально снимает активный монитор под курсором.",
                full_wrap,
            )
        )

        root.addWidget(shots_card)
        self._section_cards["shots"] = shots_card

        # ------------------------------------------------------------------
        # Section 3: YouTube Downloader
        # ------------------------------------------------------------------
        yt_card = make_card()
        yc = QVBoxLayout(yt_card)
        yc.setContentsMargins(16, 14, 16, 14)
        yc.setSpacing(12)

        yc_title = QLabel("YouTube: папка, прокси, cookies и yt-dlp")
        yc_title.setObjectName("DropTitle")
        yc.addWidget(yc_title)

        yt_dir_lbl = QLabel("Папка сохранения загрузок с YouTube")
        yt_dir_lbl.setObjectName("SectionTitle")
        yc.addWidget(yt_dir_lbl)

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
        self.yt_open_btn.clicked.connect(self._open_yt_dir)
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

        self.yt_cookies_combo = QComboBox()
        self.yt_cookies_combo.setMinimumWidth(190)
        for code, title in BROWSER_COOKIES_OPTIONS:
            self.yt_cookies_combo.addItem(title, code)
        self.yt_cookies_combo.currentIndexChanged.connect(self._save_general_settings)
        yc.addWidget(
            _make_setting_row(
                "Cookies из браузера",
                "Помогает при возрастных ограничениях или проверке входа (Chrome/Edge иногда нужно закрыть на время загрузки).",
                self.yt_cookies_combo,
            )
        )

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

        auc_title = QLabel("Видео → MP3 и Нарезка аудио")
        auc_title.setObjectName("DropTitle")
        auc.addWidget(auc_title)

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

        # Video -> MP3 output directory rule
        self.mp3_folder_mode = SegmentedControl(
            [("source", "Папка исходного файла"), ("custom", "Своя папка")]
        )
        self.mp3_folder_mode.changed.connect(self._on_audio_folder_changed)
        auc.addWidget(
            _make_setting_row(
                "Сохранение «Видео → MP3»",
                "По умолчанию готовый MP3 кладётся рядом с исходным видео.",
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
        mp3_browse = QPushButton("Обзор...")
        mp3_browse.setCursor(Qt.CursorShape.PointingHandCursor)
        mp3_browse.clicked.connect(self._choose_mp3_dir)
        md_row.addWidget(mp3_browse)
        auc.addWidget(self.mp3_dir_wrap)

        auc.addWidget(make_divider())

        # Trim output directory rule
        self.trim_folder_mode = SegmentedControl(
            [("source", "Папка исходного файла"), ("custom", "Своя папка")]
        )
        self.trim_folder_mode.changed.connect(self._on_audio_folder_changed)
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
        trim_browse = QPushButton("Обзор...")
        trim_browse.setCursor(Qt.CursorShape.PointingHandCursor)
        trim_browse.clicked.connect(self._choose_trim_dir)
        td_row.addWidget(trim_browse)
        auc.addWidget(self.trim_dir_wrap)

        root.addWidget(audio_card)
        self._section_cards["audio"] = audio_card
        root.addStretch(1)

    # ---------- Load / Sync ----------
    def _load_from_settings(self) -> None:
        self._loading = True
        try:
            self.theme_segmented.set_value(self.settings.ui_theme, emit=False)
            self.accent_segmented.set_value(self.settings.ui_accent, emit=False)
            self.tray_on_close_switch.setChecked(self.settings.shot_tray_on_close)

            # Screenshots
            self.shot_dir_edit.setText(self.settings.shot_output_dir)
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

            # YouTube
            self.yt_dir_edit.setText(self.settings.yt_output_dir)
            self.yt_proxy_edit.setText(self.settings.yt_proxy)
            c_idx = self.yt_cookies_combo.findData(self.settings.yt_cookies_browser)
            if c_idx >= 0:
                self.yt_cookies_combo.setCurrentIndex(c_idx)

            # Audio / MP3
            br_idx = self.mp3_bitrate_combo.findData(self.settings.mp3_bitrate)
            if br_idx >= 0:
                self.mp3_bitrate_combo.setCurrentIndex(br_idx)
            self.mp3_folder_mode.set_value(
                "source" if self.settings.mp3_use_source_dir else "custom", emit=False
            )
            self.mp3_dir_edit.setText(self.settings.mp3_custom_dir)
            self.trim_folder_mode.set_value(
                "source" if self.settings.trim_use_source_dir else "custom", emit=False
            )
            self.trim_dir_edit.setText(self.settings.trim_custom_dir)
        finally:
            self._loading = False

        self._refresh_shot_name_preview()
        self._sync_audio_dir_visibility()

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
        if key not in ("all", "appearance", "shots", "yt", "audio"):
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

    def _sync_audio_dir_visibility(self) -> None:
        self.mp3_dir_wrap.setVisible(self.mp3_folder_mode.value() == "custom")
        self.trim_dir_wrap.setVisible(self.trim_folder_mode.value() == "custom")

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

    def _on_audio_folder_changed(self, _val: str) -> None:
        self._sync_audio_dir_visibility()
        self._save_general_settings()

    def _save_general_settings(self, *_args) -> None:
        if self._loading:
            return
        self.settings.shot_tray_on_close = self.tray_on_close_switch.isChecked()
        self.settings.shot_output_dir = self.shot_dir_edit.text().strip()
        self.settings.shot_format = str(self.shot_format_combo.currentData() or "png")
        self.settings.shot_naming = str(self.shot_naming_combo.currentData() or "screenshot_ymd")
        self.settings.shot_after_capture = self.after_segmented.value()
        self.settings.shot_auto_save = self.shot_auto_save_switch.isChecked()
        self.settings.shot_hide_window = self.shot_hide_window_switch.isChecked()
        self.settings.shot_delay_sec = int(self.shot_delay_combo.currentData() or 0)

        self.settings.yt_output_dir = self.yt_dir_edit.text().strip()
        self.settings.yt_proxy = self.yt_proxy_edit.text().strip()
        self.settings.yt_cookies_browser = str(self.yt_cookies_combo.currentData() or "none")

        self.settings.mp3_use_source_dir = self.mp3_folder_mode.value() == "source"
        self.settings.mp3_custom_dir = self.mp3_dir_edit.text().strip()
        self.settings.trim_use_source_dir = self.trim_folder_mode.value() == "source"
        self.settings.trim_custom_dir = self.trim_dir_edit.text().strip()
        save_settings(self.settings)
        self.settings_updated.emit()

    # ---------- Folder Pickers ----------
    def _choose_shot_dir(self) -> None:
        start = self.shot_dir_edit.text().strip() or self.settings.shot_output_dir
        chosen = QFileDialog.getExistingDirectory(self, "Выберите папку для хранения скриншотов", start)
        if chosen:
            self.shot_dir_edit.setText(chosen)
            self._save_general_settings()
            self.screenshots_dir_changed.emit()

    def _open_shot_dir(self) -> None:
        folder = Path(self.shot_dir_edit.text().strip())
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        if safe_is_dir(folder):
            open_in_explorer(folder)

    def _choose_yt_dir(self) -> None:
        start = self.yt_dir_edit.text().strip() or self.settings.yt_output_dir
        chosen = QFileDialog.getExistingDirectory(self, "Выберите папку для загрузок с YouTube", start)
        if chosen:
            self.yt_dir_edit.setText(chosen)
            self._save_general_settings()

    def _open_yt_dir(self) -> None:
        folder = self.yt_dir_edit.text().strip()
        if safe_is_dir(folder):
            open_in_explorer(folder)

    def _choose_mp3_dir(self) -> None:
        start = self.mp3_dir_edit.text().strip() or self.settings.mp3_custom_dir
        chosen = QFileDialog.getExistingDirectory(self, "Выберите папку для сохранения MP3", start)
        if chosen:
            self.mp3_dir_edit.setText(chosen)
            self._save_general_settings()

    def _choose_trim_dir(self) -> None:
        start = self.trim_dir_edit.text().strip() or self.settings.trim_custom_dir
        chosen = QFileDialog.getExistingDirectory(self, "Выберите папку для фрагментов аудио", start)
        if chosen:
            self.trim_dir_edit.setText(chosen)
            self._save_general_settings()

    # ---------- Hotkeys Status ----------
    def set_hotkey_status(self, area_ok: bool, area_text: str, full_ok: bool, full_text: str) -> None:
        self.area_hk_status.setText(f"✓ {area_text}" if area_ok else f"⚠ {area_text}")
        self.area_hk_status.setObjectName("TagOk" if area_ok else "MutedLabel")
        self.area_hk_status.style().unpolish(self.area_hk_status)
        self.area_hk_status.style().polish(self.area_hk_status)

        self.full_hk_status.setText(f"✓ {full_text}" if full_ok else f"⚠ {full_text}")
        self.full_hk_status.setObjectName("TagOk" if full_ok else "MutedLabel")
        self.full_hk_status.style().unpolish(self.full_hk_status)
        self.full_hk_status.style().polish(self.full_hk_status)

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
        names = {
            "normal": "BannerNormal",
            "success": "BannerSuccess",
            "error": "BannerError",
            "warning": "BannerWarning",
        }
        self.yt_update_banner.setText(text)
        self.yt_update_banner.setObjectName(names.get(kind, "BannerNormal"))
        self.yt_update_banner.style().unpolish(self.yt_update_banner)
        self.yt_update_banner.style().polish(self.yt_update_banner)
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

    def _on_update_thread_done(self) -> None:
        self._update_worker = None
        self.update_ytdlp_btn.setEnabled(True)
        self.update_ytdlp_btn.setText("Обновить yt-dlp")

    def is_busy(self) -> bool:
        return self._update_worker is not None and self._update_worker.isRunning()

    def wait_for_stop(self) -> None:
        if self._update_worker is not None and self._update_worker.isRunning():
            self._update_worker.wait(5000)
        if self._version_worker is not None and self._version_worker.isRunning():
            self._version_worker.wait(2000)

    def apply_theme(self, _theme_name: str, _accent_name: str) -> None:
        # Repaint custom ToggleSwitches
        self.tray_on_close_switch.update()
        self.shot_auto_save_switch.update()
        self.shot_hide_window_switch.update()
