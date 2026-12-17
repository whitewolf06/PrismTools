"""Tab 2: Download video (MP4) or audio (MP3) from YouTube via yt-dlp."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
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
    BITRATE_OPTIONS,
    BROWSER_COOKIES_OPTIONS,
    QUALITY_OPTIONS,
    AppSettings,
    open_in_explorer,
    safe_is_dir,
    safe_is_file,
    save_settings,
)
from .styles import CollapsibleSection, SegmentedControl, TechnicalLogSection, make_card
from .workers import YouTubeDownloadWorker, YtDlpUpdateWorker, get_yt_dlp_version


class _VersionCheckWorker(QThread):
    version_ready = Signal(str)

    def run(self) -> None:
        self.version_ready.emit(get_yt_dlp_version())


class YouTubeTab(QWidget):
    """Tab widget for downloading videos and MP3 audio from YouTube."""

    send_to_trim_requested = Signal(str)

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self._download_worker: Optional[YouTubeDownloadWorker] = None
        self._update_worker: Optional[YtDlpUpdateWorker] = None
        self._version_worker: Optional[_VersionCheckWorker] = None
        self._last_downloaded_file: str = ""
        self._loading = False

        self._build_ui()
        self._load_from_settings()
        self._update_controls_state()
        self._check_yt_dlp_version_async()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(14, 14, 14, 12)
        root.setSpacing(10)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        # 1. URL input card
        url_card = make_card()
        uc_layout = QVBoxLayout(url_card)
        uc_layout.setContentsMargins(14, 12, 14, 12)
        uc_layout.setSpacing(8)

        url_label = QLabel("Ссылка на видео YouTube")
        url_label.setObjectName("SectionTitle")
        uc_layout.addWidget(url_label)

        url_row = QHBoxLayout()
        url_row.setSpacing(8)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("https://www.youtube.com/watch?v=... или https://youtu.be/...")
        self.url_edit.setClearButtonEnabled(True)
        self.url_edit.textChanged.connect(self._update_controls_state)
        self.url_edit.returnPressed.connect(self._start_download)
        url_row.addWidget(self.url_edit, stretch=1)

        self.paste_btn = QPushButton("Вставить")
        self.paste_btn.setObjectName("SoftButton")
        self.paste_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.paste_btn.clicked.connect(self._paste_from_clipboard)
        url_row.addWidget(self.paste_btn)
        uc_layout.addLayout(url_row)

        root.addWidget(url_card)

        # 2. Format, Quality & Output directory card
        opts_card = make_card()
        oc_layout = QVBoxLayout(opts_card)
        oc_layout.setContentsMargins(14, 12, 14, 12)
        oc_layout.setSpacing(10)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(12)
        mode_label = QLabel("Режим:")
        mode_label.setObjectName("SectionTitle")
        mode_row.addWidget(mode_label)

        self.mode_segmented = SegmentedControl(
            [("video", "Видео (MP4)"), ("audio", "Только аудио (MP3)")]
        )
        self.mode_segmented.changed.connect(self._on_mode_changed)
        mode_row.addWidget(self.mode_segmented)
        mode_row.addStretch()
        oc_layout.addLayout(mode_row)

        # Quality / Bitrate selector row
        param_row = QHBoxLayout()
        param_row.setSpacing(10)

        self.quality_label = QLabel("Качество видео:")
        self.quality_label.setObjectName("SectionTitle")
        param_row.addWidget(self.quality_label)

        self.quality_combo = QComboBox()
        self.quality_combo.setMinimumWidth(190)
        for q in QUALITY_OPTIONS:
            self.quality_combo.addItem(q, q)
        self.quality_combo.currentIndexChanged.connect(self._save_current_settings)
        param_row.addWidget(self.quality_combo)

        self.bitrate_label = QLabel("Битрейт MP3:")
        self.bitrate_label.setObjectName("SectionTitle")
        param_row.addWidget(self.bitrate_label)

        self.bitrate_combo = QComboBox()
        self.bitrate_combo.setMinimumWidth(190)
        for br in BITRATE_OPTIONS:
            suffix = " (по умолчанию)" if br == 192 else ""
            self.bitrate_combo.addItem(f"{br} кбит/с{suffix}", br)
        self.bitrate_combo.currentIndexChanged.connect(self._save_current_settings)
        param_row.addWidget(self.bitrate_combo)

        param_row.addStretch()
        oc_layout.addLayout(param_row)

        # Output folder row
        folder_label = QLabel("Папка сохранения:")
        folder_label.setObjectName("SectionTitle")
        oc_layout.addWidget(folder_label)

        dir_row = QHBoxLayout()
        dir_row.setSpacing(8)
        self.output_dir_edit = QLineEdit()
        self.output_dir_edit.setReadOnly(True)
        dir_row.addWidget(self.output_dir_edit, stretch=1)

        self.browse_dir_btn = QPushButton("Обзор...")
        self.browse_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.browse_dir_btn.clicked.connect(self._choose_output_dir)
        dir_row.addWidget(self.browse_dir_btn)
        oc_layout.addLayout(dir_row)

        root.addWidget(opts_card)

        # 3. Collapsible «Дополнительно»
        self.advanced_section = CollapsibleSection("Дополнительно", expanded=False)
        adv_form = QFormLayout()
        adv_form.setContentsMargins(0, 0, 0, 0)
        adv_form.setSpacing(8)
        adv_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.proxy_edit = QLineEdit()
        self.proxy_edit.setPlaceholderText("Например: http://127.0.0.1:10808 или socks5://127.0.0.1:1080")
        self.proxy_edit.setClearButtonEnabled(True)
        self.proxy_edit.editingFinished.connect(self._save_current_settings)
        adv_form.addRow("Прокси:", self.proxy_edit)

        cookies_container = QWidget()
        cookies_container.setStyleSheet("background-color: transparent;")
        cookies_v = QVBoxLayout(cookies_container)
        cookies_v.setContentsMargins(0, 0, 0, 0)
        cookies_v.setSpacing(3)

        self.cookies_combo = QComboBox()
        self.cookies_combo.setMinimumWidth(200)
        for code, title in BROWSER_COOKIES_OPTIONS:
            self.cookies_combo.addItem(title, code)
        self.cookies_combo.currentIndexChanged.connect(self._save_current_settings)
        cookies_v.addWidget(self.cookies_combo)

        cookies_hint = QLabel(
            "Помогает при возрастных ограничениях или запросе входа. "
            "Для Chrome/Edge браузер может потребоваться закрыть на время загрузки."
        )
        cookies_hint.setObjectName("MutedLabel")
        cookies_hint.setWordWrap(True)
        cookies_v.addWidget(cookies_hint)
        adv_form.addRow("Cookies из браузера:", cookies_container)

        self.advanced_section.content_layout.addLayout(adv_form)

        update_row = QHBoxLayout()
        update_row.setSpacing(10)
        self.yt_dlp_version_label = QLabel("Версия yt-dlp: проверка...")
        self.yt_dlp_version_label.setObjectName("MutedLabel")
        update_row.addWidget(self.yt_dlp_version_label)
        update_row.addStretch()

        self.update_ytdlp_btn = QPushButton("Обновить yt-dlp")
        self.update_ytdlp_btn.setObjectName("SmallButton")
        self.update_ytdlp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_ytdlp_btn.clicked.connect(self._start_yt_dlp_update)
        update_row.addWidget(self.update_ytdlp_btn)
        self.advanced_section.content_layout.addLayout(update_row)

        root.addWidget(self.advanced_section)

        # 4. Status & Progress card
        status_card = make_card()
        st_layout = QVBoxLayout(status_card)
        st_layout.setContentsMargins(14, 12, 14, 12)
        st_layout.setSpacing(8)

        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        self.video_title_label = QLabel("Название ролика: —")
        self.video_title_label.setObjectName("VideoTitle")
        self.video_title_label.setWordWrap(True)
        title_row.addWidget(self.video_title_label, stretch=1)

        self.percent_label = QLabel("0%")
        self.percent_label.setObjectName("PercentLabel")
        title_row.addWidget(self.percent_label)
        st_layout.addLayout(title_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        st_layout.addWidget(self.progress_bar)

        metrics_row = QHBoxLayout()
        metrics_row.setSpacing(12)
        self.stage_label = QLabel("Статус: ожидание ссылки")
        self.stage_label.setObjectName("MutedLabel")
        metrics_row.addWidget(self.stage_label)

        metrics_row.addStretch()

        self.speed_label = QLabel("Скорость: —")
        self.speed_label.setObjectName("MutedLabel")
        metrics_row.addWidget(self.speed_label)

        self.detail_label = QLabel("")
        self.detail_label.setObjectName("MutedLabel")
        metrics_row.addWidget(self.detail_label)
        st_layout.addLayout(metrics_row)

        self.banner_label = QLabel("Вставьте ссылку на ролик YouTube и нажмите «Скачать».")
        self.banner_label.setObjectName("BannerNormal")
        self.banner_label.setWordWrap(True)
        st_layout.addWidget(self.banner_label)

        root.addWidget(status_card)

        # 5. Action buttons
        actions = QHBoxLayout()
        actions.setSpacing(8)

        self.download_btn = QPushButton("Скачать")
        self.download_btn.setObjectName("PrimaryButton")
        self.download_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.download_btn.clicked.connect(self._start_download)
        actions.addWidget(self.download_btn)

        self.cancel_btn = QPushButton("Отмена")
        self.cancel_btn.setObjectName("DangerButton")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.cancel_work)
        actions.addWidget(self.cancel_btn)

        actions.addStretch()

        self.trim_result_btn = QPushButton("Нарезать…")
        self.trim_result_btn.setObjectName("SoftButton")
        self.trim_result_btn.setToolTip("Открыть скачанный файл во вкладке «Нарезка аудио»")
        self.trim_result_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.trim_result_btn.clicked.connect(self._send_result_to_trim)
        actions.addWidget(self.trim_result_btn)

        self.open_folder_btn = QPushButton("Открыть папку")
        self.open_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_folder_btn.clicked.connect(self._open_output_folder)
        actions.addWidget(self.open_folder_btn)

        root.addLayout(actions)

        # 6. Expandable technical log
        self.tech_log = TechnicalLogSection()
        root.addWidget(self.tech_log)

        root.addStretch(1)

    def _load_from_settings(self) -> None:
        self._loading = True
        try:
            self.mode_segmented.set_value(
                "audio" if self.settings.yt_mode == "audio" else "video",
                emit=False,
            )

            q_idx = self.quality_combo.findData(self.settings.yt_quality)
            if q_idx >= 0:
                self.quality_combo.setCurrentIndex(q_idx)

            b_idx = self.bitrate_combo.findData(self.settings.yt_audio_bitrate)
            if b_idx >= 0:
                self.bitrate_combo.setCurrentIndex(b_idx)

            self.output_dir_edit.setText(self.settings.yt_output_dir)
            self.proxy_edit.setText(self.settings.yt_proxy)

            c_idx = self.cookies_combo.findData(self.settings.yt_cookies_browser)
            if c_idx >= 0:
                self.cookies_combo.setCurrentIndex(c_idx)
        finally:
            self._loading = False

        self._sync_mode_visibility()

    def _save_current_settings(self) -> None:
        if self._loading:
            return
        self.settings.yt_mode = self.mode_segmented.value()
        self.settings.yt_quality = str(self.quality_combo.currentData())
        self.settings.yt_audio_bitrate = int(self.bitrate_combo.currentData())
        self.settings.yt_output_dir = self.output_dir_edit.text().strip()
        self.settings.yt_proxy = self.proxy_edit.text().strip()
        self.settings.yt_cookies_browser = str(self.cookies_combo.currentData())
        save_settings(self.settings)

    def _on_mode_changed(self, _mode: str) -> None:
        self._sync_mode_visibility()
        self._save_current_settings()

    def _sync_mode_visibility(self) -> None:
        is_video = self.mode_segmented.value() == "video"
        self.quality_label.setVisible(is_video)
        self.quality_combo.setVisible(is_video)
        self.bitrate_label.setVisible(not is_video)
        self.bitrate_combo.setVisible(not is_video)

    def apply_theme(self, _theme_name: str) -> None:
        pass

    def _set_banner(self, text: str, kind: str = "normal") -> None:
        names = {
            "normal": "BannerNormal",
            "success": "BannerSuccess",
            "error": "BannerError",
            "warning": "BannerWarning",
        }
        self.banner_label.setText(text)
        self.banner_label.setObjectName(names.get(kind, "BannerNormal"))
        self.banner_label.style().unpolish(self.banner_label)
        self.banner_label.style().polish(self.banner_label)

    def _paste_from_clipboard(self) -> None:
        text = QApplication.clipboard().text().strip()
        if text:
            self.url_edit.setText(text)
            self.url_edit.setFocus()

    def _choose_output_dir(self) -> None:
        if self.is_busy():
            return
        start_dir = self.output_dir_edit.text().strip() or self.settings.yt_output_dir
        chosen = QFileDialog.getExistingDirectory(self, "Выберите папку для сохранения", start_dir)
        if chosen:
            self.output_dir_edit.setText(chosen)
            self._save_current_settings()
            self._update_controls_state()

    def _check_yt_dlp_version_async(self) -> None:
        self._version_worker = _VersionCheckWorker(self)
        self._version_worker.version_ready.connect(self._on_version_checked)
        self._version_worker.start()

    def _on_version_checked(self, version: str) -> None:
        if version:
            self.yt_dlp_version_label.setText(f"Версия yt-dlp: {version}")
        else:
            self.yt_dlp_version_label.setText("Версия yt-dlp: не найден")

    def _start_download(self) -> None:
        if self.is_busy():
            return

        url = self.url_edit.text().strip()
        if not url:
            self._set_banner("Вставьте ссылку на видео YouTube.", "warning")
            self.url_edit.setFocus()
            return

        if not (url.startswith("http://") or url.startswith("https://")):
            self._set_banner(
                "Ссылка должна начинаться с http:// или https:// (например, https://www.youtube.com/watch?v=...).",
                "warning",
            )
            return

        out_dir = self.output_dir_edit.text().strip()
        if not out_dir:
            self._set_banner("Выберите папку сохранения.", "warning")
            return

        self._save_current_settings()
        self._last_downloaded_file = ""
        self.tech_log.clear()
        self.video_title_label.setText("Название ролика: получение данных...")
        self.stage_label.setText("Статус: получение информации...")
        self.speed_label.setText("Скорость: —")
        self.detail_label.setText("")
        self.progress_bar.setRange(0, 0)
        self.percent_label.setText("…")
        self._set_banner("Подключаемся к YouTube...", "normal")

        mode = self.mode_segmented.value()
        quality = str(self.quality_combo.currentData())
        bitrate = int(self.bitrate_combo.currentData())
        proxy = self.proxy_edit.text().strip()
        cookies_browser = str(self.cookies_combo.currentData())

        self._download_worker = YouTubeDownloadWorker(
            url=url,
            mode=mode,
            quality=quality,
            bitrate=bitrate,
            output_dir=out_dir,
            proxy=proxy,
            cookies_browser=cookies_browser,
            parent=self,
        )
        self._download_worker.title_received.connect(self._on_title_received)
        self._download_worker.status_changed.connect(self._on_status_changed)
        self._download_worker.progress_updated.connect(self._on_progress_updated)
        self._download_worker.log_line.connect(self.tech_log.append_line)
        self._download_worker.finished_download.connect(self._on_download_finished)
        self._download_worker.finished.connect(self._on_download_thread_done)

        self._update_controls_state()
        self._download_worker.start()

    def _on_title_received(self, title: str) -> None:
        self.video_title_label.setText(title)

    def _on_status_changed(self, status_text: str) -> None:
        self.stage_label.setText(f"Статус: {status_text}")

    def _on_progress_updated(self, percent: int, speed_text: str, detail_text: str) -> None:
        if percent < 0:
            self.progress_bar.setRange(0, 0)
            self.percent_label.setText("…")
        else:
            if self.progress_bar.maximum() == 0:
                self.progress_bar.setRange(0, 100)
            clamped = max(0, min(100, percent))
            self.progress_bar.setValue(clamped)
            self.percent_label.setText(f"{clamped}%")

        self.speed_label.setText(f"Скорость: {speed_text}" if speed_text else "Скорость: —")
        self.detail_label.setText(detail_text)

    def _on_download_finished(self, success: bool, message: str, file_path: str, cancelled: bool) -> None:
        self.progress_bar.setRange(0, 100)
        self.speed_label.setText("Скорость: —")

        if cancelled:
            self.progress_bar.setValue(0)
            self.percent_label.setText("0%")
            self.stage_label.setText("Статус: отменено")
            self.detail_label.setText("")
            self._set_banner("Загрузка отменена пользователем.", "warning")
        elif success:
            self._last_downloaded_file = file_path
            self.progress_bar.setValue(100)
            self.percent_label.setText("100%")
            self.stage_label.setText("Статус: готово")
            self.detail_label.setText("")
            self._set_banner(message, "success")
        else:
            self.progress_bar.setValue(0)
            self.percent_label.setText("0%")
            self.stage_label.setText("Статус: ошибка")
            self.detail_label.setText("")
            self._set_banner(message, "error")

    def _on_download_thread_done(self) -> None:
        self._download_worker = None
        self._update_controls_state()

    def _start_yt_dlp_update(self) -> None:
        if self.is_busy():
            return

        self._save_current_settings()
        self.tech_log.clear()
        self.progress_bar.setRange(0, 0)
        self.percent_label.setText("…")
        self.stage_label.setText("Статус: обновление yt-dlp...")
        self.speed_label.setText("Скорость: —")
        self.detail_label.setText("")
        self._set_banner("Проверяем и устанавливаем обновление yt-dlp...", "normal")

        self._update_worker = YtDlpUpdateWorker(proxy=self.proxy_edit.text().strip(), parent=self)
        self._update_worker.log_line.connect(self.tech_log.append_line)
        self._update_worker.finished_update.connect(self._on_yt_dlp_updated)
        self._update_worker.finished.connect(self._on_update_thread_done)

        self._update_controls_state()
        self._update_worker.start()

    def _on_yt_dlp_updated(self, success: bool, message: str, new_version: str) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100 if success else 0)
        self.percent_label.setText("100%" if success else "0%")
        if new_version:
            self.yt_dlp_version_label.setText(f"Версия yt-dlp: {new_version}")
        self.stage_label.setText("Статус: обновление завершено" if success else "Статус: ошибка обновления")
        self._set_banner(message, "success" if success else "error")

    def _on_update_thread_done(self) -> None:
        self._update_worker = None
        self._update_controls_state()

    def cancel_work(self) -> None:
        if self._download_worker is not None and self._download_worker.isRunning():
            self._set_banner("Остановка загрузки...", "warning")
            self.cancel_btn.setEnabled(False)
            self._download_worker.cancel()

    def wait_for_stop(self) -> None:
        if self._download_worker is not None and self._download_worker.isRunning():
            self._download_worker.cancel()
            self._download_worker.wait(5000)
        if self._update_worker is not None and self._update_worker.isRunning():
            self._update_worker.wait(5000)
        if self._version_worker is not None and self._version_worker.isRunning():
            self._version_worker.wait(2000)

    def is_busy(self) -> bool:
        dl = self._download_worker is not None and self._download_worker.isRunning()
        upd = self._update_worker is not None and self._update_worker.isRunning()
        return dl or upd

    def _send_result_to_trim(self) -> None:
        if safe_is_file(self._last_downloaded_file):
            self.send_to_trim_requested.emit(self._last_downloaded_file)

    def _open_output_folder(self) -> None:
        if safe_is_file(self._last_downloaded_file):
            open_in_explorer(self._last_downloaded_file, select_file=True)
            return
        folder = self.output_dir_edit.text().strip()
        if safe_is_dir(folder):
            open_in_explorer(folder)

    def _update_controls_state(self) -> None:
        downloading = self._download_worker is not None and self._download_worker.isRunning()
        updating = self._update_worker is not None and self._update_worker.isRunning()
        busy = downloading or updating
        has_url = bool(self.url_edit.text().strip())

        self.url_edit.setEnabled(not busy)
        self.paste_btn.setEnabled(not busy)
        self.mode_segmented.setEnabled(not busy)
        self.quality_combo.setEnabled(not busy)
        self.bitrate_combo.setEnabled(not busy)
        self.browse_dir_btn.setEnabled(not busy)
        self.proxy_edit.setEnabled(not busy)
        self.cookies_combo.setEnabled(not busy)
        self.update_ytdlp_btn.setEnabled(not busy)

        self.download_btn.setEnabled(not busy and has_url)
        self.cancel_btn.setEnabled(downloading)

        can_trim = bool(safe_is_file(self._last_downloaded_file) and not busy)
        self.trim_result_btn.setEnabled(can_trim)

        folder = self.output_dir_edit.text().strip()
        self.open_folder_btn.setEnabled(safe_is_dir(folder))
